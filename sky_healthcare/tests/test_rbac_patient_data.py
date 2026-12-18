"""Phase 3: patient data outside the patient screens, practitioners, and vital signs taken by nurses."""

import frappe
from frappe.utils import add_days, nowdate

from sky_healthcare import api, health, network, rbac
from sky_healthcare.tests.test_rbac_enforcement import RoleCase
from sky_healthcare.tests.utils import make_staff, practitioner_of, run_as, unique

READING = {"temperature": "38,5", "pulse": "92", "bp_systolic": "120", "bp_diastolic": "80"}


class TestStockScreensHidePatients(RoleCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		template = unique("ZZ Care")
		run_as(
			cls.doctor,
			health.save_procedure_template,
			template=template,
			items=[{"medicine": cls.medicine, "qty": 1}],
		)
		cls.first_name = unique("ZZ Hidden")
		cls.patient = run_as(cls.nurse, health.save_patient, first_name=cls.first_name, sex="Female")["name"]
		run_as(cls.nurse, health.record_procedure, patient=cls.patient, template=template)

	def answers(self, user):
		return {
			"movements": run_as(user, api.movements, medicine=self.medicine),
			"medicine": run_as(user, api.medicine, self.medicine),
			"dashboard": run_as(user, api.dashboard),
			"medicines": run_as(user, api.medicines),
			"expiring": run_as(user, api.expiring, days=3650),
			"requests": run_as(user, api.requests),
			"stock out requests": run_as(user, api.issues),
			"notifications": run_as(user, api.notifications),
			"treatment types": run_as(user, health.procedure_templates),
		}

	def test_no_patient_name_or_id_reaches_the_stock_manager_or_the_clinic_admin(self):
		for user in (self.stock, self.admin):
			for screen, answer in self.answers(user).items():
				with self.subTest(user=user, screen=screen):
					text = frappe.as_json(answer)
					self.assertNotIn(self.first_name, text)
					self.assertNotIn(self.patient, text)

	def test_rows_from_before_treatments_hide_the_patient_too(self):
		entry = frappe.db.get_value("Stock Entry", {"custom_recipient": ["like", f"%{self.first_name}%"]})
		frappe.db.set_value("Stock Entry", entry, "custom_reason", "Dispensed to a patient")
		self.addCleanup(frappe.db.set_value, "Stock Entry", entry, "custom_reason", api.TREATMENT_REASON)
		for user in (self.stock, self.admin):
			with self.subTest(user=user):
				rows = run_as(user, api.movements, medicine=self.medicine)
				self.assertIn("Dispensed to a patient", [r.reason for r in rows])
				self.assertNotIn(self.first_name, frappe.as_json(rows))
		self.assertIn(
			self.first_name, frappe.as_json(run_as(self.nurse, api.movements, medicine=self.medicine))
		)

	def test_the_treatment_stays_visible_as_stock_used(self):
		rows = run_as(self.stock, api.movements, medicine=self.medicine)
		used = [r for r in rows if r.reason == api.TREATMENT_REASON]
		self.assertTrue(used)
		self.assertTrue(all(r.recipient is None and r.qty == 1 for r in used))

	def test_doctors_and_nurses_still_see_who_was_treated(self):
		for user in (self.nurse, self.doctor):
			rows = run_as(user, api.movements, medicine=self.medicine)
			with self.subTest(user=user):
				self.assertIn(self.first_name, frappe.as_json(rows))


class TestPractitioners(RoleCase):
	def active(self, user):
		return frappe.db.get_value("Healthcare Practitioner", {"user_id": user}, "status") == "Active"

	def test_only_doctors_and_nurses_are_practitioners(self):
		self.assertTrue(self.active(self.doctor))
		self.assertTrue(self.active(self.nurse))
		self.assertIsNone(practitioner_of(self.stock))
		self.assertIsNone(practitioner_of(self.admin))

	def test_a_doctor_who_becomes_stock_manager_keeps_a_disabled_practitioner(self):
		user = make_staff(rbac.DOCTOR, center=self.center)
		practitioner = practitioner_of(user)
		network.save_staff(email=user, full_name="Test Staff", center=self.center, roles=[rbac.STOCK_MANAGER])
		self.assertEqual(practitioner_of(user), practitioner)
		self.assertFalse(self.active(user))

	def test_sync_all_disables_people_without_a_clinical_role(self):
		user = make_staff(rbac.NURSE, center=self.center)
		frappe.get_doc("User", user).remove_roles(rbac.NURSE)
		health.sync_all_practitioners()
		self.assertFalse(self.active(user))

	def test_sync_all_leaves_a_practitioner_used_in_the_desk_only(self):
		email = f"{frappe.generate_hash(length=10)}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Desk", "send_welcome_email": 0}
		).insert()
		frappe.get_doc(
			{"doctype": "Healthcare Practitioner", "first_name": "Desk", "status": "Active", "user_id": email}
		).insert()
		health.sync_all_practitioners()
		self.assertTrue(self.active(email))

	def test_only_doctors_can_be_chosen_for_a_consultation(self):
		listed = {r.user_id for r in run_as(self.nurse, health.practitioners)}
		self.assertIn(self.doctor, listed)
		self.assertNotIn(self.nurse, listed)
		patient = self.patient_by(self.nurse)
		with self.assertRaises(frappe.ValidationError):
			run_as(
				self.doctor,
				health.save_consultation,
				patient=patient,
				practitioner=practitioner_of(self.nurse),
				notes="Seen",
			)


class TestNurseVitals(RoleCase):
	def record(self, user, patient, **kwargs):
		return run_as(
			user, health.save_vitals, patient=patient, vitals=kwargs.pop("vitals", READING), **kwargs
		)

	def test_a_nurse_records_vital_signs_that_appear_in_the_file(self):
		patient = self.patient_by(self.nurse)
		name = self.record(self.nurse, patient)["name"]
		vs = frappe.get_doc("Vital Signs", name)
		self.assertEqual((vs.docstatus, vs.temperature, vs.owner), (1, "38.5", self.nurse))
		self.assertEqual(vs.get("custom_health_center"), self.center)
		row = next(v for v in run_as(self.doctor, health.patient, patient).vitals if v.name == name)
		self.assertEqual(row.bp, "120/80")
		self.assertEqual((row.by, row.can_cancel), ("Test Staff", True))  # a doctor may cancel it

	def test_people_without_the_right_and_other_centers_are_refused(self):
		patient = self.patient_by(self.nurse)
		for user in (self.stock, self.admin):
			with self.subTest(user=user):
				self.refused(user, health.save_vitals, patient=patient, vitals=READING)
		with self.assertRaises(frappe.DoesNotExistError):
			self.record(self.elsewhere, patient)

	def test_readings_are_checked(self):
		patient = self.patient_by(self.nurse)
		for bad in ({}, {"pulse": "fast"}, {"temperature": "-1"}, {"weight": "nan"}, {"pulse": "inf"}):
			with self.subTest(bad=bad), self.assertRaises(frappe.ValidationError):
				self.record(self.nurse, patient, vitals=bad)
		with self.assertRaises(frappe.ValidationError):
			self.record(self.nurse, patient, date=add_days(nowdate(), 1))

	def test_a_reading_sent_twice_is_saved_once(self):
		patient = self.patient_by(self.nurse)
		client_id = frappe.generate_hash()
		first = self.record(self.nurse, patient, client_id=client_id)
		again = self.record(self.nurse, patient, client_id=client_id)
		self.assertEqual(again, {"name": first["name"], "duplicate": True})

	def test_the_author_or_a_doctor_cancels_a_reading(self):
		patient = self.patient_by(self.nurse)
		other_nurse = make_staff(rbac.NURSE, center=self.center)
		name = self.record(self.nurse, patient)["name"]
		self.refused(other_nurse, health.cancel_vitals, name)
		self.refused(self.stock, health.cancel_vitals, name)
		run_as(self.doctor, health.cancel_vitals, name)
		self.assertEqual(frappe.db.get_value("Vital Signs", name, "docstatus"), 2)
		self.assertNotIn(name, [v.name for v in run_as(self.nurse, health.patient, patient).vitals])
		mine = self.record(self.nurse, patient)["name"]
		run_as(self.nurse, health.cancel_vitals, mine)
		self.assertEqual(frappe.db.get_value("Vital Signs", mine, "docstatus"), 2)

	def test_a_consultation_reading_is_changed_from_its_consultation_only(self):
		patient = self.patient_by(self.nurse)
		encounter = run_as(
			self.doctor, health.save_consultation, patient=patient, notes="Seen", vitals=READING, finish=1
		)["name"]
		name = frappe.db.get_value("Vital Signs", {"encounter": encounter}, "name")
		with self.assertRaises(frappe.ValidationError):
			run_as(self.doctor, health.cancel_vitals, name)
