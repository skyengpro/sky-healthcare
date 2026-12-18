"""Hospital stays: a doctor keeps a patient after a consultation, until discharge.

Uses Frappe Health's Inpatient Record: the stay is created from the consultation (admission
encounter), admitted to a free bed of the center, then discharged. Online only.
"""

import html

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, get_datetime, getdate, now_datetime

from sky_healthcare import centers, wards
from sky_healthcare.api import _reads, _writes

IN_HOSPITAL = ("Admission Scheduled", "Admitted", "Discharge Scheduled")
MAX_NOTE = 1000


def _require_health():
	from sky_healthcare.health import _require_health as require

	require()


def stay_days(admitted, discharged=None):
	"""Calendar days from admission to discharge (or today). A same-day stay counts as one day."""
	if not admitted:
		return None
	end = getdate(discharged) if discharged else getdate(now_datetime())
	return max(1, date_diff(end, getdate(admitted)))


def _bed(unit):
	"""Ward and bed labels of a service unit, as the admin named them."""
	row = frappe.db.get_value(
		wards.DOCTYPE,
		unit,
		["healthcare_service_unit_name", "parent_healthcare_service_unit", "company"],
		as_dict=True,
	)
	if not row:
		return {"bed": unit, "ward": None}
	parent = frappe.db.get_value(
		wards.DOCTYPE,
		row.parent_healthcare_service_unit,
		["healthcare_service_unit_name", "parent_healthcare_service_unit"],
		as_dict=True,
	)
	ward = (
		wards.label_of(
			parent.healthcare_service_unit_name, parent.parent_healthcare_service_unit, row.company
		)
		if parent and parent.parent_healthcare_service_unit
		else None
	)
	return {
		"bed": wards.label_of(
			row.healthcare_service_unit_name, row.parent_healthcare_service_unit, row.company
		),
		"ward": ward,
	}


def _row(r):
	occupancy = frappe.get_all(
		"Inpatient Occupancy",
		filters={"parent": r.name, "parenttype": "Inpatient Record"},
		fields=["service_unit", "check_in", "check_out", "left"],
		order_by="idx desc",
		limit=1,
	)
	r.update(_bed(occupancy[0].service_unit) if occupancy else {"bed": None, "ward": None})
	r.in_hospital = r.status in IN_HOSPITAL
	r.days = stay_days(r.admitted_datetime, r.discharge_datetime)
	r.consultation = r.admission_encounter
	# stored escaped (a Text Editor field); the app shows it as plain text
	r.discharge_note = html.unescape(frappe.utils.strip_html(r.discharge_note or "")).strip()
	return r


def stays(patient=None, in_hospital=False):
	"""Hospital stays of this center, newest first."""
	filters = {centers.FIELD: centers.name(), "status": ["!=", "Cancelled"]}
	if patient:
		filters["patient"] = patient
	if in_hospital:
		filters["status"] = ["in", IN_HOSPITAL]
	rows = frappe.get_all(
		"Inpatient Record",
		filters=filters,
		fields=[
			"name",
			"patient",
			"patient_name",
			"status",
			"admitted_datetime",
			"discharge_datetime",
			"expected_discharge",
			"admission_encounter",
			"admission_instruction as note",
			"discharge_note",
			"admission_practitioner",
		],
		order_by="admitted_datetime desc, creation desc",
		limit=200,
	)
	names = {r.admission_practitioner for r in rows if r.admission_practitioner}
	doctors = dict(
		frappe.get_all(
			"Healthcare Practitioner",
			filters={"name": ["in", list(names)]},
			fields=["name", "practitioner_name"],
			as_list=True,
		)
	)
	for r in rows:
		r.practitioner_name = doctors.get(r.admission_practitioner)
	return [_row(r) for r in rows]


@frappe.whitelist()
@_reads("patient.read")
def in_hospital():
	"""Patients in hospital now, in this center."""
	_require_health()
	return stays(in_hospital=True)


@frappe.whitelist()
@_reads("stay.manage")
def free_beds():
	"""Free beds of this center, by ward."""
	_require_health()
	out = []
	for ward in wards.tree(centers.name()):
		beds = [b for b in ward["beds"] if not b["occupied"]]
		if beds:
			out.append({"name": ward["name"], "label": ward["label"], "beds": beds})
	return out


def _locked(doctype, name, fields, changed):
	"""Read a row and hold it until commit, so two admissions run one after the other.

	When another request changed the row since this one started, MariaDB refuses the read.
	"""
	try:
		return frappe.db.get_value(doctype, name, fields, as_dict=True, for_update=True)
	except frappe.QueryDeadlockError:
		frappe.throw(changed)


def _check_bed(bed):
	unit = _locked(
		wards.DOCTYPE,
		bed,
		["name", "is_group", "inpatient_occupancy", "occupancy_status", centers.FIELD],
		_("This bed is already taken. Please choose a free bed."),
	)
	if not unit or unit.get(centers.FIELD) != centers.name() or unit.is_group or not unit.inpatient_occupancy:
		frappe.throw(_("Bed not found"), frappe.DoesNotExistError)
	if unit.occupancy_status != "Vacant":
		frappe.throw(_("This bed is already taken. Please choose a free bed."))


@frappe.whitelist(methods=["POST"])
@_writes("stay.manage")
def admit(
	consultation: str,
	bed: str,
	admitted_at: str | None = None,
	expected_days: int | str | None = None,
	note: str | None = None,
):
	"""Keep a patient in hospital after a finished consultation, in a free bed of this center."""
	from healthcare.healthcare.doctype.inpatient_record.inpatient_record import create_inpatient_record

	_require_health()
	centers.check("Patient Encounter", consultation, "Consultation")
	enc = frappe.db.get_value(
		"Patient Encounter",
		consultation,
		["name", "patient", "practitioner", "docstatus", "encounter_date", "company"],
		as_dict=True,
	)
	if enc.docstatus != 1:
		frappe.throw(_("Finish the consultation before admitting the patient"))
	_locked("Patient", enc.patient, "name", _("This patient's file just changed. Please try again."))
	current = frappe.db.get_value(
		"Inpatient Record",
		{"patient": enc.patient, "status": ["in", IN_HOSPITAL]},
		["name", "admission_encounter"],
		as_dict=True,
	)
	if current and current.admission_encounter == consultation:
		return {"name": current.name}  # already done (the first answer was lost)
	if current:
		frappe.throw(_("This patient is already in hospital."))
	_check_bed(bed)
	admitted_at = get_datetime(admitted_at) if admitted_at else now_datetime()
	if admitted_at > now_datetime():
		frappe.throw(_("The admission time cannot be in the future"))
	if getdate(admitted_at) < getdate(enc.encounter_date):
		frappe.throw(_("The admission cannot be before the consultation"))
	days = cint(expected_days) or None
	if days is not None and not 0 < days <= 365:
		frappe.throw(_("The expected stay must be between 1 and 365 days"))
	note = (note or "").strip()
	if len(note) > MAX_NOTE:
		frappe.throw(_("The note is too long"))

	name = create_inpatient_record(
		{
			"patient": enc.patient,
			"admission_encounter": enc.name,
			"admission_practitioner": enc.practitioner,
			"primary_practitioner": enc.practitioner,
			"admission_ordered_for": getdate(admitted_at),
			"admission_service_unit_type": wards.BED_TYPE,
			"expected_length_of_stay": days,
			"admission_instruction": note,
			"company": centers.current().company,
		}
	)
	record = frappe.get_doc("Inpatient Record", name)
	expected = add_days(getdate(admitted_at), days) if days else None
	record.admit(bed, admitted_at, expected)
	return {"name": name}


@frappe.whitelist(methods=["POST"])
@_writes("stay.manage")
def discharge(name: str, note: str | None = None):
	"""The patient leaves hospital now. Their bed becomes free."""
	_require_health()
	centers.check("Inpatient Record", name, "Hospital stay")
	record = frappe.get_doc("Inpatient Record", name)
	if record.status == "Discharged":
		return {"name": name}  # already done (the first answer was lost)
	if record.status not in ("Admitted", "Discharge Scheduled"):
		frappe.throw(_("This patient is not in hospital."))
	note = (note or "").strip()
	if len(note) > MAX_NOTE:
		frappe.throw(_("The note is too long"))
	if note:
		record.discharge_note = frappe.utils.escape_html(note)
	record.discharge()
	return {"name": name, "days": stay_days(record.admitted_datetime, record.discharge_datetime)}
