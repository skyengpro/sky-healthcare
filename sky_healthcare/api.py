"""Server API for the Healthcare Management app.

Every function checks the caller's app role first, then does the stock work with ERPNext on
the user's behalf. Staff never need ERPNext permissions of their own, and each write is one
call, so a dropped connection cannot leave half a record behind.

Writes accept a `client_id` made by the app. Sending the same `client_id` twice returns the
first result instead of recording the stock movement again, which is what lets the PWA retry
queued offline actions safely.
"""

from contextlib import contextmanager
from functools import wraps
from urllib.parse import unquote

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, getdate, nowdate

from sky_healthcare import rbac

# Roles of the people who work in a center. What each role may do is in sky_healthcare.rbac.
APP_ROLES = rbac.CENTER_ROLES
EXPIRY_WARNING_DAYS = 90
# Why stock may leave without a patient. Medicine for a patient leaves through a procedure ("Used in a procedure").
# Older entries keep their earlier reasons ("Dispensed to a patient", "Transfer to ...") in the history.
REASONS = [
	"Damaged stock",
	"Expired stock",
	"Other authorized adjustment",
]
CONSUMABLE_UNITS = ["Nos", "Pair", "Box", "Pack", "Roll", "Bottle", "Tube", "Sachet"]
URGENCY_DAYS = {"Routine": 14, "Urgent": 3, "Emergency": 0}
# reason of the stock taken out by a treatment; its recipient is the patient's name
TREATMENT_REASON = "Used in a procedure"
# every reason, old ones too, whose recipient is a patient
PATIENT_REASONS = frozenset({TREATMENT_REASON, "Dispensed to a patient"})


# ------------------------------------------------------------------ access


def _roles():
	if frappe.flags.sky_healthcare_elevated:
		return frappe.flags.sky_healthcare_roles
	return set(frappe.get_roles())


def _network_only(caps):
	return all(cap.startswith("network.") for cap in caps)


def _require(*caps):
	"""Refuse a caller who holds none of `caps`. A center capability also needs the caller's center."""
	if frappe.session.user == "Guest" or not any(rbac.can(cap) for cap in caps):
		frappe.throw(_("You do not have permission to do this."), frappe.PermissionError)
	if not _network_only(caps):
		centers.current()


def _reads(*caps):
	"""Check `caps` before a read. The capabilities stay on the function, for tests/test_rbac_coverage."""

	def decorator(fn):
		@wraps(fn)
		def wrapper(*args, **kwargs):
			_require(*caps)
			return fn(*args, **kwargs)

		wrapper.sky_capabilities = caps
		return wrapper

	return decorator


def _is_admin():
	return rbac.CLINIC_ADMIN in _roles()


def _company():
	return centers.current().company


def _warehouse():
	return centers.current().warehouse


# what the store holds: each kind has its own tree of categories (ERPNext item groups)
KINDS = {"medicine": "Medicine", "consumable": "Medical Consumable"}


def _groups(kind):
	lft, rgt = frappe.db.get_value("Item Group", KINDS[kind], ["lft", "rgt"]) or (0, 0)
	return frappe.get_all("Item Group", filters={"lft": [">=", lft], "rgt": ["<=", rgt]}, pluck="name")


def _medicine_groups():
	return _groups("medicine")


def _limit(limit, most=1000):
	"""How many rows a list may return: what the app asked for, within reason."""
	return min(max(cint(limit), 0), most)


def _kind_by_group():
	"""{category: kind} of everything the app keeps in stock."""
	return {group: kind for kind in KINDS for group in _groups(kind)}


def _check_kind(kind):
	if kind not in KINDS:
		frappe.throw(_("Please choose medicine or consumable"))
	return kind


def _in_store(code):
	"""Whether an item is a medicine or a consumable. The site holds other items too (services, office supplies)."""
	return frappe.db.get_value("Item", code, "item_group") in _kind_by_group()


def _product_named(name):
	"""(code, disabled) of the product with that code or name, if there is one."""
	groups = {"item_group": ["in", list(_kind_by_group())]}
	for field in ("name", "item_name"):
		if found := frappe.db.get_value("Item", {field: name, **groups}, ["name", "disabled"]):
			return found


def _categories(kind):
	return [g for g in _groups(kind) if g != KINDS[kind]]


def _user_names(users):
	users = [u for u in set(users) if u]
	if not users:
		return {}
	rows = frappe.get_all("User", filters={"name": ["in", users]}, fields=["name", "full_name"])
	return {r.name: r.full_name or r.name for r in rows}


@contextmanager
def _as_system():
	"""Run stock postings with full rights after the role check.

	ERPNext checks permissions deep inside stock posting (batch bundles, ledger entries), and
	app users deliberately have no ERPNext permissions. Documents still record the real
	user, see `record_real_user`, and their change history names them through `audit_user`.
	"""
	user, sid, data = frappe.session.user, frappe.session.sid, frappe.session.data
	# the caller already passed the app role check in `_writes`; the real user is restored below
	frappe.set_user("Administrator")  # nosemgrep
	frappe.session.data.audit_user = user  # shown as "Action taken by" in the change history
	try:
		yield user
	finally:
		frappe.set_user(user)  # nosemgrep
		# set_user empties the session: put back its id and data (with the CSRF token)
		frappe.session.sid, frappe.session.data = sid, data


class SessionChanged(frappe.PermissionError):
	"""The browser now holds another person's session than the one the change was made by."""


def _check_expected_user():
	"""Refuse a change made by one person and sent with another person's session.

	The app sends who made the change. A tab kept open can hold the changes of someone whose session ended
	while another person signed in on the same browser; Frappe skips the CSRF check on a session that has
	no token yet, so the app's own check is not enough to stop the change being recorded under the wrong name.
	"""
	expected = frappe.get_request_header("X-Sky-Healthcare-User") if frappe.request else None
	if not expected or expected == frappe.session.user:
		return
	if expected != frappe.db.get_value("User", frappe.session.user, "email"):
		frappe.throw(_("Your session ended. Please sign in again."), SessionChanged)


class CenterChanged(frappe.PermissionError):
	"""The change was made while the person worked in another health center."""


def _check_expected_center():
	"""Refuse a change made in one center and sent after the person moved to another.

	A change can wait on a device for days, and a tab can stay open over a transfer. Without this, stock or
	care of the old center would be recorded in the new one. Older versions of the app send no center.
	"""
	expected = frappe.get_request_header("X-Sky-Healthcare-Center") if frappe.request else None
	# encoded by the app, because a header cannot carry every letter of a center's name
	if expected and unquote(expected) != centers.name():
		frappe.throw(
			_(
				"This change was made in the health center where you worked before, so it cannot be recorded "
				"in the one where you work now. If this page still shows your old center, reload it."
			),
			CenterChanged,
		)


def _writes(*caps):
	"""Check `caps`, then run the write with full rights (see `_as_system`)."""

	def decorator(fn):
		@wraps(fn)
		def wrapper(*args, **kwargs):
			_require(*caps)
			if frappe.flags.sky_healthcare_elevated:
				return fn(*args, **kwargs)
			_check_expected_user()
			if not _network_only(caps):
				_check_expected_center()
			roles = set(frappe.get_roles())
			with _as_system() as user:
				frappe.flags.update(
					sky_healthcare_user=user, sky_healthcare_roles=roles, sky_healthcare_elevated=True
				)
				try:
					return fn(*args, **kwargs)
				finally:
					frappe.flags.update(
						sky_healthcare_user=None, sky_healthcare_roles=None, sky_healthcare_elevated=False
					)

		wrapper.sky_capabilities = caps
		return wrapper

	return decorator


def _owner():
	return frappe.flags.sky_healthcare_user or frappe.session.user


def record_real_user(doc, method=None):
	"""Put the real user on every document written during an elevated call (`on_change` of all doctypes).

	Frappe stamps the session user, which is Administrator inside `_as_system`. Outside an elevated
	call this does nothing.
	"""
	user = frappe.flags.sky_healthcare_user
	if not user or doc.meta.issingle or doc.meta.is_virtual:
		return
	values = {"modified_by": user}
	if doc.flags.in_insert:
		values["owner"] = user
		doc.owner = user  # kept in memory too, or a later submit of this document would write it back
	frappe.db.set_value(doc.doctype, doc.name, values, update_modified=False)
	doc.modified_by = user


def _existing(doctype, client_id):
	# a site that was not migrated yet has no client id column: skip the check instead of failing
	if client_id and frappe.db.has_column(doctype, "custom_client_id"):
		filters = {"custom_client_id": client_id}
		if frappe.db.has_column(doctype, centers.FIELD):
			filters[centers.FIELD] = centers.name()
		return frappe.db.get_value(doctype, filters, "name")


@contextmanager
def _one_at_a_time():
	"""Tell the person to try again when someone else changed the same records at the same moment."""
	try:
		yield
	except (frappe.QueryDeadlockError, frappe.QueryTimeoutError):
		_changed_meanwhile()


def _changed_meanwhile():
	frappe.throw(_("Someone else changed this at the same moment. Please try again."))


# ------------------------------------------------------------------ boot


# Guests must be able to call this: the login screen asks it who is logged in and for a CSRF token.
# It returns nothing but {"user": None} unless the caller is an app user.
@frappe.whitelist(allow_guest=True)  # nosemgrep
def boot():
	"""Everything the app needs at start. Also returns a fresh CSRF token, so a cached page can still post."""
	if frappe.session.user == "Guest":
		return {"user": None}
	roles = _roles()
	user = frappe.get_cached_doc("User", frappe.session.user)
	base = {
		"user": {
			"name": user.name,
			"full_name": user.full_name or user.name,
			"email": user.email,
			"image": user.user_image,
			"language": user.language,
		},
		"csrf_token": frappe.sessions.get_csrf_token(),
	}
	# a network administrator gets the admin space only, never a center's pages
	if not (roles & set(APP_ROLES)) and rbac.can("network.manage", roles):
		from sky_healthcare.network import ASSIGNABLE_ROLES

		return {
			**base,
			"space": "network",
			"roles": list(ASSIGNABLE_ROLES),
			"site_name": _site_name(frappe.defaults.get_global_default("company")),
		}
	# a System Manager reads patient files in the Desk only, never through the app
	if not (roles & set(APP_ROLES)):
		frappe.throw(_("You do not have access to this app."), frappe.PermissionError)
	try:
		center = centers.current()
	except centers.NoCenter as e:
		frappe.clear_last_message()
		return {**base, "space": "blocked", "message": str(e)}
	company = center.company
	return {
		**base,
		"space": "clinic",
		"center": {
			"name": center.name,
			"label": frappe.db.get_value("Health Center", center.name, "center_name"),
		},
		"is_admin": _is_admin(),
		"my_roles": sorted(roles & set(APP_ROLES)),
		"capabilities": rbac.capabilities(roles),
		"company": company,
		"currency": frappe.db.get_value("Company", company, "default_currency") if company else None,
		"site_name": _site_name(company),
		"options": {
			"categories": _categories("medicine"),
			"consumable_categories": _categories("consumable"),
			"forms": [
				f for f in (frappe.get_meta("Item").get_options("custom_dosage_form") or "").split("\n") if f
			],
			"units": frappe.get_all(
				"UOM",
				filters={
					"enabled": 1,
					"name": [
						"in",
						[
							"Tablet",
							"Capsule",
							"Bottle",
							"Vial",
							"Sachet",
							"Box",
							"Tube",
							"Ampoule",
							"Strip",
							"Pack",
							"Nos",
						],
					],
				},
				pluck="name",
			),
			"consumable_units": frappe.get_all(
				"UOM", filters={"enabled": 1, "name": ["in", CONSUMABLE_UNITS]}, pluck="name"
			),
			"reasons": REASONS,
			"urgencies": list(URGENCY_DAYS),
			"genders": health.GENDERS,
			"blood_groups": health.BLOOD_GROUPS,
			"dosages": health.DOSAGES,
			"durations": health.DURATIONS,
		},
		"health": health.has_health(),
		"practitioner": health._my_practitioner() if health.has_health() else None,
	}


def _site_name(company):
	app_name = frappe.db.get_single_value("System Settings", "app_name")
	return app_name if app_name not in (None, "", "Frappe", "ERPNext") else company


# ------------------------------------------------------------------ medicines


def _medicine_rows(search=None, category=None, name=None):
	# optional filters are passed as NULL when unused, so the query text never changes
	kinds = _kind_by_group()
	values = {
		"groups": list(kinds) or [""],
		"wh": _warehouse(),
		"today": nowdate(),
		"soon": add_days(nowdate(), EXPIRY_WARNING_DAYS),
		"name": name or None,
		"search": f"%{search}%" if search else None,
		"category": category or None,
	}
	rows = frappe.db.sql(
		"""
		select i.name as code, i.item_name as name, i.item_group as category, i.custom_dosage_form as form,
			i.custom_strength as strength, i.custom_location as location, i.stock_uom as unit, i.description,
			i.has_expiry_date,
			coalesce((select sum(b.actual_qty) from `tabBin` b where b.item_code = i.name and b.warehouse = %(wh)s), 0) as stock,
			coalesce((select max(r.warehouse_reorder_level) from `tabItem Reorder` r
				where r.parent = i.name and r.parenttype = 'Item' and r.warehouse = %(wh)s), 0) as minimum
		from `tabItem` i
		where i.disabled = 0 and i.is_stock_item = 1 and i.item_group in %(groups)s
			and (%(name)s is null or i.name = %(name)s)
			and (%(search)s is null or i.item_name like %(search)s or i.name like %(search)s)
			and (%(category)s is null or i.item_group = %(category)s)
		order by i.item_name
		""",
		values,
		as_dict=True,
	)
	# expiry figures come from this center's batches only
	today, soon = getdate(values["today"]), getdate(values["soon"])
	by_item = {}
	for b in _batches(name):
		by_item.setdefault(b.item, []).append(b)
	waiting = _waiting_out(name)
	for r in rows:
		# asked for and not decided yet: still in the stock, shown next to it
		held = waiting.get(r.code) or frappe._dict(valid=0, expired=0)
		r.waiting_out, r.waiting_out_expired = held.valid + held.expired, held.expired
		r.kind = kinds[r.category]
		r.needs_expiry = _needs_expiry(r.kind, r.pop("has_expiry_date"))
		batches = [b for b in by_item.get(r.code, []) if b.expiry_date]
		valid = [b for b in batches if getdate(b.expiry_date) >= today]
		r.nearest_expiry = min((b.expiry_date for b in valid), default=None)
		r.expired_qty = sum(flt(b.qty) for b in batches if getdate(b.expiry_date) < today)
		r.expiring_qty = sum(flt(b.qty) for b in valid if getdate(b.expiry_date) <= soon)
	return rows


def _needs_expiry(kind, has_expiry_date):
	"""Medicines always have an expiry date. A consumable (gloves, gauze) may have none."""
	return kind == "medicine" or bool(has_expiry_date)


def _is_expired(batch):
	return bool(batch.expiry_date and getdate(batch.expiry_date) < getdate())


def _batches(medicine=None):
	"""Batches with stock in this center's store, earliest expiry first, then those without a date."""
	stock = centers.batch_stock(_warehouse(), medicine)
	if not stock:
		return []
	rows = frappe.get_all(
		"Batch",
		filters={"name": ["in", list(stock)], "disabled": 0},
		fields=["name", "item", "expiry_date"],
		order_by="expiry_date asc",
	)
	for r in rows:
		r.qty = stock[r.name]
	return sorted(rows, key=lambda r: r.expiry_date is None)  # MariaDB puts the empty dates first


def _with_status(row):
	row.stock, row.minimum = flt(row.stock), flt(row.minimum)
	row.is_out = row.stock <= 0
	row.is_low = not row.is_out and row.stock <= row.minimum
	row.has_expired = flt(row.expired_qty) > 0
	row.is_expiring = flt(row.expiring_qty) > 0
	row.status = (
		"out"
		if row.is_out
		else "expired"
		if row.has_expired
		else "expiring"
		if row.is_expiring
		else "low"
		if row.is_low
		else "ok"
	)
	return row


@frappe.whitelist()
@_reads("stock.read")
def medicines(
	search: str | None = None,
	category: str | None = None,
	status: str | None = None,
	expiry_before: str | None = None,
):
	"""Medicines and consumables (`kind`) with stock, minimum level, nearest expiry and a status."""
	rows = [_with_status(r) for r in _medicine_rows(search, category)]
	if status and status != "all":
		key = {"low": "is_low", "out": "is_out", "expiring": "is_expiring", "expired": "has_expired"}.get(
			status
		)
		rows = [r for r in rows if (r.status == "ok" if status == "ok" else r.get(key))]
	if expiry_before:
		rows = [r for r in rows if r.nearest_expiry and getdate(r.nearest_expiry) <= getdate(expiry_before)]
	return rows


@frappe.whitelist()
@_reads("stock.read")
def medicine(code: str):
	"""One medicine or consumable with its batches and latest movements."""
	rows = _medicine_rows(name=code)
	if not rows:
		frappe.throw(_("Medicine not found"), frappe.DoesNotExistError)
	med = _with_status(rows[0])
	med.batches = [frappe._dict(batch=b.name, expiry_date=b.expiry_date, qty=b.qty) for b in _batches(code)]
	for b in med.batches:
		b.expired = bool(b.expiry_date and getdate(b.expiry_date) < getdate())
		b.days_left = (getdate(b.expiry_date) - getdate()).days if b.expiry_date else None
	med.movements = _movements(medicine=code, limit=15)
	return med


@frappe.whitelist(methods=["POST"])
@_writes("catalogue.edit")
def add_category(name: str, kind: str = "medicine"):
	"""Add a category of medicines or of consumables. An existing one of that kind is returned as it is."""
	_check_kind(kind)
	name = " ".join((name or "").split())
	if not name:
		frappe.throw(_("Please enter the name of the category"))
	if len(name) > 70:
		frappe.throw(_("The category name is too long"))
	for existing in _groups(kind):
		if existing.lower() == name.lower():
			return {"name": existing, "created": False}
	if frappe.db.exists("Item Group", name):
		frappe.throw(_("A group named {0} already exists in ERPNext. Choose another name.").format(name))
	frappe.get_doc(
		{
			"doctype": "Item Group",
			"item_group_name": name,
			"parent_item_group": KINDS[kind],
			"is_group": 0,
		}
	).insert(ignore_permissions=True)
	return {"name": name, "created": True}


@frappe.whitelist(methods=["POST"])
@_writes("catalogue.delete")
def delete_category(name: str):
	"""Remove a category that nothing in the catalogue uses any more (administrators only)."""
	if name in KINDS.values() or name not in _kind_by_group():
		frappe.throw(_("Category not found"), frappe.DoesNotExistError)
	used = frappe.db.count("Item", {"item_group": name})
	if used:
		frappe.throw(
			_("{0} product(s) still use the category {1}. Move them to another category first.").format(
				used, name
			)
		)
	try:
		frappe.delete_doc("Item Group", name, ignore_permissions=True)
	except frappe.LinkExistsError:
		frappe.throw(
			_("The category {0} is used elsewhere in the system and cannot be deleted.").format(name)
		)
	return {"name": name, "deleted": True}


@frappe.whitelist(methods=["POST"])
@_writes("catalogue.edit")
def save_medicine(
	name: str,
	category: str,
	unit: str,
	form: str | None = None,
	strength: str | None = None,
	location: str | None = None,
	minimum: int | float | str = 0,
	code: str | None = None,
	qty: int | float | str = 0,
	price: int | float | str = 0,
	date: str | None = None,
	expiry: str | None = None,
	lot: str | int | None = None,
	client_id: str | None = None,
	kind: str = "medicine",
):
	"""Create a medicine or a consumable, or update one when `code` is given. Optionally receives its first stock."""
	if not code and (done := _existing("Item", client_id)):
		return {"code": done}
	name = (name or "").strip()
	if not name:
		frappe.throw(_("Please enter the medicine name"))
	if category not in _groups(_check_kind(kind)):
		frappe.throw(
			_("Please choose a medicine category")
			if kind == "medicine"
			else _("Please choose a consumable category")
		)
	wh = _warehouse()
	reorder = [
		{
			"warehouse": wh,
			"warehouse_reorder_level": flt(minimum),
			"warehouse_reorder_qty": max(flt(minimum) * 2, 1),
			"material_request_type": "Purchase",
		}
	]

	restored = False
	if not code:
		existing = _product_named(name)
		if existing and not existing[1]:
			frappe.throw(
				_("{0} already exists. Open it and use Add Stock instead.").format(name),
				frappe.DuplicateEntryError,
			)
		if existing:  # removed earlier (see delete_medicine): bring it back with the new details
			code, restored = existing[0], True

	if code:
		item = frappe.get_doc("Item", code)
		# the two kinds follow different rules (expiry date, prescriptions): an item keeps the one it was made with
		if _kind_by_group().get(item.item_group) != kind:
			frappe.throw(
				_("{0} is already used for another kind of product. Choose another name.").format(name)
			)
		item.update(
			{
				"item_name": name,
				"item_group": category,
				"custom_dosage_form": form,
				"custom_strength": strength,
				"custom_location": location,
			}
		)
		if restored:
			item.disabled = 0
		# the catalogue is shared: only this center's minimum level changes
		others = [r for r in item.reorder_levels if r.warehouse != wh]
		item.set("reorder_levels", others + (reorder if flt(minimum) else []))
		item.flags.ignore_permissions = True
		item.save()
		if kind == "medicine":
			health.sync_medication(item.name)
		out = {"code": item.name}
		if restored and flt(qty) > 0:
			out["stock_entry"] = add_stock(item.name, qty, price, date, expiry, lot)["stock_entry"]
		return out

	item = frappe.get_doc(
		{
			"doctype": "Item",
			"custom_client_id": client_id,
			# a laboratory test or a treatment type may already have an Item of that name
			"item_code": name if not frappe.db.exists("Item", name) else f"{name} ({kind})",
			"item_name": name,
			"item_group": category,
			"stock_uom": unit,
			"is_stock_item": 1,
			"include_item_in_manufacturing": 0,
			"is_purchase_item": 1,
			"is_sales_item": 0,
			"has_batch_no": 1,
			"create_new_batch": 1,
			"batch_number_series": "BATCH-.#####",
			"has_expiry_date": int(_needs_expiry(kind, 0)),
			"shelf_life_in_days": 730 if _needs_expiry(kind, 0) else 0,
			"custom_dosage_form": form,
			"custom_strength": strength,
			"custom_location": location,
			"reorder_levels": reorder if flt(minimum) else [],
		}
	)
	item.insert(ignore_permissions=True)
	if kind == "medicine":
		health.sync_medication(
			item.name
		)  # the same medicine in Frappe Health; consumables are not prescribed
	out = {"code": item.name}
	if flt(qty) > 0:
		out["stock_entry"] = add_stock(item.name, qty, price, date, expiry, lot)["stock_entry"]
	return out


@frappe.whitelist(methods=["POST"])
@_writes("catalogue.delete")
def delete_medicine(code: str):
	"""Remove a medicine from the list (clinic staff and administrators).

	A medicine that still has stock cannot be removed. One that was never used is deleted. One with
	history is archived instead (disabled), because ERPNext must keep its stock ledger; it disappears
	from every list, and adding the same name again brings it back.
	"""
	rows = _medicine_rows(name=code)
	if not rows:
		frappe.throw(_("Medicine not found"), frappe.DoesNotExistError)
	stock = flt(rows[0].stock)
	if stock > 0:
		frappe.throw(
			_(
				"{0} still has {1} {2} in stock. Give it out or record it as expired first, then delete it."
			).format(rows[0].name, frappe.format(stock), rows[0].unit)
		)
	# the catalogue is shared by every center, so stock elsewhere also keeps it
	if flt(frappe.db.sql("select sum(actual_qty) from `tabBin` where item_code = %s", code)[0][0]) > 0:
		frappe.throw(
			_("{0} is still in stock in another health center, so it cannot be deleted.").format(rows[0].name)
		)
	used = (
		frappe.db.exists("Stock Ledger Entry", {"item_code": code})
		or frappe.db.exists("Stock Entry Detail", {"item_code": code})
		or frappe.db.exists("Material Request Item", {"item_code": code})
		or frappe.db.exists("Batch", {"item": code})
		or (
			health.has_health()
			and (
				frappe.db.exists("Clinical Procedure Item", {"item_code": code})
				or frappe.db.exists("Drug Prescription", {"drug_code": code})
			)
		)
	)
	if used:
		frappe.db.set_value("Item", code, "disabled", 1)
		health.remove_medication(code)
		return {"code": code, "archived": True}
	health.remove_medication(code, delete=True)
	frappe.delete_doc("Item", code, ignore_permissions=True)
	return {"code": code, "deleted": True}


# ------------------------------------------------------------------ stock in / out


def _submit(doc):
	doc.flags.ignore_permissions = True
	doc.insert()
	doc.submit()
	return doc


@frappe.whitelist(methods=["POST"])
@_writes("stock.receive")
def add_stock(
	medicine: str,
	qty: int | float | str,
	price: int | float | str = 0,
	date: str | None = None,
	expiry: str | None = None,
	lot: str | int | None = None,
	client_id: str | None = None,
):
	"""Record a delivery of a medicine or a consumable: one batch, added to the Medical Store."""
	if done := _existing("Stock Entry", client_id):
		return {"stock_entry": done, "duplicate": True}
	qty, date = flt(qty), getdate(date or nowdate())
	if qty <= 0:
		frappe.throw(_("Quantity must be more than 0"))
	item = frappe.db.get_value("Item", medicine, ["item_group", "has_expiry_date"], as_dict=True)
	kind = item and _kind_by_group().get(item.item_group)
	if not kind:  # also refuses items of the site that are not part of the medical store
		frappe.throw(_("Product not found"))
	if not expiry and _needs_expiry(kind, item.has_expiry_date):
		frappe.throw(_("Please enter the expiry date"))
	expiry = getdate(expiry) if expiry else None
	if expiry and expiry <= date:
		frappe.throw(_("The expiry date must be after the date received"))

	lot = (lot or "").strip()
	batch = None
	if lot and frappe.db.exists("Batch", lot):
		owner, batch_expiry = frappe.db.get_value("Batch", lot, ["item", "expiry_date"])
		if owner != medicine:
			frappe.throw(_("Lot number {0} is already used for {1}").format(lot, owner))
		if expiry and not batch_expiry:
			frappe.throw(_("Lot number {0} already exists without an expiry date").format(lot))
		if batch_expiry and getdate(batch_expiry) != expiry:
			frappe.throw(
				_("Lot number {0} already exists with expiry date {1}").format(
					lot, frappe.format(batch_expiry, "Date")
				)
			)
		batch = lot
	if not batch:
		b = frappe.get_doc(
			{
				"doctype": "Batch",
				"item": medicine,
				"expiry_date": expiry,
				**({"batch_id": lot} if lot else {}),
			}
		)
		b.insert(ignore_permissions=True)
		batch = b.name

	wh = _warehouse()
	se = _submit(
		frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"company": _company(),
				"set_posting_time": 1,
				"posting_date": date,
				"to_warehouse": wh,
				"custom_client_id": client_id,
				"items": [
					{
						"item_code": medicine,
						"qty": qty,
						"t_warehouse": wh,
						"basic_rate": flt(price),
						"allow_zero_valuation_rate": 0 if flt(price) else 1,
						"use_serial_batch_fields": 1,
						"batch_no": batch,
					}
				],
			}
		)
	)
	return {"stock_entry": se.name, "batch": batch}


def _usable_batches(medicine, expired):
	return [b for b in _batches(medicine) if _is_expired(b) == expired]


def _allocate(medicine, qty, expired):
	"""Pick batches for a stock out. Earliest expiry first; expired batches only when throwing expired stock away."""
	usable = _usable_batches(medicine, expired)
	available = sum(flt(b.qty) for b in usable)
	if qty > available + 1e-9:
		_not_enough(available, expired)
	plan, left = [], qty
	for b in usable:
		take = min(left, flt(b.qty))
		if take > 0:
			plan.append((b.name, take))
			left -= take
		if left <= 0:
			break
	return plan


def _not_enough(available, expired, waiting=0):
	available = frappe.format(max(available, 0))
	if waiting:
		frappe.throw(
			_("Only {0} more can be asked for: {1} are already waiting for approval.").format(
				available, frappe.format(waiting)
			)
		)
	if expired:
		frappe.throw(_("Only {0} expired units of this medicine are in stock.").format(available))
	frappe.throw(
		_("Not enough valid stock. Only {0} available (expired stock cannot be given out).").format(available)
	)


# ------------------------------------------------------------------ stock issues (give out)
#
# Giving stock out takes two people: a stock manager asks, a clinic administrator approves. The request is a
# draft ERPNext Material Request of type "Material Issue"; the stock moves when it is approved, not before.

ISSUE = "Material Issue"
EXPIRED_REASON = "Expired stock"


def _waiting_out(medicine=None, without=None):
	"""{medicine: {valid, expired}}: quantities of this center asked for and not decided yet."""
	rows = frappe.db.sql(
		"""
		select mri.item_code,
			sum(case when mr.custom_reason = %(expired)s then 0 else mri.stock_qty end) as valid,
			sum(case when mr.custom_reason = %(expired)s then mri.stock_qty else 0 end) as expired
		from `tabMaterial Request` mr join `tabMaterial Request Item` mri on mri.parent = mr.name
		where mr.material_request_type = %(issue)s and mr.docstatus = 0 and mr.custom_rejected = 0
			and mr.custom_health_center = %(center)s
			and (%(medicine)s is null or mri.item_code = %(medicine)s)
			and (%(without)s is null or mr.name <> %(without)s)
		group by mri.item_code
		""",
		{
			"issue": ISSUE,
			"expired": EXPIRED_REASON,
			"center": centers.name(),
			"medicine": medicine or None,
			"without": without or None,
		},
		as_dict=True,
	)
	return {r.item_code: frappe._dict(valid=flt(r.valid), expired=flt(r.expired)) for r in rows}


def _check_issue(medicine, qty, reason, without=None):
	"""Refuse an issue request that could not be approved as things stand now.

	Nothing is reserved, so this only helps the person who asks. The check that counts is made at approval.
	"""
	if qty <= 0:
		frappe.throw(_("Quantity must be more than 0"))
	if reason not in REASONS:
		frappe.throw(_("Please choose a reason"))
	expired = reason == EXPIRED_REASON
	held = _waiting_out(medicine, without).get(medicine)
	waiting = (held.expired if expired else held.valid) if held else 0
	available = sum(flt(b.qty) for b in _usable_batches(medicine, expired)) - waiting
	if qty > available + 1e-9:
		_not_enough(available, expired, waiting)


@frappe.whitelist(methods=["POST"])
@_writes("issue.request")
def give_out(
	medicine: str,
	qty: int | float | str,
	reason: str,
	recipient: str | None = None,
	date: str | None = None,
	client_id: str | None = None,
):
	"""Ask for stock to leave the store. Nothing moves until a clinic administrator approves (`decide_issue`).

	`date` is the day the person asked, which is earlier than today for a request made offline.
	"""
	# recorded by a version of the app that moved the stock at once
	if done := _existing("Stock Entry", client_id):
		return {"stock_entry": done, "duplicate": True}
	if done := _existing("Material Request", client_id):
		return {"request": done, "state": _issue_states([done])[done], "duplicate": True}
	if not _in_store(medicine):
		frappe.throw(_("Product not found"))
	qty = flt(qty)
	_check_issue(medicine, qty, reason)
	day = min(getdate(date or nowdate()), getdate())
	mr = frappe.get_doc(
		{
			"doctype": "Material Request",
			"material_request_type": ISSUE,
			"company": _company(),
			"transaction_date": day,
			"schedule_date": day,
			"custom_reason": reason,
			"custom_recipient": recipient or "",
			"custom_client_id": client_id,
			"items": [{"item_code": medicine, "qty": qty, "schedule_date": day, "warehouse": _warehouse()}],
		}
	)
	mr.flags.ignore_permissions = True
	mr.insert()
	return {"request": mr.name, "state": "pending"}


@frappe.whitelist(methods=["POST"])
@_writes("issue.request", "issue.approve")
@_one_at_a_time()
def change_issue(name: str, qty: int | float | str, reason: str | None = None, recipient: str | None = None):
	"""Change an issue request that still waits.

	The person who asked may change everything but the medicine. A clinic administrator may only lower the
	quantity: raising it and then approving would be giving out stock that nobody else asked for.
	"""
	mr = _locked_request(name, ISSUE)
	_check_can_edit(mr)
	if len(mr.items) != 1:
		frappe.throw(_("This request was made in ERPNext with several products. Change it there."))
	row, qty = mr.items[0], flt(qty)
	if mr.owner == _owner():
		mr.custom_reason = reason or mr.custom_reason
		if recipient is not None:
			mr.custom_recipient = recipient
	elif (
		qty > flt(row.qty)
		or (reason or mr.custom_reason) != mr.custom_reason
		or (recipient is not None and recipient != (mr.custom_recipient or ""))
	):
		frappe.throw(
			_("Only the person who made this request can do that. You can lower the quantity."),
			frappe.PermissionError,
		)
	_check_issue(row.item_code, qty, mr.custom_reason, without=mr.name)
	row.qty = qty
	mr.flags.ignore_permissions = True
	mr.save()
	return {"request": mr.name, "state": "pending"}


@frappe.whitelist(methods=["POST"])
@_writes("issue.request", "issue.approve")
@_one_at_a_time()
def withdraw_issue(name: str):
	"""Take back an issue request that still waits. It stays in the list as cancelled."""
	mr = _locked_request(name, ISSUE)
	_check_can_edit(mr)
	mr.flags.ignore_permissions = True
	mr.discard()
	mr.db_set("status", "Cancelled")
	return {"request": mr.name, "state": "cancelled"}


@frappe.whitelist(methods=["POST"])
@_writes("issue.approve")
@_one_at_a_time()
def decide_issue(name: str, action: str, note: str | None = None, seen: str | None = None):
	"""Approve an issue request, which moves the stock, or reject it. Never one's own request.

	The batches are picked now, because days may have passed since the request. `seen` is the `modified` time
	of the request as it was shown to the administrator: a request changed since then is not decided.
	"""
	mr = _locked_request(name, ISSUE)
	_check_pending(mr)
	if mr.owner == _owner():
		frappe.throw(_("You cannot decide your own request."), frappe.PermissionError)
	if seen and get_datetime(seen) != get_datetime(mr.modified):
		frappe.throw(_("This request was changed since you opened it. Look at it again before deciding."))
	mr.flags.ignore_permissions = True
	if action == "reject":
		mr.db_set({"custom_rejected": 1, "custom_decision_note": note or ""})
		return {"request": mr.name, "state": "rejected"}
	if action != "approve":
		frappe.throw(_("Unknown action"))
	if mr.custom_reason not in REASONS:  # made in ERPNext, where the reason is free text
		frappe.throw(_("Please choose a reason"))
	_lock_stock({row.item_code for row in mr.items})
	warehouse = _warehouse()
	lines = [
		{
			"item_code": row.item_code,
			"qty": qty,
			"s_warehouse": warehouse,
			"use_serial_batch_fields": 1,
			"batch_no": batch,
			"material_request": mr.name,
			"material_request_item": row.name,
		}
		for row in mr.items
		for batch, qty in _allocate(
			row.item_code, flt(row.stock_qty), expired=mr.custom_reason == EXPIRED_REASON
		)
	]
	mr.custom_decision_note = note or ""
	mr.submit()
	se = _submit(
		frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": ISSUE,
				"company": mr.company,
				"from_warehouse": warehouse,
				"custom_reason": mr.custom_reason,
				"custom_recipient": mr.custom_recipient,
				"items": lines,
			}
		)
	)
	return {
		"request": mr.name,
		"state": "approved",
		"stock_entry": se.name,
		"batches": list(dict.fromkeys(line["batch_no"] for line in lines)),
	}


@frappe.whitelist(methods=["POST"])
@_writes("issue.approve")
@_one_at_a_time()
def cancel_issue(name: str, reason: str):
	"""Cancel an approved issue: the stock goes back into the same batches. The history keeps both."""
	mr = _locked_request(name, ISSUE)
	reason = (reason or "").strip()
	if not reason:
		frappe.throw(_("Please give the reason for cancelling this stock out"))
	if _issue_states([mr.name])[mr.name] != "approved":
		frappe.throw(_("Only an approved stock out can be cancelled."))
	for entry in _issue_entries([mr.name]).get(mr.name, []):
		if entry.docstatus == 1:
			se = frappe.get_doc("Stock Entry", entry.name)
			se.flags.ignore_permissions = True
			se.cancel()
	mr.reload()  # cancelling the entry changed it
	mr.flags.ignore_permissions = True
	mr.cancel()
	note = _("Cancelled: {0}").format(reason)
	mr.db_set(
		"custom_decision_note", f"{mr.custom_decision_note}\n{note}" if mr.custom_decision_note else note
	)
	return {"request": mr.name, "state": "cancelled"}


def _lock_stock(codes):
	"""Hold the stock of these products until commit, so two approvals never count on the same units.

	The batches are then read from the snapshot of this transaction, which an older MariaDB does not refresh:
	if the stock moved since the snapshot, the figures to allocate from are out of date.
	"""
	for code in sorted(codes):  # always in the same order, so two approvals cannot block each other
		where = {"item_code": code, "warehouse": _warehouse()}
		seen = flt(frappe.db.get_value("Bin", where, "actual_qty"))
		if flt(frappe.db.get_value("Bin", where, "actual_qty", for_update=True)) != seen:
			_changed_meanwhile()


def _issue_entries(names):
	"""{request: [stock entry]}, oldest first. More than one only when someone used the Desk."""
	out = {}
	for row in frappe.db.sql(
		"""
		select distinct sed.material_request as request, se.name, se.docstatus, se.owner, se.posting_date, se.creation
		from `tabStock Entry Detail` sed join `tabStock Entry` se on se.name = sed.parent
		where sed.material_request in %(names)s and se.docstatus > 0
		order by se.creation
		""",
		{"names": names or [""]},
		as_dict=True,
	):
		out.setdefault(row.request, []).append(row)
	return out


def _issue_state(r, entries):
	if r.docstatus == 2:
		return "cancelled"
	if r.docstatus == 0:
		return "rejected" if r.custom_rejected else "pending"
	# a stock entry cancelled in the Desk leaves its request submitted, but the stock is back
	if entries and all(e.docstatus == 2 for e in entries):
		return "cancelled"
	return "approved"


def _issue_states(names):
	entries = _issue_entries(names)
	rows = frappe.get_all(
		"Material Request", filters={"name": ["in", names]}, fields=["name", "docstatus", "custom_rejected"]
	)
	return {r.name: _issue_state(r, entries.get(r.name)) for r in rows}


@frappe.whitelist()
@_reads("issue.request", "issue.approve")
def issues(
	status: str | None = None,
	limit: int | str = 100,
	from_date: str | None = None,
	to_date: str | None = None,
):
	"""The center's issue requests: those waiting first, then the newest. The dates are those of the request."""
	rows = frappe.db.sql(
		"""
		select mr.name, mr.custom_request_number as number, mr.transaction_date as date, mr.docstatus, mr.modified,
			mr.custom_reason as reason, mr.custom_recipient as recipient, mr.custom_rejected,
			mr.custom_decision_note as note, mr.owner, mr.modified_by
		from `tabMaterial Request` mr
		where mr.material_request_type = %(issue)s and mr.custom_health_center = %(center)s
			and (%(from_date)s is null or mr.transaction_date >= %(from_date)s)
			and (%(to_date)s is null or mr.transaction_date <= %(to_date)s)
		order by (mr.docstatus = 0 and mr.custom_rejected = 0) desc, mr.creation desc limit %(limit)s
		""",
		{
			"issue": ISSUE,
			"limit": _limit(limit),
			"center": centers.name(),
			"from_date": from_date or None,
			"to_date": to_date or None,
		},
		as_dict=True,
	)
	found = [r.name for r in rows]
	lines, entries = _request_items(found), _issue_entries(found)
	rows = [r for r in rows if lines.get(r.name)]
	names = _user_names(
		[u for r in rows for u in (r.owner, r.modified_by)] + [e.owner for es in entries.values() for e in es]
	)
	for r in rows:
		r["items"] = lines[r.name]
		r.update(lines[r.name][0])
		entry = entries[r.name][-1] if r.name in entries else None
		r.state = _issue_state(r, entries.get(r.name))
		last = names.get(r.modified_by, r.modified_by)
		r.requested_by = names.get(r.owner, r.owner)
		r.stock_entry = entry and entry.name
		r.issued_on = entry and entry.posting_date
		r.decided_by = (
			names.get(entry.owner, entry.owner) if entry else last if r.state == "rejected" else None
		)
		r.cancelled_by = last if r.state == "cancelled" else None
		r.mine = r.owner == _owner()
		r.can_edit = r.state == "pending" and _can_edit_request(r.owner)
		r.can_decide = r.state == "pending" and not r.mine and rbac.can("issue.approve")
		r.can_cancel = r.state == "approved" and rbac.can("issue.approve")
	if status and status != "all":
		rows = [r for r in rows if r.state == status]
	return rows


def _issues_to_decide():
	"""The issue requests that wait for the caller: none for someone who may not approve."""
	if not rbac.can("issue.approve"):
		return []
	return [r for r in issues(limit=1000) if r.can_decide]


# ------------------------------------------------------------------ requests


@frappe.whitelist(methods=["POST"])
@_writes("purchase.request")
@_one_at_a_time()
def request_stock(
	medicine: str | None = None,
	qty: int | float | str | None = None,
	urgency: str = "Routine",
	reason: str | None = None,
	client_id: str | None = None,
	items: list | str | None = None,
	name: str | None = None,
	needed_by: str | None = None,
):
	"""Ask for medicines to be ordered, or change a request still waiting for a clinic administrator.

	`items` holds the rows ({medicine, qty}). `medicine` and `qty` are the single-row form that
	devices with an older version of the app can still have waiting to be sent. Without `needed_by`
	(older versions of the app), the date comes from the urgency.
	"""
	if not name and (done := _existing("Material Request", client_id)):
		return {"request": done, "duplicate": True}
	lines = _request_lines(medicine, qty, items, name)
	if urgency not in URGENCY_DAYS:
		urgency = "Routine"
	if needed_by and getdate(needed_by) < getdate(nowdate()):
		frappe.throw(_("The date needed cannot be in the past."))
	if name:
		return {"request": _update_request(name, lines, urgency, reason, needed_by)}
	need = needed_by or add_days(nowdate(), URGENCY_DAYS[urgency])
	warehouse = _warehouse()
	mr = frappe.get_doc(
		{
			"doctype": "Material Request",
			"material_request_type": "Purchase",
			"company": _company(),
			"schedule_date": need,
			"custom_urgency": urgency,
			"custom_reason": reason or "",
			"custom_client_id": client_id,
			"items": [
				{
					"item_code": line["medicine"],
					"qty": flt(line["qty"]),
					"schedule_date": need,
					"warehouse": warehouse,
				}
				for line in lines
			],
		}
	)
	mr.flags.ignore_permissions = True
	mr.insert()
	return {"request": mr.name}


REQUEST_SERIES = "SKY-MR-{year}-"
ISSUE_SERIES = "SKY-MI-{year}-"
NUMBERED = ("Purchase", ISSUE)


def number_request(doc, method=None):
	"""Material Request before_insert: give a request its number, counted per year.

	A purchase request gets "2026-001" and an issue request "SKY-MI-2026-001", so the two are never confused.
	Covers requests made in the app, in the desk, and by ERPNext when stock is low.
	"""
	if doc.material_request_type not in NUMBERED or doc.get("custom_request_number"):
		return
	doc.custom_request_number = _next_request_number(doc.transaction_date, doc.material_request_type)


def _next_request_number(day, kind="Purchase"):
	from frappe.model.naming import getseries

	year = getdate(day or nowdate()).year
	# the Series table row is locked until commit, so two requests never get the same number
	if kind == ISSUE:
		series = ISSUE_SERIES.format(year=year)
		return f"{series}{getseries(series, 3)}"
	return f"{year}-{getseries(REQUEST_SERIES.format(year=year), 3)}"


def number_existing_requests():
	"""Number the purchase and issue requests that have no number yet, oldest first. Safe to run again."""
	if not frappe.db.has_column("Material Request", "custom_request_number"):
		return
	for r in frappe.get_all(
		"Material Request",
		filters={"material_request_type": ["in", NUMBERED], "custom_request_number": ["is", "not set"]},
		fields=["name", "transaction_date", "material_request_type"],
		order_by="creation asc",
	):
		frappe.db.set_value(
			"Material Request",
			r.name,
			"custom_request_number",
			_next_request_number(r.transaction_date, r.material_request_type),
			update_modified=False,
		)


def _request_lines(medicine, qty, items, name=None):
	lines = frappe.parse_json(items) if items else [{"medicine": medicine, "qty": qty}]
	# a request made in the Desk may hold other items: they can stay when it is changed
	kept = (
		set(frappe.get_all("Material Request Item", filters={"parent": name}, pluck="item_code"))
		if name
		else set()
	)
	seen = set()
	for line in lines:
		code = line.get("medicine")
		if not code:
			frappe.throw(_("Please choose a medicine on every row."))
		if code not in kept and not _in_store(code):
			frappe.throw(_("Product not found"))
		if flt(line.get("qty")) <= 0:
			frappe.throw(_("Quantity must be more than 0"))
		if code in seen:
			frappe.throw(_("{0} is listed twice. Keep one row and add up the quantity.").format(code))
		seen.add(code)
	return lines


def _can_edit_request(owner):
	return owner == _owner() or _is_admin()


def _made_by_clinic_admin(owner, automatic=False):
	# a request ERPNext made on low stock is owned by Administrator, who holds every role
	return not automatic and owner != "Administrator" and rbac.CLINIC_ADMIN in frappe.get_roles(owner)


def _can_decide_request(owner, automatic=False):
	"""Nobody decides their own request. A clinic administrator's request goes to a doctor or a stock manager."""
	if owner == _owner():
		return False
	if _made_by_clinic_admin(owner, automatic):
		return rbac.can("purchase.decide") or rbac.can("purchase.decide_admin_request")
	return rbac.can("purchase.decide")


def _locked_request(name, kind):
	"""A request of this center, held until commit, so two people never change or decide it at once.

	The row itself is read under the lock. Reading it again afterwards could return it as it was before the
	other person's change, because a transaction keeps the snapshot of its first read.
	"""
	centers.check("Material Request", name, "Request")
	mr = frappe.get_doc("Material Request", name, for_update=True)
	# the two kinds have their own rules: neither is handled through the functions of the other
	if mr.material_request_type != kind:
		frappe.throw(_("{0} not found").format(_("Request")), centers.NOT_FOUND)
	return mr


def _check_pending(mr):
	if mr.docstatus != 0 or mr.custom_rejected:
		frappe.throw(_("This request has already been handled."))


def _check_can_edit(mr):
	if not _can_edit_request(mr.owner):
		frappe.throw(
			_("Only the person who created this request or an administrator can change it."),
			frappe.PermissionError,
		)
	_check_pending(mr)


def _update_request(name, lines, urgency, reason, needed_by=None):
	mr = _locked_request(name, "Purchase")
	_check_can_edit(mr)
	if needed_by:
		mr.schedule_date = needed_by
	elif urgency != mr.custom_urgency:
		mr.schedule_date = add_days(nowdate(), URGENCY_DAYS[urgency])
	mr.custom_urgency = urgency
	mr.custom_reason = reason or ""
	# a medicine that stays keeps its row, so a unit chosen in ERPNext is not lost
	kept = {row.item_code: row for row in mr.items}
	warehouse = _warehouse()
	mr.set("items", [])
	for idx, line in enumerate(lines, 1):
		row = mr.append(
			"items", kept.get(line["medicine"]) or {"item_code": line["medicine"], "warehouse": warehouse}
		)
		row.update({"idx": idx, "qty": flt(line["qty"]), "schedule_date": mr.schedule_date})
	mr.flags.ignore_permissions = True
	mr.save()
	return mr.name


def _request_status(r):
	if r.docstatus == 2:
		return "cancelled"
	if r.docstatus == 0:
		return "rejected" if r.custom_rejected else "pending"
	return {
		"Ordered": "ordered",
		"Partially Ordered": "ordered",
		"Received": "received",
		"Partially Received": "received",
		"Stopped": "cancelled",
		"Cancelled": "cancelled",
	}.get(r.status, "approved")


def _request_items(names):
	if not names:
		return {}
	rows = frappe.db.sql(
		"""
		select mri.parent, mri.item_code as medicine, i.item_name as medicine_name, mri.qty, mri.uom as unit
		from `tabMaterial Request Item` mri
		left join `tabItem` i on i.name = mri.item_code
		where mri.parent in %(names)s
		order by mri.parent, mri.idx
		""",
		{"names": names},
		as_dict=True,
	)
	out = {}
	for row in rows:
		out.setdefault(row.pop("parent"), []).append(row)
	return out


@frappe.whitelist()
@_reads("purchase.request")
def requests(status: str | None = None, limit: int | str = 100):
	rows = frappe.db.sql(
		"""
		select mr.name, mr.custom_request_number as number, mr.transaction_date as date,
			mr.schedule_date as needed_by, mr.docstatus, mr.status,
			mr.custom_urgency as urgency, mr.custom_reason as reason, mr.custom_rejected, mr.custom_decision_note as note,
			mr.auto_created_via_reorder as automatic, mr.owner
		from `tabMaterial Request` mr
		where mr.material_request_type = 'Purchase' and mr.custom_health_center = %(center)s
		order by mr.creation desc limit %(limit)s
		""",
		{"limit": _limit(limit), "center": centers.name()},
		as_dict=True,
	)
	lines = _request_items([r.name for r in rows])
	rows = [r for r in rows if lines.get(r.name)]
	names = _user_names(r.owner for r in rows)
	for r in rows:
		r["items"] = lines[r.name]
		# the first row stands for the request where there is only room for one line
		r.update(lines[r.name][0])
		r.state = _request_status(r)
		r.can_edit = _can_edit_request(r.owner)
		r.can_decide = _can_decide_request(r.owner, r.automatic)
		r.requested_by = _("Automatic (low stock)") if r.automatic else names.get(r.owner, r.owner)
	if status and status != "all":
		rows = [r for r in rows if r.state == status]
	return rows


@frappe.whitelist(methods=["POST"])
@_writes("purchase.decide", "purchase.decide_admin_request")
@_one_at_a_time()
def decide_request(name: str, action: str, note: str | None = None):
	"""Approve or reject a pending request. See `_can_decide_request` for who may."""
	mr = _locked_request(name, "Purchase")
	_check_pending(mr)
	if mr.owner == _owner():
		frappe.throw(_("You cannot decide your own request."), frappe.PermissionError)
	if not _can_decide_request(mr.owner, mr.auto_created_via_reorder):
		frappe.throw(
			_("A clinic administrator decides this request."),
			frappe.PermissionError,
		)
	mr.flags.ignore_permissions = True
	if action == "approve":
		mr.custom_decision_note = note or ""
		mr.submit()
	elif action == "reject":
		mr.db_set({"custom_rejected": 1, "custom_decision_note": note or ""})
	else:
		frappe.throw(_("Unknown action"))
	return {"request": mr.name, "state": _request_status(frappe.get_doc("Material Request", name))}


# ------------------------------------------------------------------ movements and reports


def _movements(medicine=None, from_date=None, to_date=None, kind=None, limit=200):
	# a cancelled stock entry keeps its original row (marked cancelled); its reversal row is left out.
	# Optional filters are passed as NULL when unused, so the query text never changes.
	values = {
		"wh": _warehouse(),
		"limit": _limit(limit),
		"medicine": medicine or None,
		"from_date": from_date or None,
		"to_date": to_date or None,
		"kind": kind if kind in ("in", "out") else None,
	}
	rows = frappe.db.sql(
		"""
		select sle.posting_date as date, sle.creation, sle.item_code as medicine, i.item_name as medicine_name,
			sle.actual_qty as qty, sle.stock_uom as unit, sle.batch_no as batch, sle.voucher_no as entry, se.owner,
			se.custom_reason as reason, se.custom_recipient as recipient, se.stock_entry_type as type, se.docstatus as se_status,
			sle.qty_after_transaction as balance, mr.owner as requester
		from `tabStock Ledger Entry` sle
		join `tabStock Entry` se on se.name = sle.voucher_no
		left join `tabStock Entry Detail` sed on sed.name = sle.voucher_detail_no
		left join `tabMaterial Request` mr on mr.name = sed.material_request
			and mr.material_request_type = 'Material Issue'
		left join `tabItem` i on i.name = sle.item_code
		where sle.warehouse = %(wh)s
			and sle.voucher_type = 'Stock Entry'
			and (sle.is_cancelled = 0 or (se.docstatus = 2 and (
				(se.stock_entry_type = 'Material Issue' and sle.actual_qty < 0)
				or (se.stock_entry_type <> 'Material Issue' and sle.actual_qty > 0))))
			and (%(medicine)s is null or sle.item_code = %(medicine)s)
			and (%(from_date)s is null or sle.posting_date >= %(from_date)s)
			and (%(to_date)s is null or sle.posting_date <= %(to_date)s)
			and (%(kind)s is null or (%(kind)s = 'in' and sle.actual_qty > 0) or (%(kind)s = 'out' and sle.actual_qty < 0))
		order by sle.posting_date desc, sle.creation desc limit %(limit)s
		""",
		values,
		as_dict=True,
	)
	# with batch bundles the ledger row has no batch number; read it from the bundle
	bundle_batches = {}
	entries = [r.entry for r in rows if not r.batch]
	if entries:
		for b in frappe.db.sql(
			"""select sbb.voucher_no, sbb.item_code, group_concat(distinct sbe.batch_no) as batches
			from `tabSerial and Batch Bundle` sbb join `tabSerial and Batch Entry` sbe on sbe.parent = sbb.name
			where sbb.voucher_no in %(e)s group by sbb.voucher_no, sbb.item_code""",
			{"e": entries},
			as_dict=True,
		):
			bundle_batches[(b.voucher_no, b.item_code)] = b.batches
	names = _user_names(u for r in rows for u in (r.owner, r.requester))
	clinical = rbac.can("patient.read")
	for r in rows:
		if r.reason in PATIENT_REASONS and not clinical:
			r.recipient = None  # the patient's name, for those who may read patient files only
		r.cancelled = r.se_status == 2
		if r.cancelled:
			r.balance = None
		r.direction = "in" if flt(r.qty) > 0 else "out"
		r.qty = abs(flt(r.qty))
		r.batch = r.batch or bundle_batches.get((r.entry, r.medicine))
		# for stock given out, `by` approved what `requested_by` asked for
		r.by = names.get(r.owner, r.owner)
		requester = r.pop("requester")
		r.requested_by = names.get(requester, requester) if requester else None
		if r.direction == "in" and not r.reason:
			r.reason = "Received" if r.type == "Material Receipt" else r.type
	return rows


@frappe.whitelist()
@_reads("stock.read")
def movements(
	medicine: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
	kind: str | None = None,
	limit: int | str = 200,
):
	return _movements(medicine, from_date, to_date, kind, limit)


@frappe.whitelist()
@_reads("stock.read")
def expiring(days: int | str = EXPIRY_WARNING_DAYS):
	"""Batches with stock in this center that expire within `days` days, and those already expired."""
	until = getdate(add_days(nowdate(), cint(days)))
	groups = _kind_by_group()
	items = {}
	rows = []
	for b in _batches():
		if not b.expiry_date or getdate(b.expiry_date) > until:
			continue
		if b.item not in items:
			items[b.item] = frappe.db.get_value(
				"Item", b.item, ["item_name", "stock_uom", "custom_location", "item_group"], as_dict=True
			)
		item = items[b.item]
		if not item or item.item_group not in groups:
			continue
		days_left = (getdate(b.expiry_date) - getdate()).days
		rows.append(
			frappe._dict(
				batch=b.name,
				medicine=b.item,
				medicine_name=item.item_name,
				expiry_date=b.expiry_date,
				qty=b.qty,
				unit=item.stock_uom,
				location=item.custom_location,
				days_left=days_left,
				expired=days_left < 0,
			)
		)
	return rows


@frappe.whitelist()
@_reads("center.use")
def dashboard():
	meds = [_with_status(r) for r in _medicine_rows()]
	exp = expiring()
	reqs = requests(limit=50)
	since = add_days(nowdate(), -13)
	daily = frappe.db.sql(
		"""select sle.posting_date as date, sum(case when sle.actual_qty < 0 then -sle.actual_qty else 0 end) as out_qty,
			sum(case when sle.actual_qty > 0 then sle.actual_qty else 0 end) as in_qty
		from `tabStock Ledger Entry` sle
		where sle.is_cancelled = 0 and sle.warehouse = %(wh)s and sle.voucher_type = 'Stock Entry' and sle.posting_date >= %(since)s
		group by sle.posting_date""",
		{"wh": _warehouse(), "since": since},
		as_dict=True,
	)
	by_day = {str(d.date): d for d in daily}
	activity = []
	for i in range(14):
		day = str(add_days(since, i))
		activity.append(
			{
				"date": day,
				"out": flt(by_day.get(day, {}).get("out_qty")),
				"in": flt(by_day.get(day, {}).get("in_qty")),
			}
		)
	low = [m for m in meds if m.is_low or m.is_out]
	return {
		"care": health.care_summary() if health.has_health() and rbac.can("care.counts") else None,
		"health": {
			k: len([m for m in meds if m.status == k]) for k in ("ok", "low", "out", "expiring", "expired")
		},
		"expiry_buckets": _expiry_buckets(),
		"top_out": _top_out(days=30),
		"counts": {
			"medicines": len(meds),
			"units": sum(m.stock for m in meds),
			"low": len(low),
			"expiring": len({r.medicine for r in exp if not r.expired}),
			"expired": len({r.medicine for r in exp if r.expired}),
			"pending": len([r for r in reqs if r.state == "pending"]),
			"issues_to_decide": len(_issues_to_decide()),
		},
		"low": sorted(low, key=lambda m: m.stock - m.minimum)[:6],
		"expiring": exp[:6],
		"pending": [r for r in reqs if r.state == "pending"][:6],
		"recent": _movements(limit=8),
		"activity": activity,
	}


def _expiry_buckets():
	"""Units on this center's shelf by time left before expiry."""
	today = getdate()
	buckets = {"expired": 0, "30": 0, "90": 0, "180": 0, "365": 0, "later": 0}
	items = set(_stock_items())
	for b in _batches():
		if not b.expiry_date or b.item not in items:
			continue
		days = (getdate(b.expiry_date) - today).days
		key = (
			"expired"
			if days < 0
			else "30"
			if days <= 30
			else "90"
			if days <= 90
			else "180"
			if days <= 180
			else "365"
			if days <= 365
			else "later"
		)
		buckets[key] += flt(b.qty)
	return buckets


def _stock_items():
	return frappe.get_all(
		"Item", filters={"item_group": ["in", list(_kind_by_group()) or [""]], "disabled": 0}, pluck="name"
	) or [""]


def _top_out(days=30, limit=6):
	"""Medicines given out the most over the last `days` days."""
	return frappe.db.sql(
		"""select sle.item_code as medicine, i.item_name as name, i.stock_uom as unit, sum(-sle.actual_qty) as qty
		from `tabStock Ledger Entry` sle join `tabItem` i on i.name = sle.item_code
		where sle.is_cancelled = 0 and sle.actual_qty < 0 and sle.voucher_type = 'Stock Entry' and sle.warehouse = %(wh)s
			and sle.posting_date >= %(since)s and i.disabled = 0
		group by sle.item_code order by qty desc limit %(limit)s""",
		{"wh": _warehouse(), "since": add_days(nowdate(), -cint(days)), "limit": cint(limit)},
		as_dict=True,
	)


# ------------------------------------------------------------------ notifications


@frappe.whitelist()
@_reads("center.use")
def notifications():
	"""What needs action now, plus this user's notification history."""
	meds = [_with_status(r) for r in _medicine_rows()]
	exp = expiring()
	pending = [r for r in requests(limit=50) if r.state == "pending" and r.can_decide]
	log = frappe.get_all(
		"Notification Log",
		filters={"for_user": frappe.session.user},
		fields=["name", "subject", "creation", "`read`", "document_type", "document_name", "type"],
		order_by="creation desc",
		limit_page_length=40,
	)
	for n in log:
		n.subject = frappe.utils.strip_html(n.subject or "")
	return {
		"expired": [r for r in exp if r.expired],
		"low": sorted([m for m in meds if m.is_low or m.is_out], key=lambda m: m.stock - m.minimum),
		"expiring": [r for r in exp if not r.expired],
		"pending": pending,
		"issues": _issues_to_decide(),
		"log": log,
		"unread": len([n for n in log if not n.read]),
	}


@frappe.whitelist(methods=["POST"])
@_reads("center.use")
def mark_notifications_read():
	frappe.db.set_value(
		"Notification Log", {"for_user": frappe.session.user, "read": 0}, "read", 1, update_modified=False
	)
	return {"ok": True}


# imported last: health.py uses the helpers above
from sky_healthcare import centers, health
