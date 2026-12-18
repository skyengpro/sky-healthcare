"""Laboratory tests a doctor asks for in a consultation.

A test is a Lab Test Template of Frappe Health, shared by every center like the treatment types. Finishing the
consultation creates one Service Request per test. A test is not a treatment: it uses nothing from the stock.
"""

import html

import frappe
from frappe import _
from frappe.utils import cint

from sky_healthcare import centers
from sky_healthcare.api import _require_staff, _writes

DOCTYPE = "Lab Test Template"
ITEM_GROUP = "Laboratory"
DEPARTMENT = "Pathology"
MAX_NAME = 100
MAX_NOTE = 500
MAX_TESTS = 40
# a starting list, only completed by a migration; the app translates these names
TESTS = [
	"Malaria Rapid Test",
	"Malaria Blood Smear",
	"Complete Blood Count",
	"Blood Group and Rhesus",
	"Blood Glucose",
	"HbA1c",
	"Creatinine",
	"Urea",
	"Liver Function Tests",
	"Lipid Profile",
	"C-Reactive Protein",
	"HIV Test",
	"Hepatitis B Surface Antigen",
	"Hepatitis C Antibodies",
	"Syphilis Test",
	"Widal Test",
	"Pregnancy Test",
	"Urinalysis",
	"Urine Culture",
	"Stool Examination",
	"Sputum Smear for Tuberculosis",
]


def _require_health():
	from sky_healthcare.health import _require_health as require

	require()


def create_test(name):
	"""Add a test to the shared list. Frappe Health also makes a service Item for it, never a stock item."""
	from sky_healthcare.health import _ensure

	_ensure(
		"Item Group",
		ITEM_GROUP,
		item_group_name=ITEM_GROUP,
		parent_item_group="All Item Groups",
		is_group=0,
	)
	_ensure("Medical Department", DEPARTMENT, department=DEPARTMENT)
	doc = frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"lab_test_name": name,
			# a test kit of the same name may already be in the stock
			"lab_test_code": name if not frappe.db.exists("Item", name) else f"{name} (lab test)",
			"lab_test_group": ITEM_GROUP,
			"department": DEPARTMENT,
			"lab_test_template_type": "Single",
			"lab_test_description": name,
			"is_billable": 0,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def create_tests():
	"""Starting list of tests. One that was deleted in the app is only disabled, so it does not come back."""
	for name in TESTS:
		if not frappe.db.exists(DOCTYPE, name):
			create_test(name)


def _clean(name):
	name = " ".join(str(name or "").split())
	if len(name) > MAX_NAME or "<" in name or ">" in name:
		frappe.throw(
			_("The name of a laboratory test is {0} characters at most, without < or >").format(MAX_NAME)
		)
	return name


def rows(tests, draft=None):
	"""[{test, note}] from the app -> rows of the encounter's Lab Prescription table. A new name joins the list.

	A deleted test is refused, unless the draft (its name) already had it.
	"""
	if not isinstance(tests or [], list) or len(tests or []) > MAX_TESTS:
		frappe.throw(_("Please ask for {0} laboratory tests at most").format(MAX_TESTS))
	kept = {t.test for t in of_consultation(draft)} if draft else set()
	out = {}
	for row in tests or []:
		row = row if isinstance(row, dict) else {"test": row}
		name = _clean(row.get("test"))
		if not name:
			continue
		found = frappe.db.get_value(DOCTYPE, name, ["name", "disabled"], as_dict=True)
		if found and found.disabled and found.name not in kept:
			frappe.throw(_("This laboratory test was deleted from the list: {0}").format(found.name))
		# Frappe Health stores this comment without cleaning it: kept escaped, read back with _note
		note = html.escape(str(row.get("note") or "").strip()[:MAX_NOTE], quote=False)
		test = found.name if found else create_test(name)
		out.setdefault(test, {"lab_test_code": test, "lab_test_name": test, "lab_test_comment": note})
	return list(out.values())


@frappe.whitelist()
def lab_tests():
	"""[{name, used}]: tests a doctor can ask for, the ones this center asks for most first."""
	_require_staff()
	_require_health()
	names = frappe.get_all(DOCTYPE, filters={"disabled": 0}, pluck="name", order_by="name asc")
	used = dict(
		frappe.db.sql(
			"""select template_dn, count(*) from `tabService Request`
			where docstatus = 1 and template_dt = %s and custom_health_center = %s group by template_dn""",
			(DOCTYPE, centers.name()),
		)
	)
	return sorted(({"name": n, "used": used.get(n, 0)} for n in names), key=lambda r: -r["used"])


@frappe.whitelist(methods=["POST"])
@_writes(admin=False)
def add_lab_test(name: str):
	"""Add a test to the list of every center. One that was deleted comes back."""
	_require_health()
	name = _clean(name)
	if not name:
		frappe.throw(_("Please enter the name of the laboratory test"))
	found = frappe.db.get_value(DOCTYPE, name, ["name", "disabled"], as_dict=True)
	if not found:
		return {"name": create_test(name), "created": True}
	if found.disabled:
		_set_disabled(found.name, 0)
	return {"name": found.name, "created": bool(found.disabled)}


@frappe.whitelist(methods=["POST"])
@_writes(admin=True)
def delete_lab_test(name: str):
	"""Take a test off the list of every center (administrators only). What was already asked stays in the files."""
	_require_health()
	if not frappe.db.exists(DOCTYPE, name):
		frappe.throw(_("Laboratory test not found"), frappe.DoesNotExistError)
	_set_disabled(name, 1)
	return {"name": name, "deleted": True}


def _set_disabled(name, disabled):
	doc = frappe.get_doc(DOCTYPE, name)
	doc.disabled = disabled
	doc.save(ignore_permissions=True)


def _note(value):
	return html.unescape(value or "")


def of_consultation(name):
	tests = frappe.get_all(
		"Lab Prescription",
		filters={"parent": name, "parenttype": "Patient Encounter", "lab_test_code": ["is", "set"]},
		fields=["lab_test_code as test", "lab_test_comment as note"],
		order_by="idx",
	)
	for t in tests:
		t.note = _note(t.note)
	return tests


@frappe.whitelist()
def requested(patient: str, limit: int | str = 100):
	"""Laboratory tests asked for one patient, newest first."""
	_require_staff()
	_require_health()
	centers.check("Patient", patient)
	tests = frappe.get_all(
		"Service Request",
		filters={
			"docstatus": 1,
			"template_dt": DOCTYPE,
			"patient": patient,
			centers.FIELD: centers.name(),
		},
		fields=["name", "template_dn as test", "order_date", "practitioner_name", "order_group"],
		order_by="order_date desc, creation desc",
		limit=cint(limit),
	)
	notes = {}
	if tests:
		for r in frappe.get_all(
			"Lab Prescription",
			filters={
				"parenttype": "Patient Encounter",
				"parent": ["in", list({t.order_group for t in tests if t.order_group})],
			},
			fields=["parent", "lab_test_code", "lab_test_comment"],
		):
			notes[r.parent, r.lab_test_code] = r.lab_test_comment
	for t in tests:
		t.note = _note(notes.get((t.order_group, t.test)))
	return tests
