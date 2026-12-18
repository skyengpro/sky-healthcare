import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, now_datetime, nowdate

from sky_healthcare import centers, health, inpatient, wards
from sky_healthcare.tests.utils import make_center, make_staff, run_as, unique


class TestHospitalStays(IntegrationTestCase):
	"""Admission after a consultation, a free bed of the center, discharge, and the days counted."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.center, cls.other = make_center(), make_center()
		cls.staff = make_staff(center=cls.center)
		cls.outsider = make_staff(center=cls.other)
		ward = wards.add_ward(cls.center, "Ward H")
		cls.beds = [wards.add_bed(ward, f"Bed {i}") for i in (1, 2)]
		cls.other_bed = wards.add_bed(wards.add_ward(cls.other, "Ward H"), "Bed 1")

	def setUp(self):
		for bed in self.beds:
			frappe.db.set_value("Healthcare Service Unit", bed, "occupancy_status", "Vacant")

	def consultation(self, finish=1):
		patient = run_as(self.staff, health.save_patient, first_name=unique("ZZ Patient"), sex="Male")["name"]
		enc = run_as(
			self.staff, health.save_consultation, patient=patient, notes="Keep for observation", finish=finish
		)
		return patient, enc["name"]

	def admit(self, enc, bed=None, **kwargs):
		return run_as(self.staff, inpatient.admit, consultation=enc, bed=bed or self.beds[0], **kwargs)[
			"name"
		]

	def test_admit_and_discharge(self):
		patient, enc = self.consultation()
		since = add_to_date(now_datetime(), hours=-1)
		name = self.admit(enc, admitted_at=str(since), expected_days=3, note="Drip twice a day")

		record = frappe.get_doc("Inpatient Record", name)
		self.assertEqual(record.status, "Admitted")
		self.assertEqual(record.admission_encounter, enc)
		self.assertEqual(record.get(centers.FIELD), self.center)
		self.assertEqual(str(record.expected_discharge), add_days(since.date(), 3).isoformat())
		self.assertEqual(record.inpatient_occupancies[0].service_unit, self.beds[0])
		self.assertEqual(
			frappe.db.get_value("Healthcare Service Unit", self.beds[0], "occupancy_status"), "Occupied"
		)
		self.assertEqual(frappe.db.get_value("Patient", patient, "inpatient_status"), "Admitted")

		file = run_as(self.staff, health.patient, patient)
		self.assertEqual(file.in_hospital.name, name)
		self.assertEqual((file.in_hospital.bed, file.in_hospital.ward), ("Bed 1", "Ward H"))
		self.assertEqual(file.in_hospital.days, 1)
		self.assertEqual([(b["ward"], b["bed"]) for b in file.in_hospital.beds], [("Ward H", "Bed 1")])
		self.assertIn(name, [s.name for s in run_as(self.staff, inpatient.in_hospital)])
		self.assertNotIn(
			self.beds[0], [b["name"] for w in run_as(self.staff, inpatient.free_beds) for b in w["beds"]]
		)

		result = run_as(self.staff, inpatient.discharge, name=name, note="Better <b>& home</b>")
		record.reload()
		self.assertEqual(record.status, "Discharged")
		self.assertIsNotNone(record.discharge_datetime)
		self.assertEqual(str(record.discharge_ordered_date), nowdate())
		self.assertEqual(result["days"], 1)
		self.assertEqual(
			frappe.db.get_value("Healthcare Service Unit", self.beds[0], "occupancy_status"), "Vacant"
		)
		self.assertFalse(frappe.db.get_value("Patient", patient, "inpatient_status"))
		self.assertNotIn(name, [s.name for s in run_as(self.staff, inpatient.in_hospital)])
		file = run_as(self.staff, health.patient, patient)
		self.assertFalse(file.in_hospital)
		# the note comes back as the doctor typed it, for the app to show as text
		self.assertEqual(file.stays[0].discharge_note, "Better <b>& home</b>")
		self.assertEqual(file.stays[0].note, "Drip twice a day")
		# a second discharge (lost answer) changes nothing
		run_as(self.staff, inpatient.discharge, name=name)

	def test_the_dashboard_shows_the_bed_then_the_day_the_patient_left(self):
		patient, enc = self.consultation()
		before = run_as(self.staff, health.care_summary)["hospital"]
		name = self.admit(enc)

		hospital = run_as(self.staff, health.care_summary)["hospital"]
		stay = next(s for s in hospital["now"] if s.name == name)
		self.assertEqual((stay.patient, stay.ward, stay.bed), (patient, "Ward H", "Bed 1"))
		self.assertEqual(hospital["count"], before["count"] + 1)
		self.assertEqual((hospital["beds"], hospital["free_beds"]), (2, 1))
		other = run_as(self.outsider, health.care_summary)["hospital"]
		self.assertEqual((other["now"], other["left"], other["free_beds"]), ([], [], 1))

		run_as(self.staff, inpatient.discharge, name=name)
		hospital = run_as(self.staff, health.care_summary)["hospital"]
		self.assertNotIn(name, [s.name for s in hospital["now"]])
		self.assertEqual(hospital["left"][0].name, name)
		self.assertIsNotNone(hospital["left"][0].discharge_datetime)
		self.assertEqual(hospital["free_beds"], 2)

	def test_days_are_calendar_days_with_one_minimum(self):
		self.assertEqual(inpatient.stay_days("2026-01-01 23:00", "2026-01-01 23:30"), 1)
		self.assertEqual(inpatient.stay_days("2026-01-01 23:00", "2026-01-02 08:00"), 1)
		self.assertEqual(inpatient.stay_days("2026-01-01 08:00", "2026-01-04 10:00"), 3)
		self.assertIsNone(inpatient.stay_days(None))

	def test_discharge_is_allowed_with_a_treatment_still_to_do(self):
		template = run_as(self.staff, health.save_procedure_template, template=unique("ZZ Care"), items=[])[
			"name"
		]
		patient = run_as(self.staff, health.save_patient, first_name=unique("ZZ Patient"), sex="Male")["name"]
		enc = run_as(
			self.staff, health.save_consultation, patient=patient, notes="x", treatments=[template], finish=1
		)["name"]
		name = self.admit(enc)
		self.assertTrue(run_as(self.staff, health.treatments_requested, patient=patient))
		run_as(self.staff, inpatient.discharge, name=name)
		self.assertEqual(frappe.db.get_value("Inpatient Record", name, "status"), "Discharged")

	def test_admitting_twice_from_the_same_consultation_returns_the_stay(self):
		_, enc = self.consultation()
		self.assertEqual(self.admit(enc), self.admit(enc, bed=self.beds[1]))
		self.assertEqual(
			frappe.db.get_value("Healthcare Service Unit", self.beds[1], "occupancy_status"), "Vacant"
		)

	def test_refusals(self):
		patient, enc = self.consultation()
		_, draft = self.consultation(finish=0)
		cases = [
			({"consultation": draft}, "Finish the consultation"),
			({"consultation": enc, "bed": self.other_bed}, "Bed not found"),
			({"consultation": enc, "bed": wards._unit(self.beds[0]).parent}, "Bed not found"),
			({"consultation": enc, "admitted_at": str(add_to_date(now_datetime(), hours=2))}, "future"),
			(
				{"consultation": enc, "admitted_at": add_days(nowdate(), -3) + " 10:00"},
				"before the consultation",
			),
			({"consultation": enc, "expected_days": 400}, "between 1 and 365"),
		]
		for kwargs, message in cases:
			with self.subTest(message), self.assertRaisesRegex(frappe.ValidationError, message):
				run_as(self.staff, inpatient.admit, **{"bed": self.beds[0], **kwargs})

		self.admit(enc)
		_, again = self.consultation()
		with self.assertRaisesRegex(frappe.ValidationError, "already taken"):
			self.admit(again)
		second = run_as(self.staff, health.save_consultation, patient=patient, notes="again", finish=1)[
			"name"
		]
		with self.assertRaisesRegex(frappe.ValidationError, "already in hospital"):
			self.admit(second, bed=self.beds[1])

	def test_another_center_cannot_see_or_discharge_the_stay(self):
		_, enc = self.consultation()
		name = self.admit(enc)
		with self.assertRaises(frappe.DoesNotExistError):
			run_as(self.outsider, inpatient.discharge, name=name)
		with self.assertRaises(frappe.DoesNotExistError):
			run_as(self.outsider, inpatient.admit, consultation=enc, bed=self.other_bed)
		self.assertNotIn(name, [s.name for s in run_as(self.outsider, inpatient.in_hospital)])
		self.assertEqual(
			[b["name"] for w in run_as(self.outsider, inpatient.free_beds) for b in w["beds"]],
			[self.other_bed],
		)
