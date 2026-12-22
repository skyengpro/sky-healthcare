"""Laboratory tests a doctor asks for in a consultation.

A test is a Lab Test Template of Frappe Health, shared by every center like the treatment types. Finishing the
consultation creates one Service Request per test. A test is not a treatment: it uses nothing from the stock.

Only a center manager adds, edits, prices and deletes tests. The price is Frappe Health's own: the template's rate,
which Frappe Health keeps in the default selling price list. A doctor never sees it.
"""

import frappe
from frappe import _
from frappe.utils import flt

from sky_healthcare import centers, rbac
from sky_healthcare.api import _limit, _reads, _writes
from sky_healthcare.plain_text import escape, unescape

DOCTYPE = "Lab Test Template"
ITEM_GROUP = "Laboratory"
DEPARTMENT = "Pathology"
MAX_NAME = 100
MAX_NOTE = 500
MAX_TESTS = 40
MAX_PRICE = 1_000_000_000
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


def create_test(name, price=0):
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
			**_billing(price),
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


def _price(price):
	"""No price (empty) is 0. Anything else must be a number from 0 to MAX_PRICE."""
	if price is None or str(price).strip() == "":
		return 0.0
	try:
		value = float(str(price).strip())
	except ValueError:
		value = -1.0
	if not 0 <= value <= MAX_PRICE:  # also refuses nan and inf
		frappe.throw(_("Please enter a price between 0 and {0}").format(MAX_PRICE))
	return value


def _billing(price):
	"""Frappe Health bills a test only with a rate above zero: no price means not billed."""
	price = _price(price)
	return {"is_billable": 1 if price else 0, "lab_test_rate": price}


def rows(tests, draft=None):
	"""[{test, note}] from the app -> rows of the encounter's Lab Prescription table.

	Only tests of the list: a center manager adds them. A deleted test is refused, unless the draft (its name)
	already had it.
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
		if not found:
			frappe.throw(_("This laboratory test is not in the list: {0}").format(name))
		if found.disabled and found.name not in kept:
			frappe.throw(_("This laboratory test was deleted from the list: {0}").format(found.name))
		note = escape(str(row.get("note") or "").strip()[:MAX_NOTE])
		out.setdefault(
			found.name, {"lab_test_code": found.name, "lab_test_name": found.name, "lab_test_comment": note}
		)
	return list(out.values())


@frappe.whitelist()
@_reads("center.use")
def lab_tests():
	"""[{name, used}]: tests a doctor can ask for, the ones this center asks for most first.

	A center manager also gets the price of each test. Nobody else does: a doctor asks for a test without it.
	"""
	_require_health()
	priced = rbac.can("lab_test.edit")
	tests = frappe.get_all(
		DOCTYPE, filters={"disabled": 0}, fields=["name", "lab_test_rate"], order_by="name asc"
	)
	used = dict(
		frappe.db.sql(
			"""select template_dn, count(*) from `tabService Request`
			where docstatus = 1 and template_dt = %s and custom_health_center = %s group by template_dn""",
			(DOCTYPE, centers.name()),
		)
	)
	out = []
	for t in tests:
		row = {"name": t.name, "used": used.get(t.name, 0)}
		if priced:
			row["price"] = flt(t.lab_test_rate)
		out.append(row)
	return sorted(out, key=lambda r: -r["used"])


@frappe.whitelist(methods=["POST"])
@_writes("lab_test.edit")
def add_lab_test(name: str, price: float | str | None = None):
	"""Add a test to the list of every center. One that was deleted comes back, with the price given."""
	_require_health()
	name = _clean(name)
	if not name:
		frappe.throw(_("Please enter the name of the laboratory test"))
	_price(price)
	found = frappe.db.get_value(DOCTYPE, name, ["name", "disabled"], as_dict=True)
	if not found:
		return {"name": create_test(name, price), "created": True}
	if found.disabled:
		_update(found.name, price=price, disabled=0)
	return {"name": found.name, "created": bool(found.disabled)}


@frappe.whitelist(methods=["POST"])
@_writes("lab_test.edit")
def update_lab_test(name: str, new_name: str | None = None, price: float | str | None = None):
	"""Rename a test or change its price. The tests already asked follow the new name (Frappe's rename)."""
	_require_health()
	if not frappe.db.get_value(DOCTYPE, {"name": name, "disabled": 0}):
		frappe.throw(_("Laboratory test not found"), frappe.DoesNotExistError)
	new_name = _clean(new_name) or name
	_price(price)
	if new_name != name:
		other = frappe.db.get_value(DOCTYPE, new_name)
		if other and other != name:  # the same name in other letter case is this test
			frappe.throw(_("This laboratory test is already in the list"))
		frappe.rename_doc(DOCTYPE, name, new_name)
	_update(new_name, price=price)
	return {"name": new_name}


@frappe.whitelist(methods=["POST"])
@_writes("lab_test.edit")
def delete_lab_test(name: str):
	"""Take a test off the list of every center (center managers only). What was already asked stays in the files."""
	_require_health()
	if not frappe.db.exists(DOCTYPE, name):
		frappe.throw(_("Laboratory test not found"), frappe.DoesNotExistError)
	_update(name, disabled=1)
	return {"name": name, "deleted": True}


def _update(name, price=None, disabled=None):
	"""Frappe Health renames the service Item of a billed test and keeps its price in the price list
	(`change_in_item`); a test no longer billed has its Item disabled, as Frappe Health does."""
	doc = frappe.get_doc(DOCTYPE, name)
	was_billed = doc.is_billable
	if price is not None:
		doc.update(_billing(price))
	if disabled is not None:
		doc.disabled = disabled
	doc.lab_test_description = doc.lab_test_name
	# a deleted test keeps its Item disabled: Frappe Health's update would enable it again
	doc.change_in_item = 1 if (doc.is_billable or was_billed) and not doc.disabled else 0
	doc.save(ignore_permissions=True)


def of_consultation(name):
	tests = frappe.get_all(
		"Lab Prescription",
		filters={"parent": name, "parenttype": "Patient Encounter", "lab_test_code": ["is", "set"]},
		fields=["lab_test_code as test", "lab_test_comment as note"],
		order_by="idx",
	)
	for t in tests:
		t.note = unescape(t.note)
	return tests


@frappe.whitelist()
@_reads("patient.read")
def requested(patient: str, limit: int | str = 100):
	"""Laboratory tests asked for one patient, newest first."""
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
		limit=_limit(limit),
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
		t.note = unescape(notes.get((t.order_group, t.test)))
	return tests
