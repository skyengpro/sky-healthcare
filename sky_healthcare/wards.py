"""Wards and beds of a health center, kept as Frappe Health service units.

Tree: company root > center (group) > ward (group) > bed (inpatient occupancy).
A ward or bed is named "{label} - {parent docname without the company suffix}". Names stay unique
per company, and Frappe Health adds the suffix back to make the docname.
"""

import frappe
from frappe import _

from sky_healthcare import centers

DOCTYPE = "Healthcare Service Unit"
BED_TYPE = "Inpatient Bed"
MAX_LABEL = 40


def _tail(parent, company):
	return " - " + parent.removesuffix(" - " + frappe.get_cached_value("Company", company, "abbr"))


def label_of(unit_name, parent, company):
	return unit_name.removesuffix(_tail(parent, company))


def _clean(label, what):
	label = " ".join((label or "").split())
	if not label:
		frappe.throw(_("Please enter the name of the {0}").format(what))
	if len(label) > MAX_LABEL:
		frappe.throw(_("The name of the {0} is too long").format(what))
	return label


def _company_root(company):
	filters = {"company": company, "is_group": 1, "parent_healthcare_service_unit": ["is", "not set"]}
	root = frappe.db.get_value(DOCTYPE, filters)
	if not root:
		from healthcare.healthcare.utils import create_healthcare_service_unit_tree_root

		create_healthcare_service_unit_tree_root(frappe._dict(name=company))
		root = frappe.db.get_value(DOCTYPE, filters)
	return root


def center_root(center):
	"""The center's own group of units, made the first time a ward is added."""
	doc = frappe.get_doc("Health Center", center)
	if doc.service_unit and frappe.db.exists(DOCTYPE, doc.service_unit):
		return doc.service_unit
	parent = _company_root(doc.company)
	unit = _insert(doc.name, parent, doc.company, center, unit_name=doc.name, is_group=1)
	doc.db_set("service_unit", unit, update_modified=False)
	return unit


def _insert(label, parent, company, center, unit_name=None, **fields):
	unit_name = unit_name or label + _tail(parent, company)
	if len(unit_name) > 130:
		frappe.throw(_("The name {0} is too long").format(label))
	if frappe.db.exists(DOCTYPE, {"healthcare_service_unit_name": unit_name, "company": company}):
		frappe.throw(_("{0} already exists in this center").format(label), frappe.DuplicateEntryError)
	unit = frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"healthcare_service_unit_name": unit_name,
			"parent_healthcare_service_unit": parent,
			"company": company,
			centers.FIELD: center,
			**fields,
		}
	)
	unit.insert(ignore_permissions=True)
	return unit.name


def _unit(name):
	"""A ward or bed of a center (never a center's or company's root)."""
	unit = frappe.db.get_value(
		DOCTYPE,
		name,
		[
			"name",
			"healthcare_service_unit_name",
			"parent_healthcare_service_unit as parent",
			"is_group",
			"occupancy_status",
			"company",
			f"{centers.FIELD} as center",
		],
		as_dict=True,
	)
	root = unit and frappe.db.get_value("Health Center", unit.center, "service_unit")
	if not unit or not root or unit.name == root:
		frappe.throw(_("Ward or bed not found"), frappe.DoesNotExistError)
	unit.kind = "ward" if unit.is_group else "bed"
	return unit


def tree(center):
	"""Wards of a center with their beds and whether each bed is free."""
	root, company = frappe.db.get_value("Health Center", center, ["service_unit", "company"])
	if not root:
		return []
	rows = frappe.get_all(
		DOCTYPE,
		filters={centers.FIELD: center, "name": ["!=", root]},
		fields=[
			"name",
			"healthcare_service_unit_name",
			"parent_healthcare_service_unit",
			"is_group",
			"occupancy_status",
		],
		order_by="lft asc",
	)
	wards = {
		r.name: {"name": r.name, "label": label_of(r.healthcare_service_unit_name, root, company), "beds": []}
		for r in rows
		if r.is_group and r.parent_healthcare_service_unit == root
	}
	for r in rows:
		ward = wards.get(r.parent_healthcare_service_unit)
		if ward is not None and not r.is_group:
			ward["beds"].append(
				{
					"name": r.name,
					"label": label_of(r.healthcare_service_unit_name, ward["name"], company),
					"occupied": r.occupancy_status == "Occupied",
				}
			)
	for ward in wards.values():
		ward["beds"].sort(key=lambda b: b["label"])
	return sorted(wards.values(), key=lambda w: w["label"])


def add_ward(center, label):
	doc = frappe.get_doc("Health Center", center)
	return _insert(_clean(label, _("ward")), center_root(center), doc.company, center, is_group=1)


def add_bed(ward, label):
	ward = _unit(ward)
	if ward.kind != "ward":
		frappe.throw(_("Please choose a ward"))
	return _insert(
		_clean(label, _("bed")),
		ward.name,
		ward.company,
		ward.center,
		is_group=0,
		service_unit_type=BED_TYPE,
		occupancy_status="Vacant",
	)


def rename(name, label):
	unit = _unit(name)
	label = _clean(label, _(unit.kind))
	if unit.kind == "bed" and unit.occupancy_status == "Occupied":
		# saving a bed marks it vacant (Frappe Health), so an occupied one is left alone
		frappe.throw(_("This bed is occupied. Rename it once the patient has left."))
	unit_name = label + _tail(unit.parent, unit.company)
	if unit_name == unit.healthcare_service_unit_name:
		return unit.name
	if frappe.db.exists(DOCTYPE, {"healthcare_service_unit_name": unit_name, "company": unit.company}):
		frappe.throw(_("{0} already exists in this center").format(label), frappe.DuplicateEntryError)
	doc = frappe.get_doc(DOCTYPE, unit.name)
	doc.healthcare_service_unit_name = unit_name
	doc.save(ignore_permissions=True)
	return doc.name


def remove(name):
	unit = _unit(name)
	if unit.kind == "ward" and frappe.db.exists(DOCTYPE, {"parent_healthcare_service_unit": unit.name}):
		frappe.throw(_("Remove the beds of this ward first."))
	if unit.kind == "bed":
		if unit.occupancy_status == "Occupied":
			frappe.throw(_("This bed is occupied and cannot be removed."))
		if frappe.db.exists("Inpatient Occupancy", {"service_unit": unit.name}):
			frappe.throw(_("Patients have stayed in this bed, so it stays in the records."))
	frappe.delete_doc(DOCTYPE, unit.name, ignore_permissions=True)
