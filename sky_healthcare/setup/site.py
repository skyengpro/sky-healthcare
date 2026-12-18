"""Set up a whole site for Healthcare Management in one command.

	bench --site <site> execute sky_healthcare.setup.site.setup --kwargs "{'config': '/path/to/site-setup.json'}"

Without a config file it only does the parts that need no choices (roles, fields, categories, units,
dosages, notifications, store). See `site-setup.example.json` next to this file for every option.

Every step is safe to run again and creates no duplicates. Users, medicines and treatment types that
already exist are kept; docs/default_install_configuration.md lists what is overwritten. New users
without a password in the config get a generated one, printed once at the end.
"""

import json
from pathlib import Path

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from sky_healthcare import centers
from sky_healthcare.setup import install

DOSAGE_FORMS = [
	"Tablet",
	"Capsule",
	"Syrup",
	"Injection",
	"Cream / Ointment",
	"Drops",
	"Inhaler",
	"Powder / Sachet",
	"Suppository",
	"Other",
]
# Frappe Health ships these on install; they are added here only if a site is missing them
DOSAGES = {
	"Once Daily": [("09:00:00", 1)],
	"BID": [("09:00:00", 1), ("21:00:00", 1)],
	"TID": [("09:00:00", 1), ("14:00:00", 1), ("21:00:00", 1)],
	"QID": [("09:00:00", 1), ("13:00:00", 1), ("17:00:00", 1), ("21:00:00", 1)],
}
DURATIONS = [(n, p) for p in ("Day", "Week", "Month") for n in range(1, 4)]


def setup(config: str | None = None):
	"""Run every setup step. `config` is the path of a JSON file (see site-setup.example.json)."""
	cfg = _read_config(config) if config else {}
	report = {"steps": [], "users": [], "warnings": []}
	# a bench command, run by the site operator: the steps below create roles, users and settings
	frappe.set_user("Administrator")  # nosemgrep

	_setup_wizard(cfg.get("company"), cfg.get("admin_user"), report)
	install.after_install()
	report["steps"].append(
		"roles, custom fields, categories, units, notifications, stock accounts, Medical Store"
	)
	_system_settings(cfg.get("company") or {}, report)
	_dosages(report)
	_check_inventory_account(report)
	# keep the base setup even if a later, optional step (users, medicines) fails
	frappe.db.commit()  # nosemgrep

	_centers(cfg.get("centers", []), report)
	for user in cfg.get("users", []):
		report["users"].append(_user(user))
	# the catalogue is shared; the opening stock goes to the first center
	with centers.acting_in(_first_center()):
		medicines = _medicines(cfg.get("medicines", []), report)
		_treatment_types(cfg.get("treatment_types", []), medicines, report)
	frappe.db.commit()  # nosemgrep

	_print(report)
	return {"ok": True, "warnings": report["warnings"]}


# ------------------------------------------------------------------ steps


def _setup_wizard(company, admin_user, report):
	"""Create the company and finish the ERPNext setup wizard, unless it was already done."""
	if frappe.is_setup_complete():
		report["steps"].append(f"setup wizard already done (company {install.default_company()})")
		return
	if not company or not company.get("name"):
		frappe.throw(_("The setup wizard is not done yet: give a 'company' in the config (see the example)."))
	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	year = getdate(nowdate()).year
	args = {
		"language": company.get("language", "English"),
		"country": company.get("country", "Cameroon"),
		"timezone": company.get("timezone", "Africa/Douala"),
		"currency": company.get("currency", "XAF"),
		"company_name": company["name"],
		"company_abbr": company.get("abbr") or "".join(w[0] for w in company["name"].split())[:5].upper(),
		"chart_of_accounts": "Standard",
		"fy_start_date": f"{year}-01-01",
		"fy_end_date": f"{year}-12-31",
		"domains": ["Healthcare"],
		"setup_demo": 0,
	}
	if admin_user:
		args.update(
			full_name=admin_user["full_name"],
			email=admin_user["email"],
			password=admin_user.get("password") or install.random_password(),
		)
		report["users"].append(
			{
				"email": admin_user["email"],
				"role": "System Manager (desk)",
				"password": args["password"],
				"new": True,
			}
		)
	result = setup_complete(args)
	if result.get("status") != "ok":
		frappe.throw(_("The setup wizard failed: {0}").format(result))
	report["steps"].append(f"setup wizard done (company {company['name']})")


def _system_settings(company, report):
	"""Local formats, and no public sign-up: accounts are created by an administrator."""
	ss = frappe.get_single("System Settings")
	ss.date_format = company.get("date_format", "dd-mm-yyyy")
	ss.time_format = "HH:mm"
	ss.number_format = company.get("number_format", "#,###.##")
	ss.float_precision = ss.float_precision or "3"
	if company.get("timezone"):
		ss.time_zone = company["timezone"]
	if company.get("app_language"):
		ss.language = company["app_language"]
	ss.save(ignore_permissions=True)
	frappe.db.set_single_value("Website Settings", "disable_signup", 1)
	report["steps"].append("system settings: local date format, sign-up disabled")


def _dosages(report):
	"""Dosage forms for medicines, and the usual dosages and durations for prescriptions."""
	if not frappe.db.exists("DocType", "Dosage Form"):
		return
	added = 0
	for form in DOSAGE_FORMS:
		if not frappe.db.exists("Dosage Form", form):
			frappe.get_doc({"doctype": "Dosage Form", "dosage_form": form}).insert(ignore_permissions=True)
			added += 1
	for name, times in DOSAGES.items():
		if not frappe.db.exists("Prescription Dosage", name):
			frappe.get_doc(
				{
					"doctype": "Prescription Dosage",
					"dosage": name,
					"dosage_strength": [{"strength_time": t, "strength": s} for t, s in times],
				}
			).insert(ignore_permissions=True)
			added += 1
	for number, period in DURATIONS:
		name = f"{number} {period}"
		if not frappe.db.exists("Prescription Duration", name):
			frappe.get_doc({"doctype": "Prescription Duration", "number": number, "period": period}).insert(
				ignore_permissions=True
			)
			added += 1
	report["steps"].append(f"dosage forms, dosages and durations ({added} added)")


def _check_inventory_account(report):
	company = install.default_company()
	missing = install.missing_stock_accounts(company)
	if missing:
		report["warnings"].append(
			f"Company {company} has no {', '.join(missing)} and its chart offers none: "
			"stock cannot be recorded until one is set."
		)


def _first_center():
	return frappe.db.get_value("Health Center", {}, "name", order_by="creation asc")


def _centers(rows, report):
	"""Extra centers, each with its own medical store. The first center comes from the install.

	A row is {name, region, town, responsible}, or only a name: the details are then filled in later in the app.
	"""
	added = []
	for row in rows:
		row = {"name": row} if isinstance(row, str) else row
		if not frappe.db.exists("Health Center", row["name"]):
			doc = frappe.get_doc(
				{
					"doctype": "Health Center",
					"center_name": row["name"],
					"company": install.default_company(),
					**{k: row.get(k) for k in ("region", "town", "responsible", "phone", "address")},
				}
			)
			doc.flags.details_later = True
			doc.insert(ignore_permissions=True)
			added.append(row["name"])
	if rows:
		report["steps"].append(f"health centers ({len(added)} added, {len(rows) - len(added)} already there)")


# "staff" is the setup files' word from before the roles were split: it still means nurse and stock manager.
ROLE_KEYS = {
	"admin": ["Clinic Admin"],
	"doctor": ["Clinic Doctor"],
	"nurse": ["Clinic Nurse"],
	"stock": ["Clinic Stock Manager"],
	"staff": ["Clinic Nurse", "Clinic Stock Manager"],
}


def _center_roles(value):
	"""One key or role name, or a list of them -> role names."""
	out = []
	for key in value if isinstance(value, list) else [value]:
		out += ROLE_KEYS.get(key, [key])
	return list(dict.fromkeys(out))


def _user(u):
	"""An app user (and their doctor profile), created like the admin space does."""
	from sky_healthcare.network import save_staff

	email = u["email"].strip().lower()
	new = not frappe.db.exists("User", email)
	password = u.get("password") or (install.random_password() if new else None)
	if u.get("role") == "network":
		role = centers.NETWORK_ADMIN
		_network_admin(email, u["full_name"], password)
	else:
		roles = _center_roles(u.get("role", "staff"))
		role = ", ".join(roles)
		center = u.get("center") or _first_center()
		# the configuration names both the center and the roles, so a manager who moves is confirmed
		save_staff(
			email=email,
			full_name=u["full_name"],
			roles=roles,
			center=center,
			password=password,
			confirm_admin=1,
		)
	if u.get("language"):
		frappe.db.set_value("User", email, "language", u["language"])
	return {"email": email, "role": role, "password": password if new else "(unchanged)", "new": new}


def _medicines(rows, report):
	"""Optional starting catalogue. Existing medicines (same name) are left as they are."""
	from sky_healthcare.api import save_medicine

	codes, added = {}, 0
	for m in rows:
		code = frappe.db.get_value("Item", {"item_name": m["name"]}, "name")
		if not code:
			stock = m.get("stock") or {}
			kind = m.get("kind", "medicine")
			code = save_medicine(
				name=m["name"],
				kind=kind,
				category=m.get("category", "Other Consumable" if kind == "consumable" else "Other Medicine"),
				unit=m.get("unit", "Nos" if kind == "consumable" else "Tablet"),
				form=m.get("form"),
				strength=m.get("strength"),
				minimum=m.get("minimum", 0),
				qty=stock.get("qty", 0),
				expiry=stock.get("expiry"),
				lot=stock.get("lot"),
			)["code"]
			added += 1
		codes[m["name"]] = code
	if rows:
		report["steps"].append(f"medicines ({added} added, {len(rows) - added} already there)")
	return codes


def _treatment_types(rows, medicines, report):
	"""Optional treatment types with the medicines each one uses."""
	if not rows:
		return
	from sky_healthcare.health import has_health, save_procedure_template

	if not has_health():
		report["warnings"].append("Frappe Health is not installed: treatment types were skipped.")
		return
	added = 0
	for t in rows:
		if frappe.db.exists("Clinical Procedure Template", t["name"]):
			continue
		items = []
		for i in t.get("medicines", []):
			code = medicines.get(i["medicine"]) or frappe.db.get_value(
				"Item", {"item_name": i["medicine"]}, "name"
			)
			if not code:
				report["warnings"].append(
					f"Treatment type {t['name']}: medicine {i['medicine']} not found, left out."
				)
				continue
			items.append({"medicine": code, "qty": i.get("qty", 1)})
		save_procedure_template(template=t["name"], items=items, description=t.get("description"))
		added += 1
	report["steps"].append(f"treatment types ({added} added, {len(rows) - added} already there)")


def _network_admin(email, full_name, password):
	"""A network administrator: admin space only, no center."""
	user = (
		frappe.get_doc("User", email)
		if frappe.db.exists("User", email)
		else frappe.get_doc(
			{"doctype": "User", "email": email, "send_welcome_email": 0, "user_type": "Website User"}
		)
	)
	parts = full_name.strip().split(" ", 1)
	user.first_name, user.last_name = parts[0], parts[1] if len(parts) > 1 else ""
	if not any(r.role == centers.NETWORK_ADMIN for r in user.get("roles", [])):
		user.append("roles", {"role": centers.NETWORK_ADMIN})
	if password:
		user.new_password = password
	user.flags.ignore_permissions = True
	user.save()


# ------------------------------------------------------------------ helpers


def _read_config(path):
	# bench commands run from the sites folder; also accept a path relative to the bench folder
	for p in (Path(path), Path(frappe.utils.get_bench_path()) / path):
		if p.is_file():
			return json.loads(p.read_text())
	frappe.throw(_("Config file not found: {0}").format(path))


def _print(report):
	print("\nHealthcare Management: site setup finished")
	for s in report["steps"]:
		print(f"  done   {s}")
	for w in report["warnings"]:
		print(f"  WARN   {w}")
	if report["users"]:
		print("\n  Users (passwords are shown once, keep them safe):")
		for u in report["users"]:
			print(f"    {u['email']:<36} {u['role']:<22} {'new' if u['new'] else 'kept':<5} {u['password']}")
	print(f"\n  Open: {frappe.utils.get_url('/sky-healthcare')}\n")
