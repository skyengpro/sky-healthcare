"""Health centers: where each user works, and the checks that keep one center's data out of another.

App calls run as Administrator after the role check, so Frappe user permissions never apply.
Every read and write of center data goes through `current()` and `check()` instead.
"""

from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils import now_datetime

from sky_healthcare import rbac

FIELD = "custom_health_center"
NETWORK_ADMIN = "Health Network Admin"
# a record of another center answers "not found", so its existence is not revealed
NOT_FOUND = frappe.DoesNotExistError

# Batch stock in one warehouse, the way ERPNext counts it (get_available_batches): ledger rows that
# are not cancelled, joined to their batch bundle entries. Batch.batch_qty adds up every warehouse.
BATCH_STOCK = """
	select sbe.batch_no, sle.item_code, sum(sbe.qty) as qty
	from `tabStock Ledger Entry` sle
	join `tabSerial and Batch Entry` sbe on sbe.parent = sle.serial_and_batch_bundle
	where sle.is_cancelled = 0 and sle.warehouse = %(wh)s
	group by sbe.batch_no, sle.item_code
"""


class NoCenter(frappe.PermissionError):
	"""The user is not assigned to an enabled health center."""


def _user():
	return frappe.flags.sky_healthcare_user or frappe.session.user


def _cache():
	if not hasattr(frappe.local, "sky_healthcare_centers"):
		frappe.local.sky_healthcare_centers = {}
	return frappe.local.sky_healthcare_centers


def clear_cache():
	_cache().clear()


def user_center(user):
	return frappe.db.get_value("User", user, FIELD) if user else None


def current():
	"""The caller's center: name, company, warehouse, service_unit. Refuses a user without one."""
	user = _user()
	cache = _cache()
	if user not in cache:
		name = user_center(user)
		row = name and frappe.db.get_value(
			"Health Center", name, ["name", "company", "warehouse", "service_unit", "enabled"], as_dict=True
		)
		if not row:
			frappe.throw(
				_("Your account is not assigned to a health center. Ask the network administrator."), NoCenter
			)
		if not row.enabled:
			frappe.throw(
				_("Your health center is closed in the app. Ask the network administrator."), NoCenter
			)
		cache[user] = row
	return cache[user]


def name():
	return current().name


@contextmanager
def acting_in(center):
	"""Run operator scripts and tests as if the current user worked in `center`."""
	row = frappe.db.get_value(
		"Health Center", center, ["name", "company", "warehouse", "service_unit", "enabled"], as_dict=True
	)
	if not row:
		frappe.throw(_("Health center {0} not found").format(center))
	cache, user = _cache(), _user()
	saved = cache.get(user)
	cache[user] = row
	try:
		yield row
	finally:
		cache.pop(user, None)
		if saved:
			cache[user] = saved


def check(doctype, docname, label=None):
	"""Refuse a record that does not exist or belongs to another center."""
	if not docname or frappe.db.get_value(doctype, docname, FIELD) != name():
		frappe.throw(_("{0} not found").format(_(label or doctype)), NOT_FOUND)


def of_warehouse(warehouse):
	return frappe.db.get_value("Health Center", {"warehouse": warehouse}, "name") if warehouse else None


def batch_stock(warehouse, item_code=None):
	"""{batch_no: qty} with stock left in one warehouse, optionally for one medicine."""
	rows = frappe.db.sql(BATCH_STOCK, {"wh": warehouse}, as_dict=True)
	return {r.batch_no: r.qty for r in rows if r.qty > 0 and (not item_code or r.item_code == item_code)}


def roles_of(user):
	"""The center roles a user holds, in the order of `rbac.CENTER_ROLES`."""
	held = frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User"}, pluck="role")
	return [role for role in rbac.CENTER_ROLES if role in held]


def assign(user, center, by=None):
	"""Move a user to a center. The open assignment is closed, so the log shows where they worked.

	The log also keeps the roles held on arrival: save the user's roles before calling this.
	"""
	if not frappe.db.get_value("Health Center", center, "enabled"):
		frappe.throw(_("Please choose an open health center"))
	if user_center(user) == center and frappe.db.exists(
		"Health Center Assignment", {"user": user, "health_center": center, "to_datetime": ["is", "not set"]}
	):
		return False
	now = now_datetime()
	for open_row in frappe.get_all(
		"Health Center Assignment", filters={"user": user, "to_datetime": ["is", "not set"]}, pluck="name"
	):
		frappe.db.set_value("Health Center Assignment", open_row, "to_datetime", now)
	frappe.get_doc(
		{
			"doctype": "Health Center Assignment",
			"user": user,
			"health_center": center,
			"from_datetime": now,
			"roles": "\n".join(roles_of(user)),
			"assigned_by": by or _user(),
		}
	).insert(ignore_permissions=True)
	frappe.db.set_value("User", user, FIELD, center, update_modified=False)
	frappe.clear_document_cache("User", user)
	_cache().pop(user, None)
	return True


def guard_user_center(doc, method=None):
	"""User validate: a person changes center only through `assign`, which keeps the transfer log.

	Read-only fields are not enforced on save, so without this a user could move themselves to another center.
	"""
	if not doc.meta.has_field(FIELD):  # not installed yet
		return
	before = None if doc.is_new() else frappe.db.get_value("User", doc.name, FIELD)
	if (doc.get(FIELD) or None) != before:
		frappe.throw(
			_("Only the network administrator can move a person to another health center."),
			frappe.PermissionError,
		)


# ------------------------------------------------------------------ stamping (doc_events before_insert)

PATIENT_DOCTYPES = (
	"Patient Encounter",
	"Clinical Procedure",
	"Vital Signs",
	"Inpatient Record",
	"Medication Request",
	"Service Request",
)


def _warehouses(doc):
	found = [doc.get("from_warehouse"), doc.get("to_warehouse"), doc.get("set_warehouse")]
	for row in doc.get("items") or []:
		found += [row.get("s_warehouse"), row.get("t_warehouse"), row.get("warehouse")]
	return [w for w in dict.fromkeys(found) if w]


def stamp(doc, method=None):
	"""Give a new record its center: from its warehouse for stock, from its patient for care records."""
	if doc.doctype == "Material Request":
		_split_by_center(doc)
	if doc.doctype in PATIENT_DOCTYPES and doc.get("patient"):
		patient_center = frappe.db.get_value("Patient", doc.patient, FIELD)
		if doc.get(FIELD) and patient_center and doc.get(FIELD) != patient_center:
			frappe.throw(_("This patient belongs to another health center."), frappe.PermissionError)
		doc.set(FIELD, doc.get(FIELD) or patient_center)
	elif not doc.get(FIELD):
		found = (of_warehouse(warehouse) for warehouse in _warehouses(doc))
		doc.set(FIELD, next((center for center in found if center), None))


def _split_by_center(doc):
	"""ERPNext groups automatic reorder requests by company: give each center its own request."""
	groups = {}
	for row in doc.get("items") or []:
		groups.setdefault(of_warehouse(row.warehouse), []).append(row)
	if len(groups) < 2:
		return
	first, *others = groups
	for center in others:
		copy = frappe.copy_doc(doc)
		copy.set("items", [r.as_dict(no_default_fields=True) for r in groups[center]])
		copy.set(FIELD, center)
		copy.flags.ignore_permissions = copy.flags.ignore_mandatory = True
		copy.insert()
		if doc.get("auto_created_via_reorder"):  # ERPNext submits the request right after inserting it
			copy.submit()
	doc.set("items", groups[first])
	for idx, row in enumerate(doc.items, 1):
		row.idx = idx
	doc.set(FIELD, first)
