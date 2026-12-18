import secrets

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

# What each center role may do is in sky_healthcare.rbac.
ROLES = [
	"Clinic Admin",
	"Clinic Doctor",
	"Clinic Nurse",
	"Clinic Stock Manager",
	"Health Network Admin",
]
DEFAULT_ADMIN = "clinic.admin@gmail.com"
# Site-wide. Re-applied at each migration; docs/default_install_configuration.md explains each one.
STOCK_SETTINGS = {
	"enable_serial_and_batch_no_for_item": 1,
	"use_serial_batch_fields": 1,
	"pick_serial_and_batch_based_on": "Expiry",
	"auto_indent": 1,
}
# Stock account created for the medical store when the chart has no usable one (non-group, type "Stock").
# On a SYSCOHADA chart it goes under 33 "Autres approvisionnements": a clinic consumes its medicines in care.
INVENTORY_ACCOUNT = {
	"ohada": "Médicaments et consommables médicaux",
	"other": "Medicines and Medical Supplies",
}
OHADA_INVENTORY_PARENT = "33"
# SYSCOHADA counterpart of class 33 in the income statement, used as the Stock Adjustment Account
OHADA_STOCK_ADJUSTMENT = "6033"
CATEGORIES = [
	"Analgesic",
	"Antibiotic",
	"Antimalarial",
	"Antihypertensive",
	"Antidiabetic",
	"Antiseptic",
	"Vitamin / Supplement",
	"Vaccine",
	"Gastrointestinal",
	"Respiratory",
	"Other Medicine",
]
# Not "Consumable": ERPNext ships a group of that name that cannot hold categories.
CONSUMABLE_CATEGORIES = [
	"Gloves and Protection",
	"Dressings and Bandages",
	"Syringes and Needles",
	"Infusion and Catheters",
	"Tests and Laboratory",
	"Cleaning and Disinfection",
	"Other Consumable",
]
UOMS = [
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
	"Pair",
	"Roll",
]
FORMS = (
	"Tablet\nCapsule\nSyrup\nInjection\nCream / Ointment\nDrops\nInhaler\nPowder / Sachet\nSuppository\nOther"
)
REASONS = (
	"\nDispensed to a patient\nTransfer to another store or department\nDamaged stock\nExpired stock\nOther authorized adjustment"
	"\nUsed in a procedure"
)


def center_field(insert_after):
	"""The center a record belongs to, stamped when the app writes it (sky_healthcare.centers)."""
	return {
		"fieldname": "custom_health_center",
		"label": "Health Center",
		"fieldtype": "Link",
		"options": "Health Center",
		"read_only": 1,
		"search_index": 1,
		"in_standard_filter": 1,
		"insert_after": insert_after,
	}


CUSTOM_FIELDS = {
	"User": [center_field("enabled")],
	"Item": [
		{
			"fieldname": "custom_client_id",
			"label": "Client ID",
			"fieldtype": "Data",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"insert_after": "custom_location",
		},
		{
			"fieldname": "custom_dosage_form",
			"label": "Dosage Form",
			"fieldtype": "Select",
			"options": FORMS,
			"insert_after": "item_group",
		},
		{
			"fieldname": "custom_strength",
			"label": "Strength",
			"fieldtype": "Data",
			"insert_after": "custom_dosage_form",
		},
		{
			"fieldname": "custom_location",
			"label": "Storage Location",
			"fieldtype": "Data",
			"insert_after": "custom_strength",
		},
	],
	"Stock Entry": [
		{
			"fieldname": "custom_reason",
			"label": "Reason",
			"fieldtype": "Select",
			"options": REASONS,
			"insert_after": "stock_entry_type",
		},
		{
			"fieldname": "custom_recipient",
			"label": "Recipient",
			"fieldtype": "Data",
			"insert_after": "custom_reason",
		},
		# unique id created by the app/PWA so a retried (offline) request is never recorded twice
		{
			"fieldname": "custom_client_id",
			"label": "Client ID",
			"fieldtype": "Data",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"insert_after": "custom_recipient",
		},
		center_field("custom_client_id"),
	],
	"Material Request": [
		{
			"fieldname": "custom_urgency",
			"label": "Urgency",
			"fieldtype": "Select",
			"options": "Routine\nUrgent\nEmergency",
			"default": "Routine",
			"insert_after": "material_request_type",
		},
		{
			"fieldname": "custom_reason",
			"label": "Reason",
			"fieldtype": "Small Text",
			"insert_after": "custom_urgency",
		},
		# the note of an issue request, copied to its Stock Entry when it is approved
		{
			"fieldname": "custom_recipient",
			"label": "Recipient",
			"fieldtype": "Data",
			"depends_on": "eval:doc.material_request_type == 'Material Issue'",
			"insert_after": "custom_reason",
		},
		{
			"fieldname": "custom_client_id",
			"label": "Client ID",
			"fieldtype": "Data",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"insert_after": "custom_recipient",
		},
		{
			"fieldname": "custom_rejected",
			"label": "Rejected",
			"fieldtype": "Check",
			"read_only": 1,
			"no_copy": 1,
			"allow_on_submit": 1,
			"insert_after": "custom_client_id",
		},
		{
			"fieldname": "custom_decision_note",
			"label": "Decision Note",
			"fieldtype": "Small Text",
			"no_copy": 1,
			"allow_on_submit": 1,
			"insert_after": "custom_rejected",
		},
		# "2026-001", or "SKY-MI-2026-001" for an issue: numbered per year, set when the request is created (sky_healthcare.api.number_request)
		{
			"fieldname": "custom_request_number",
			"label": "Request No.",
			"fieldtype": "Data",
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"in_standard_filter": 1,
			"insert_after": "custom_decision_note",
		},
		center_field("custom_request_number"),
	],
}


# only when Frappe Health is installed: these link to its doctypes
HEALTH_FIELDS = {
	"Patient": [
		{
			"fieldname": "custom_client_id",
			"label": "Client ID",
			"fieldtype": "Data",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"insert_after": "mobile",
		},
		center_field("custom_client_id"),
		{
			# only this doctor edits the patient; the clinic administrator or the doctor hands it over
			"fieldname": "custom_assigned_doctor",
			"label": "Assigned Doctor",
			"fieldtype": "Link",
			"options": "User",
			"read_only": 1,
			"search_index": 1,
			"insert_after": "custom_health_center",
		},
	],
	"Vital Signs": [
		center_field("company"),
		{
			"fieldname": "custom_client_id",
			"label": "Client ID",
			"fieldtype": "Data",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"insert_after": "custom_health_center",
		},
	],
	"Medication Request": [center_field("company")],
	"Service Request": [center_field("company")],
	"Inpatient Record": [center_field("company")],
	"Healthcare Service Unit": [center_field("company")],
	"Patient Encounter": [
		{
			"fieldname": "custom_client_id",
			"label": "Client ID",
			"fieldtype": "Data",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"insert_after": "encounter_comment",
		},
		center_field("custom_client_id"),
	],
	"Clinical Procedure Template": [
		{
			"fieldname": "custom_client_id",
			"label": "Client ID",
			"fieldtype": "Data",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"insert_after": "description",
		},
	],
	"Item": [
		{
			"fieldname": "custom_medication",
			"label": "Medication (Health)",
			"fieldtype": "Link",
			"options": "Medication",
			"read_only": 1,
			"no_copy": 1,
			"insert_after": "custom_location",
		},
	],
	"Stock Entry": [
		{
			"fieldname": "custom_clinical_procedure",
			"label": "Clinical Procedure",
			"fieldtype": "Link",
			"options": "Clinical Procedure",
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"insert_after": "custom_recipient",
		},
	],
	"Clinical Procedure": [
		{
			"fieldname": "custom_client_id",
			"label": "Client ID",
			"fieldtype": "Data",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"insert_after": "notes",
		},
		{
			"fieldname": "custom_cancel_reason",
			"label": "Cancel Reason",
			"fieldtype": "Small Text",
			"read_only": 1,
			"no_copy": 1,
			"allow_on_submit": 1,
			"insert_after": "custom_client_id",
		},
		{
			"fieldname": "custom_cancelled_by",
			"label": "Cancelled By",
			"fieldtype": "Link",
			"options": "User",
			"read_only": 1,
			"no_copy": 1,
			"allow_on_submit": 1,
			"insert_after": "custom_cancel_reason",
		},
		center_field("custom_cancelled_by"),
	],
}


def after_install():
	"""First install: everything in `after_migrate`, plus the default administrator and the store."""
	create_roles()
	create_default_admin()
	after_migrate()
	if not erpnext_ready():
		return  # finished by after_setup_wizard once the company exists
	create_warehouse()
	# the setup wizard hook can run outside a request that commits; the store must exist when it ends
	frappe.db.commit()  # nosemgrep


def after_migrate():
	"""Runs on every update. Re-applies the site configuration, overwriting local changes to it.

	The catalogue is only completed: categories and units an administrator added or edited are kept.
	"""
	create_roles()
	create_custom_fields(CUSTOM_FIELDS, update=True)
	from sky_healthcare.api import number_existing_requests

	number_existing_requests()
	if erpnext_ready():
		create_catalogue()
		configure_stock()
		configure_stock_accounts()
	create_alerts()
	setup_health()
	if erpnext_ready():
		ensure_default_center()


def setup_health():
	"""Link the app to Frappe Health: custom fields, and a Medication for every medicine."""
	from sky_healthcare.health import (
		configure_appointment_type,
		has_health,
		open_all_practitioner_records,
		sync_all_medications,
		sync_all_practitioners,
	)
	from sky_healthcare.lab import create_tests

	if not has_health():
		return
	create_custom_fields(HEALTH_FIELDS, update=True)
	if erpnext_ready():
		_insert_if_missing(
			"Item Group",
			"Clinical Procedures",
			item_group_name="Clinical Procedures",
			parent_item_group="All Item Groups",
			is_group=0,
		)
		sync_all_medications()
		create_tests()
		configure_appointment_type()
		sync_all_practitioners()
	open_all_practitioner_records()
	configure_inpatient()


# Healthcare Settings switched on, so a discharge is never blocked by pending treatments or bills
DISCHARGE_SETTINGS = (
	"allow_discharge_despite_unbilled_services",
	"allow_discharge_despite_pending_healthcare_services",
)


def configure_inpatient():
	"""Bed type for admissions, and discharge allowed while treatments or bills are pending (billing is not in the app)."""
	from sky_healthcare.wards import BED_TYPE

	_insert_if_missing(
		"Healthcare Service Unit Type",
		BED_TYPE,
		service_unit_type=BED_TYPE,
		inpatient_occupancy=1,
		allow_appointments=0,
		is_billable=0,
	)
	for field in DISCHARGE_SETTINGS:
		frappe.db.set_single_value("Healthcare Settings", field, 1)


def erpnext_ready():
	"""ERPNext creates its base records (item groups, company) in the setup wizard."""
	return bool(frappe.db.exists("Item Group", "All Item Groups") and default_company())


def after_setup_wizard(args=None):  # nosemgrep
	"""On a site where the app was installed before the setup wizard, finish the setup now."""
	try:
		after_install()
	except frappe.ValidationError:
		# e.g. the new company has no Default Inventory Account yet: never block the setup wizard on it
		frappe.log_error("Healthcare Management setup after the wizard")
		print(
			"Healthcare Management: setup could not finish inside the wizard. After it, run: "
			"bench --site <site> execute sky_healthcare.setup.install.after_install"
		)


def create_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 0}).insert(
				ignore_permissions=True
			)
		else:
			# these users work in the app only, never in the ERPNext desk
			frappe.db.set_value("Role", role, "desk_access", 0)


def random_password():
	# letters, digits and a symbol, so it passes Frappe's password strength check
	return secrets.token_urlsafe(10) + "-7a"


def create_default_admin():
	"""The first clinic administrator. An existing user with this email is left as it is.

	The password is made for this site and printed once: only its hash is stored.
	"""
	if frappe.db.exists("User", DEFAULT_ADMIN):
		return
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": DEFAULT_ADMIN,
			"first_name": "Clinic",
			"last_name": "Admin",
			"send_welcome_email": 0,
			"user_type": "Website User",
			"roles": [{"role": "Clinic Admin"}],
		}
	)
	password = random_password()
	user.new_password = password
	# a site's password policy must not stop the install
	user.flags.ignore_password_policy = True
	user.flags.ignore_permissions = True
	user.insert()
	print(
		"\nHealthcare Management: first administrator (the password is shown once, keep it safe)\n"
		f"    {DEFAULT_ADMIN}    {password}\n"
	)


def _insert_if_missing(doctype, name, **fields):
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **fields}).insert(ignore_permissions=True)


def create_catalogue():
	from sky_healthcare.api import KINDS

	for kind, categories in (("medicine", CATEGORIES), ("consumable", CONSUMABLE_CATEGORIES)):
		root = KINDS[kind]
		_insert_if_missing(
			"Item Group", root, item_group_name=root, parent_item_group="All Item Groups", is_group=1
		)
		for c in categories:
			_insert_if_missing("Item Group", c, item_group_name=c, parent_item_group=root, is_group=0)
	for u in UOMS:
		_insert_if_missing("UOM", u, uom_name=u, enabled=1, must_be_whole_number=1)


def configure_stock():
	"""Batches with expiry dates, earliest expiry first, and automatic reorder requests."""
	settings = frappe.get_single("Stock Settings")
	if any(settings.get(field) != value for field, value in STOCK_SETTINGS.items()):
		settings.update(STOCK_SETTINGS)
		settings.save(ignore_permissions=True)


def default_company():
	return frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name")


def missing_stock_accounts(company):
	"""The Company fields that perpetual inventory needs and that are still empty."""
	values = frappe.db.get_value(
		"Company",
		company,
		["enable_perpetual_inventory", "default_inventory_account", "stock_adjustment_account"],
		as_dict=True,
	)
	if not values or not values.enable_perpetual_inventory:
		return []
	return [f for f in ("default_inventory_account", "stock_adjustment_account") if not values.get(f)]


def configure_stock_accounts(company=None):
	"""Give a company with perpetual inventory the accounts its stock postings need.

	Only fills Company fields that are empty: accounts an administrator chose are kept. Uses a suitable
	account of the chart when there is one, and otherwise creates the medical stock account (SYSCOHADA
	class 33) or types the SYSCOHADA stock variation account 6033. Safe to run again.
	Run by hand: bench --site <site> execute sky_healthcare.setup.install.configure_stock_accounts
	"""
	company = company or default_company()
	if not company:
		return
	missing = missing_stock_accounts(company)
	if "default_inventory_account" in missing:
		account = _inventory_account(company)
		if account:
			frappe.db.set_value("Company", company, "default_inventory_account", account)
	if "stock_adjustment_account" in missing:
		account = _stock_adjustment_account(company)
		if account:
			frappe.db.set_value("Company", company, "stock_adjustment_account", account)
	still_missing = missing_stock_accounts(company)
	if still_missing:
		print(
			f"Healthcare Management: company {company} uses perpetual inventory and its chart has no account "
			f"for {', '.join(still_missing)}. Set it in the Company, or disable perpetual inventory, "
			"before recording stock."
		)


def _leaf(company, **filters):
	return frappe.db.get_value(
		"Account", {"company": company, "is_group": 0, "disabled": 0, **filters}, "name", order_by="lft"
	)


def _group(company, **filters):
	return frappe.db.get_value(
		"Account", {"company": company, "is_group": 1, **filters}, "name", order_by="lft"
	)


def _inventory_account(company):
	account = _leaf(company, account_type="Stock", root_type="Asset")
	if account:
		return account  # the chart already has one (e.g. "Stock In Hand" on the standard chart)
	parent = _group(company, account_number=OHADA_INVENTORY_PARENT, root_type="Asset")
	account_name = INVENTORY_ACCOUNT["ohada" if parent else "other"]
	existing = _leaf(company, account_name=account_name)
	if existing:
		frappe.db.set_value("Account", existing, "account_type", "Stock")
		return existing
	parent = parent or _group(company, account_type="Stock", root_type="Asset")
	if not parent:
		return None
	account = frappe.get_doc(
		{
			"doctype": "Account",
			"company": company,
			"account_name": account_name,
			"account_number": _free_child_number(company, parent),
			"parent_account": parent,
			"account_type": "Stock",
			"is_group": 0,
		}
	)
	account.insert(ignore_permissions=True)
	return account.name


def _stock_adjustment_account(company):
	account = _leaf(company, account_type="Stock Adjustment", root_type="Expense")
	if account:
		return account
	# 6033 is used only while it has no type, so a type set by an accountant is kept
	account = _leaf(
		company, account_number=OHADA_STOCK_ADJUSTMENT, root_type="Expense", account_type=("is", "not set")
	)
	if account:
		frappe.db.set_value("Account", account, "account_type", "Stock Adjustment")
	return account


def _free_child_number(company, parent):
	"""Next free number under a numbered parent (33 -> 331..339), or None if the chart is not numbered."""
	number = frappe.db.get_value("Account", parent, "account_number")
	if not number:
		return None
	for digit in range(1, 10):
		candidate = f"{number}{digit}"
		if not frappe.db.exists("Account", {"company": company, "account_number": candidate}):
			return candidate
	return None


def create_warehouse(company=None):
	"""Create the "Medical Store" warehouse of the site's first center (default company if none given).

	Each center added later gets its own store (see the Health Center DocType).
	"""
	company = company or default_company()
	if not company:
		return  # no company yet (setup wizard not done); run create_warehouse after it
	abbr = frappe.db.get_value("Company", company, "abbr")
	name = f"Medical Store - {abbr}"
	if not frappe.db.exists("Warehouse", name):
		warehouse = frappe.get_doc(
			{
				"doctype": "Warehouse",
				"warehouse_name": "Medical Store",
				"company": company,
				"parent_warehouse": f"All Warehouses - {abbr}",
			}
		)
		# a missing inventory account is reported by configure_stock_accounts; it must not abort the install
		warehouse.flags.ignore_inventory_account_validation = True
		warehouse.insert(ignore_permissions=True)


# Role-based Notifications reach every center, so sky_healthcare.notify sends these per center instead.
OLD_ALERTS = [
	"Expiring: {{ doc.item }} batch {{ doc.name }}",
	"Low stock: reorder requested ({{ doc.name }})",
	"Medical request waiting for approval: {{ doc.name }} ({{ doc.custom_urgency }})",
	"Stock request waiting for approval: {{ doc.name }} ({{ doc.custom_urgency }})",
]


def create_alerts():
	"""Remove the site-wide Notifications the app used to install (see sky_healthcare.notify)."""
	for subject in OLD_ALERTS:
		frappe.db.delete("Notification", {"subject": subject})


# Records stamped with their center. Stock Entry and Material Request are stamped by warehouse below.
CENTER_DOCTYPES = [
	"Patient",
	"Patient Encounter",
	"Clinical Procedure",
	"Vital Signs",
	"Inpatient Record",
	"Medication Request",
	"Service Request",
]


def ensure_default_center():
	"""First center of a site: the company's Medical Store, its users, and every record made before centers.

	Runs only while the site has no center, so later centers are never filled with older data.
	"""
	from sky_healthcare import centers, rbac

	if frappe.db.count("Health Center") or not frappe.db.has_column("User", centers.FIELD):
		return
	company = default_company()
	create_warehouse(company)
	abbr = frappe.db.get_value("Company", company, "abbr")
	warehouse = (
		frappe.db.get_value(
			"Warehouse", {"warehouse_name": "Medical Store", "company": company, "is_group": 0}, "name"
		)
		or f"Medical Store - {abbr}"
	)
	center = frappe.get_doc(
		{"doctype": "Health Center", "center_name": company, "company": company, "warehouse": warehouse}
	)
	center.flags.details_later = True  # the network administrator fills in region, town and responsible
	center.insert(ignore_permissions=True)
	for user in set(
		frappe.get_all(
			"Has Role",
			filters={"role": ["in", list(rbac.CENTER_ROLES)], "parenttype": "User"},
			pluck="parent",
		)
	):
		if not centers.user_center(user):
			centers.assign(user, center.name, by="Administrator")
	for doctype in CENTER_DOCTYPES:
		if frappe.db.table_exists(doctype) and frappe.db.has_column(doctype, centers.FIELD):
			frappe.db.set_value(
				doctype, {centers.FIELD: ["is", "not set"]}, centers.FIELD, center.name, update_modified=False
			)
	frappe.db.sql(
		"""update `tabStock Entry` se set se.custom_health_center = %(c)s
		where ifnull(se.custom_health_center, '') = '' and exists (select 1 from `tabStock Entry Detail` d
			where d.parent = se.name and (d.s_warehouse = %(wh)s or d.t_warehouse = %(wh)s))""",
		{"c": center.name, "wh": warehouse},
	)
	frappe.db.sql(
		"""update `tabMaterial Request` mr set mr.custom_health_center = %(c)s
		where ifnull(mr.custom_health_center, '') = '' and exists (select 1 from `tabMaterial Request Item` d
			where d.parent = mr.name and d.warehouse = %(wh)s)""",
		{"c": center.name, "wh": warehouse},
	)
	return center.name
