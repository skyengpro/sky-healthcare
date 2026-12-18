"""Network administration: health centers, the people who work in them, and the list of their patients.

Only `Health Network Admin` (or System Manager) may call these. They manage centers and accounts.
They see who is registered in each center (`patients`), never a patient's file, the stock or the requests.
"""

import json

import frappe
from frappe import _
from frappe.utils import cint

from sky_healthcare import centers, health, rbac, wards
from sky_healthcare.api import APP_ROLES, _owner, _reads, _roles, _user_names, _writes

# Roles the network admin gives to center staff, by ticking them. What each allows is in sky_healthcare.rbac.
ASSIGNABLE_ROLES = rbac.CENTER_ROLES
MAX_PAGE = 100

# ------------------------------------------------------------------ centers


@frappe.whitelist()
@_reads("network.manage")
def companies():
	return frappe.get_all("Company", fields=["name", "abbr", "default_currency"], order_by="name")


@frappe.whitelist()
@_reads("network.manage")
def health_centers():
	"""Every center with its number of active staff, and of beds in all and taken (never by whom)."""
	rows = frappe.get_all(
		"Health Center",
		fields=[
			"name",
			"center_name",
			"enabled",
			"company",
			"warehouse",
			"region",
			"town",
			"responsible",
			"phone",
			"address",
			"creation",
		],
		order_by="center_name asc",
	)
	counts = dict(
		frappe.db.sql(
			"""select u.custom_health_center, count(distinct u.name) from `tabUser` u
			join `tabHas Role` hr on hr.parent = u.name and hr.parenttype = 'User'
			where u.enabled = 1 and hr.role in %(roles)s group by u.custom_health_center""",
			{"roles": APP_ROLES},
		)
	)
	beds = {
		center: (total, cint(taken))
		for center, total, taken in frappe.db.sql(
			"""select custom_health_center, count(*), sum(occupancy_status = 'Occupied')
			from `tabHealthcare Service Unit`
			where is_group = 0 and inpatient_occupancy = 1 group by custom_health_center"""
		)
	}
	for r in rows:
		r.staff = counts.get(r.name, 0)
		r.beds, r.beds_taken = beds.get(r.name, (0, 0))
	return rows


@frappe.whitelist(methods=["POST"])
@_writes("network.manage")
def save_health_center(
	center_name: str,
	company: str | None = None,
	phone: str | None = None,
	address: str | None = None,
	enabled: int | bool | str = 1,
	name: str | None = None,
	region: str | None = None,
	town: str | None = None,
	responsible: str | None = None,
):
	"""Create a center (with its own medical store) or edit one. A center is closed, never deleted.

	A new center needs its region, town and responsible (checked by the DocType). Left out of an edit, they are kept.
	"""
	center_name = " ".join((center_name or "").split())
	if not center_name:
		frappe.throw(_("Please enter the name of the center"))
	if len(center_name) > 100:
		frappe.throw(_("The center name is too long"))
	fields = {"phone": (phone or "").strip(), "address": (address or "").strip(), "enabled": cint(enabled)}
	details = {"region": region, "town": town, "responsible": responsible}
	fields.update({k: v for k, v in details.items() if v is not None})
	if name:
		doc = frappe.get_doc("Health Center", name)
		if doc.center_name != center_name:
			if frappe.db.exists("Health Center", center_name):
				frappe.throw(
					_("A center named {0} already exists").format(center_name), frappe.DuplicateEntryError
				)
			doc.center_name = center_name
		doc.update(fields)
		doc.save(ignore_permissions=True)
		return {"name": doc.name}
	if frappe.db.exists("Health Center", center_name):
		frappe.throw(_("A center named {0} already exists").format(center_name), frappe.DuplicateEntryError)
	company = company or frappe.defaults.get_global_default("company")
	if not company or not frappe.db.exists("Company", company):
		frappe.throw(_("Please choose the company of the center"))
	doc = frappe.get_doc(
		{"doctype": "Health Center", "center_name": center_name, "company": company, **fields}
	)
	doc.insert(ignore_permissions=True)
	return {"name": doc.name}


# ------------------------------------------------------------------ wards and beds


@frappe.whitelist()
@_reads("network.manage")
def center_wards(center: str):
	"""Wards and beds of a center. Shows whether a bed is taken, never by whom."""
	if not frappe.db.exists("Health Center", center):
		frappe.throw(_("Health center not found"), frappe.DoesNotExistError)
	return wards.tree(center)


@frappe.whitelist(methods=["POST"])
@_writes("network.manage")
def save_ward(label: str, center: str | None = None, name: str | None = None):
	if name:
		return {"name": wards.rename(name, label)}
	if not center or not frappe.db.exists("Health Center", center):
		frappe.throw(_("Health center not found"), frappe.DoesNotExistError)
	return {"name": wards.add_ward(center, label)}


@frappe.whitelist(methods=["POST"])
@_writes("network.manage")
def save_bed(label: str, ward: str | None = None, name: str | None = None):
	if name:
		return {"name": wards.rename(name, label)}
	if not ward:
		frappe.throw(_("Please choose a ward"))
	return {"name": wards.add_bed(ward, label)}


@frappe.whitelist(methods=["POST"])
@_writes("network.manage")
def remove_unit(name: str):
	"""Remove an empty ward, or a bed no patient has used."""
	wards.remove(name)
	return {"name": name}


# ------------------------------------------------------------------ patients


@frappe.whitelist()
@_reads("network.manage")
def patients(
	center: str | None = None, search: str | None = None, start: int | str = 0, limit: int | str = 20
):
	"""One page of the active patients of every center, sorted by center then by name.

	Only who they are and how to reach them. Nothing medical (blood group, allergies, hospital stay,
	treatments) is returned: a patient's file stays with the staff of their center.
	"""
	health._require_health()
	search = (search or "").strip()
	values = {
		"center": center or None,
		"name": f"%{search}%" if search else None,
		"phone": f"%{''.join(search.split())}%",
		"start": max(cint(start), 0),
		"limit": min(max(cint(limit), 1), MAX_PAGE),
	}
	rows = frappe.db.sql(
		"""select p.name, p.patient_name, p.sex, p.dob, p.mobile, p.creation,
			p.custom_health_center as center, hc.center_name
		from `tabPatient` p left join `tabHealth Center` hc on hc.name = p.custom_health_center
		where p.status = 'Active' and (%(center)s is null or p.custom_health_center = %(center)s)
			and (%(name)s is null or p.patient_name like %(name)s or replace(p.mobile, ' ', '') like %(phone)s)
		order by hc.center_name is null, hc.center_name, p.patient_name, p.name
		limit %(limit)s offset %(start)s""",
		values,
		as_dict=True,
	)
	# the same conditions as above, for the number of pages
	total = frappe.db.sql(
		"""select count(*) from `tabPatient` p
		where p.status = 'Active' and (%(center)s is null or p.custom_health_center = %(center)s)
			and (%(name)s is null or p.patient_name like %(name)s or replace(p.mobile, ' ', '') like %(phone)s)""",
		values,
	)[0][0]
	for r in rows:
		r.age = health._age(r.pop("dob"))
	return {"rows": rows, "total": total}


# ------------------------------------------------------------------ staff


def _staff_rows(user=None):
	return frappe.db.sql(
		"""select distinct u.name, u.full_name, u.email, u.enabled, u.last_login, u.custom_health_center as center, hr.role
		from `tabUser` u join `tabHas Role` hr on hr.parent = u.name and hr.parenttype = 'User'
		where hr.role in %(roles)s and (%(user)s is null or u.name = %(user)s) order by u.full_name""",
		{"roles": APP_ROLES, "user": user},
		as_dict=True,
	)


@frappe.whitelist()
@_reads("network.manage")
def staff(center: str | None = None):
	"""People who work in the centers, one row each, with their roles and current center."""
	out = {}
	for u in _staff_rows():
		role = u.pop("role")
		out.setdefault(u.name, {**u, "roles": []})["roles"].append(role)
	rows = list(out.values())
	for r in rows:
		r["roles"] = sorted(set(r["roles"]), key=ASSIGNABLE_ROLES.index)
	return [r for r in rows if r["center"] == center] if center else rows


def _role_list(roles):
	if isinstance(roles, str):
		try:
			roles = json.loads(roles)
		except ValueError:
			roles = [roles]
	if not isinstance(roles, list | tuple) or not roles:
		frappe.throw(_("Please choose at least one role"))
	if any(r not in ASSIGNABLE_ROLES for r in roles):
		frappe.throw(_("Invalid role"))
	return list(dict.fromkeys(roles))


@frappe.whitelist()
@_reads("network.manage")
def staff_history(email: str):
	"""Where a person worked (kind "center") and how their roles changed (kind "roles"), newest first."""
	if not _staff_rows(email):
		frappe.throw(_("Staff member not found"), frappe.DoesNotExistError)
	rows = frappe.get_all(
		"Health Center Assignment",
		filters={"user": email},
		fields=["health_center", "from_datetime", "to_datetime", "assigned_by", "roles"],
	)
	for r in rows:
		r.update(kind="center", at=r.from_datetime, roles=(r.roles or "").splitlines())
	rows += _role_changes(email)
	names = _user_names(r.assigned_by for r in rows)
	for r in rows:
		r.by = names.get(r.assigned_by, r.assigned_by)
	return sorted(rows, key=lambda r: r["at"], reverse=True)


def _role_changes(user):
	"""Center roles given and taken, read from the change history Frappe keeps of every User.

	Nothing else of that history is returned: it also holds the person's other fields and roles.
	"""
	out = []
	for version in frappe.get_all(
		"Version",
		filters={"ref_doctype": "User", "docname": user, "data": ["like", '%["roles",%']},
		fields=["creation", "owner", "data"],
		order_by="creation desc",
		limit=MAX_PAGE,
	):
		data = json.loads(version.data)
		added = {row.get("role") for table, row in data.get("added") or [] if table == "roles"}
		removed = {row.get("role") for table, row in data.get("removed") or [] if table == "roles"}
		for table, _idx, _name, changes in data.get("row_changed") or []:
			for field, old, new in changes if table == "roles" else []:
				if field == "role":
					removed.add(old)
					added.add(new)
		# a role in both was only written again
		given = [r for r in ASSIGNABLE_ROLES if r in added - removed]
		taken = [r for r in ASSIGNABLE_ROLES if r in removed - added]
		if given or taken:
			out.append(
				frappe._dict(
					kind="roles", at=version.creation, added=given, removed=taken, assigned_by=version.owner
				)
			)
	return out


@frappe.whitelist(methods=["POST"])
@_writes("network.manage")
def save_staff(
	email: str,
	full_name: str,
	center: str,
	roles: list | str | None = None,
	password: str | None = None,
	enabled: int | bool | str = 1,
	confirm_admin: int | bool | str = 0,
):
	"""Create or update a center user. A new center moves the person there; their past records stay where they were made.

	Without `roles`, an existing user keeps theirs. A new user needs at least one.
	Roles follow a person who moves. Clinic Admin gives authority over the new center, so it needs `confirm_admin`.
	"""
	roles = _role_list(roles) if roles is not None else None
	if not center or not frappe.db.get_value("Health Center", center, "enabled"):
		frappe.throw(_("Please choose an open health center"))
	email = (email or "").strip().lower()
	if not email:
		frappe.throw(_("Please enter the email"))
	if frappe.db.exists("User", email):
		user = frappe.get_doc("User", email)
		current = {r.role for r in user.roles}
		if centers.NETWORK_ADMIN in current:
			frappe.throw(_("A network administrator cannot also work in a center."))
		if (current - set(ASSIGNABLE_ROLES)) and "System Manager" not in _roles():
			frappe.throw(
				_("This user has other access in the system and can only be changed by the system manager.")
			)
	else:
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "send_welcome_email": 0, "user_type": "Website User"}
		)
	if roles is None:
		roles = [r.role for r in user.get("roles", []) if r.role in ASSIGNABLE_ROLES]
		if not roles:
			frappe.throw(_("Please choose at least one role"))
	held = {r.role for r in user.get("roles", [])}
	was_in = None if user.is_new() else centers.user_center(user.name)
	if (
		was_in
		and was_in != center
		and rbac.CLINIC_ADMIN in held
		and rbac.CLINIC_ADMIN in roles
		and not cint(confirm_admin)
	):
		frappe.throw(_("Please confirm that this person also manages the new center, or remove that role."))
	parts = (full_name or "").strip().split(" ", 1)
	user.first_name = parts[0] or email
	user.last_name = parts[1] if len(parts) > 1 else ""
	user.enabled = cint(enabled)
	# only the roles that change are written, so the change history shows those alone
	for row in list(user.get("roles", [])):
		if row.role in ASSIGNABLE_ROLES and row.role not in roles:
			user.remove(row)
	for role in roles:
		if role not in held:
			user.append("roles", {"role": role})
	if password:
		user.new_password = password
	user.flags.ignore_permissions = True
	user.flags.ignore_password_policy = False
	user.save()
	moved = centers.assign(user.name, center, by=_owner())
	health.sync_practitioner(user.name)  # every app user is also a doctor profile in Frappe Health
	return {"name": user.name, "center": center, "roles": roles, "moved": moved}
