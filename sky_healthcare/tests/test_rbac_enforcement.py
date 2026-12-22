"""Each role, alone, against the real API. The rules come from docs/rbac-and-stock-issue-approval-design.md."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from sky_healthcare import api, centers, health, inpatient, lab, rbac
from sky_healthcare.tests.utils import (
	ensure_stock_adjustment_account,
	make_center,
	make_staff,
	run_as,
	unique,
)


class RoleCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_stock_adjustment_account()
		cls.center = make_center()
		staff = lambda role: make_staff(role, center=cls.center)  # noqa: E731
		cls.doctor, cls.doctor2 = staff(rbac.DOCTOR), staff(rbac.DOCTOR)
		cls.nurse, cls.stock, cls.admin = (
			staff(rbac.NURSE),
			staff(rbac.STOCK_MANAGER),
			staff(rbac.CLINIC_ADMIN),
		)
		cls.elsewhere = make_staff(rbac.DOCTOR, center=make_center())
		cls.medicine = run_as(
			cls.stock, api.save_medicine, name=unique("ZZ Medicine"), category="Other Medicine", unit="Tablet"
		)["code"]
		run_as(
			cls.stock,
			api.add_stock,
			medicine=cls.medicine,
			qty=50,
			expiry=add_days(nowdate(), 300),
			lot=frappe.generate_hash(length=10),
		)

	def refused(self, user, fn, *args, **kwargs):
		with self.assertRaises(frappe.PermissionError):
			run_as(user, fn, *args, **kwargs)

	def patient_by(self, user):
		return run_as(user, health.save_patient, first_name=unique("ZZ Patient"), sex="Female")["name"]

	def edit(self, user, patient, first_name="Edited"):
		return run_as(user, health.save_patient, first_name=first_name, sex="Female", name=patient)

	def request_by(self, user):
		return run_as(user, api.request_stock, items=[{"medicine": self.medicine, "qty": 5}])["request"]


class TestPatientAccess(RoleCase):
	def test_stock_manager_and_clinic_admin_never_read_patients(self):
		patient = self.patient_by(self.nurse)
		for user in (self.stock, self.admin):
			with self.subTest(user=user):
				self.refused(user, health.patients)
				self.refused(user, health.patient, patient)
				self.refused(user, health.consultations)
				self.refused(user, inpatient.in_hospital)
				self.refused(user, health.save_patient, first_name="X", sex="Female")

	def test_doctors_and_nurses_read_every_patient_of_the_center(self):
		patient = self.patient_by(self.doctor)
		for user in (self.nurse, self.doctor2):
			self.assertEqual(run_as(user, health.patient, patient).name, patient)
		with self.assertRaises(frappe.DoesNotExistError):
			run_as(self.elsewhere, health.patient, patient)

	def test_a_doctor_who_registers_a_patient_is_assigned_to_them(self):
		patient = self.patient_by(self.doctor)
		self.assertEqual(frappe.db.get_value("Patient", patient, health.ASSIGNED_DOCTOR), self.doctor)
		row = run_as(self.doctor, health.patient, patient)
		self.assertTrue(row.can_edit)
		self.assertFalse(run_as(self.doctor2, health.patient, patient).can_edit)

	def test_a_nurse_registers_but_never_edits(self):
		patient = self.patient_by(self.nurse)
		self.assertIsNone(frappe.db.get_value("Patient", patient, health.ASSIGNED_DOCTOR))
		self.refused(self.nurse, self.edit, self.nurse, patient)

	def test_only_the_assigned_doctor_edits(self):
		patient = self.patient_by(self.doctor)
		self.refused(self.doctor2, self.edit, self.doctor2, patient)
		self.edit(self.doctor, patient, "Changed")
		self.assertEqual(frappe.db.get_value("Patient", patient, "first_name"), "Changed")

	def test_a_patient_without_a_doctor_is_edited_by_nobody(self):
		patient = self.patient_by(self.nurse)
		self.refused(self.doctor, self.edit, self.doctor, patient)

	def test_only_doctors_write_consultations(self):
		patient = self.patient_by(self.nurse)
		self.refused(self.nurse, health.save_consultation, patient=patient, notes="Observation")
		run_as(self.doctor, health.save_consultation, patient=patient, notes="Observation")

	def test_nurses_record_treatments(self):
		template = unique("ZZ Care")
		run_as(
			self.doctor,
			health.save_procedure_template,
			template=template,
			items=[{"medicine": self.medicine, "qty": 1}],
		)
		patient = self.patient_by(self.nurse)
		done = run_as(self.nurse, health.record_procedure, patient=patient, template=template)
		self.assertTrue(done["stock_entry"])
		self.refused(self.stock, health.record_procedure, patient=patient, template=template)


class TestPatientAssignment(RoleCase):
	def test_the_assigned_doctor_hands_over_and_then_cannot_edit(self):
		patient = self.patient_by(self.doctor)
		run_as(self.doctor, health.assign_patient, patient=patient, doctor=self.doctor2)
		self.refused(self.doctor, self.edit, self.doctor, patient)
		self.edit(self.doctor2, patient)

	def test_another_doctor_cannot_take_an_assigned_patient(self):
		patient = self.patient_by(self.doctor)
		self.refused(self.doctor2, health.assign_patient, patient=patient, doctor=self.doctor2)

	def test_a_doctor_claims_a_patient_nobody_has(self):
		patient = self.patient_by(self.nurse)
		run_as(self.doctor2, health.assign_patient, patient=patient, doctor=self.doctor2)
		self.edit(self.doctor2, patient)

	def test_the_clinic_admin_reassigns_and_clears_without_reading_files(self):
		patient = self.patient_by(self.doctor)
		listed = run_as(self.admin, health.patient_assignments)
		row = next(r for r in listed["patients"] if r.name == patient)
		self.assertEqual(
			set(row), {"name", "patient_name", "assigned_doctor", "assigned_doctor_name", "can_assign"}
		)
		self.assertEqual({d.name for d in listed["doctors"]}, {self.doctor, self.doctor2})
		run_as(self.admin, health.assign_patient, patient=patient, doctor=self.doctor2)
		run_as(self.admin, health.assign_patient, patient=patient, doctor=None)
		self.assertIsNone(frappe.db.get_value("Patient", patient, health.ASSIGNED_DOCTOR))

	def test_patients_without_a_doctor_are_listed_first(self):
		self.patient_by(self.doctor)
		waiting = self.patient_by(self.nurse)
		assigned = [
			bool(r.assigned_doctor) for r in run_as(self.admin, health.patient_assignments)["patients"]
		]
		self.assertEqual(assigned, sorted(assigned))
		found = run_as(self.doctor, health.patient_assignments, search=waiting)["patients"]
		self.assertEqual([(r.name, r.can_assign) for r in found], [(waiting, True)])

	def test_a_doctor_cannot_leave_a_patient_without_a_doctor(self):
		patient = self.patient_by(self.doctor)
		with self.assertRaises(frappe.ValidationError):
			run_as(self.doctor, health.assign_patient, patient=patient, doctor=None)

	def test_only_doctors_of_the_center_can_be_chosen(self):
		patient = self.patient_by(self.doctor)
		for other in (self.nurse, self.elsewhere):
			with self.subTest(other=other), self.assertRaises(frappe.ValidationError):
				run_as(self.admin, health.assign_patient, patient=patient, doctor=other)

	def test_nurses_and_stock_managers_cannot_assign(self):
		patient = self.patient_by(self.nurse)
		for user in (self.nurse, self.stock):
			self.refused(user, health.assign_patient, patient=patient, doctor=self.doctor)


class TestLabTestAccess(RoleCase):
	def test_only_the_center_manager_adds_edits_and_deletes_tests(self):
		for user in (self.doctor, self.nurse, self.stock):
			self.refused(user, lab.add_lab_test, name=unique("ZZ Test"))
		name = unique("ZZ Test")
		run_as(self.admin, lab.add_lab_test, name=name, price=1500)
		for user in (self.doctor, self.nurse, self.stock):
			self.refused(user, lab.update_lab_test, name=name, price=1)
			self.refused(user, lab.delete_lab_test, name=name)
		run_as(self.admin, lab.delete_lab_test, name=name)

	def test_only_the_center_manager_reads_the_prices(self):
		run_as(self.admin, lab.add_lab_test, name=unique("ZZ Priced"), price=2500)
		self.assertTrue(all("price" in r for r in run_as(self.admin, lab.lab_tests)))
		for user in (self.doctor, self.nurse, self.stock):
			with self.subTest(user=user):
				self.assertFalse(any("price" in r for r in run_as(user, lab.lab_tests)))

	def test_the_tests_of_a_patient_are_for_doctors_and_nurses(self):
		patient = self.patient_by(self.nurse)
		self.assertEqual(run_as(self.nurse, lab.requested, patient=patient), [])
		for user in (self.stock, self.admin):
			self.refused(user, lab.requested, patient=patient)


class TestStockAccess(RoleCase):
	def test_everyone_in_the_center_reads_stock(self):
		for user in (self.doctor, self.nurse, self.stock, self.admin):
			with self.subTest(user=user):
				self.assertTrue(run_as(user, api.medicine, self.medicine))

	def test_only_the_stock_manager_receives_and_gives_out(self):
		for user in (self.doctor, self.nurse, self.admin):
			with self.subTest(user=user):
				self.refused(
					user, api.add_stock, medicine=self.medicine, qty=1, expiry=add_days(nowdate(), 300)
				)
				self.refused(user, api.give_out, medicine=self.medicine, qty=1, reason="Damaged stock")
		run_as(self.stock, api.give_out, medicine=self.medicine, qty=1, reason="Damaged stock")

	def test_a_clinic_admin_adds_a_medicine_but_not_its_stock(self):
		run_as(
			self.admin,
			api.save_medicine,
			name=unique("ZZ Medicine"),
			category="Other Medicine",
			unit="Tablet",
		)
		self.refused(
			self.admin,
			api.save_medicine,
			name=unique("ZZ Medicine"),
			category="Other Medicine",
			unit="Tablet",
			qty=5,
			expiry=add_days(nowdate(), 300),
		)

	def test_only_the_clinic_admin_deletes_from_the_catalogue(self):
		code = run_as(
			self.stock,
			api.save_medicine,
			name=unique("ZZ Medicine"),
			category="Other Medicine",
			unit="Tablet",
		)["code"]
		self.refused(self.stock, api.delete_medicine, code)
		run_as(self.admin, api.delete_medicine, code)

	def test_treatment_types_are_edited_by_doctors_and_the_admin(self):
		self.refused(self.nurse, health.save_procedure_template, template=unique("ZZ Care"), items=[])
		self.refused(self.stock, health.save_procedure_template, template=unique("ZZ Care"), items=[])
		run_as(self.admin, health.save_procedure_template, template=unique("ZZ Care"), items=[])

	def test_the_dashboard_gives_the_admin_counts_only(self):
		self.patient_by(self.doctor)
		care = run_as(self.admin, api.dashboard)["care"]
		self.assertGreaterEqual(care["patients"], 1)
		self.assertEqual((care["recent"], care["consultations"]), ([], []))
		self.assertEqual((care["hospital"]["now"], care["hospital"]["left"]), ([], []))
		self.assertIsNone(run_as(self.stock, api.dashboard)["care"])


class TestRequestDecisions(RoleCase):
	def test_the_admin_decides_others_but_never_their_own(self):
		run_as(self.admin, api.decide_request, self.request_by(self.nurse), "approve")
		self.refused(self.admin, api.decide_request, self.request_by(self.admin), "approve")

	def test_a_request_of_the_admin_goes_to_a_doctor_or_a_stock_manager(self):
		for user in (self.doctor, self.stock):
			with self.subTest(user=user):
				run_as(user, api.decide_request, self.request_by(self.admin), "reject", "not now")
		self.refused(self.nurse, api.decide_request, self.request_by(self.admin), "approve")

	def test_doctors_and_stock_managers_do_not_decide_other_requests(self):
		request = self.request_by(self.nurse)
		for user in (self.doctor, self.stock):
			self.refused(user, api.decide_request, request, "approve")

	def test_nobody_decides_their_own_request(self):
		self.refused(self.stock, api.decide_request, self.request_by(self.stock), "approve")

	def test_an_automatic_request_is_for_the_admin(self):
		request = self.request_by(self.nurse)
		frappe.db.set_value(
			"Material Request", request, {"owner": "Administrator", "auto_created_via_reorder": 1}
		)
		self.refused(self.doctor, api.decide_request, request, "approve")
		run_as(self.admin, api.decide_request, request, "approve")

	def test_the_list_says_who_may_decide(self):
		mine, nurses = self.request_by(self.admin), self.request_by(self.nurse)
		rows = {r.name: r for r in run_as(self.doctor, api.requests)}
		self.assertTrue(rows[mine].can_decide)
		self.assertFalse(rows[nurses].can_decide)
		pending = {r.name for r in run_as(self.stock, api.notifications)["pending"]}
		self.assertIn(mine, pending)
		self.assertNotIn(nurses, pending)


class TestSystemManagerUsesTheDesk(IntegrationTestCase):
	def test_a_system_manager_gets_nothing_of_a_center_in_the_app(self):
		email = f"{frappe.generate_hash(length=10)}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Sys",
				"send_welcome_email": 0,
				"roles": [{"role": "System Manager"}],
			}
		).insert(ignore_permissions=True)
		centers.assign(email, make_center())
		for fn in (health.patients, api.medicines, api.dashboard):
			with self.subTest(fn=fn.__name__), self.assertRaises(frappe.PermissionError):
				run_as(email, fn)
		self.assertEqual(run_as(email, api.boot)["space"], "network")
