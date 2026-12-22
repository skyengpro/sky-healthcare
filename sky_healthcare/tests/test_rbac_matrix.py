"""Who may call what: every endpoint, tried by a person who holds one role only.

The table repeats section 3 of docs/rbac-and-stock-issue-approval-design.md on purpose and is not read
from rbac.CAPABILITIES: a change of the capabilities that is not wanted must fail here.
"""

import frappe
from frappe.tests import IntegrationTestCase

from sky_healthcare import rbac
from sky_healthcare.tests.test_centers import make_network_admin
from sky_healthcare.tests.test_rbac_coverage import NO_CAPABILITY, app_endpoints
from sky_healthcare.tests.utils import make_center, make_staff, run_as

D, N, S, A = rbac.DOCTOR, rbac.NURSE, rbac.STOCK_MANAGER, rbac.CLINIC_ADMIN
EVERYONE = {D, N, S, A}
CARE = {D, N}
NETWORK_ONLY = set()  # no role of a center

ALLOWED = {
	"api.add_category": {S, A},
	"api.add_stock": {S},
	"api.cancel_issue": {A},
	"api.change_issue": {S, A},
	"api.dashboard": EVERYONE,
	"api.decide_issue": {A},
	"api.decide_request": {D, S, A},
	"api.delete_category": {A},
	"api.delete_medicine": {A},
	"api.expiring": EVERYONE,
	"api.give_out": {S},
	"api.issues": {S, A},
	"api.mark_notifications_read": EVERYONE,
	"api.medicine": EVERYONE,
	"api.medicines": EVERYONE,
	"api.movements": EVERYONE,
	"api.notifications": EVERYONE,
	"api.request_stock": EVERYONE,
	"api.requests": EVERYONE,
	"api.save_medicine": {S, A},
	"api.withdraw_issue": {S, A},
	"health.assign_patient": {D, A},
	"health.cancel_procedure": CARE,
	"health.cancel_vitals": CARE,
	"health.complete_procedure": CARE,
	"health.consultation": CARE,
	"health.consultations": CARE,
	"health.discard_consultation": {D},
	"health.patient": CARE,
	"health.patient_assignments": {D, A},
	"health.patients": CARE,
	"health.practitioners": CARE,
	"health.prescriptions": CARE,
	"health.procedure_templates": EVERYONE,
	"health.procedures": CARE,
	"health.record_procedure": CARE,
	"health.save_consultation": {D},
	"health.save_patient": CARE,
	"health.save_procedure_template": {D, A},
	"health.save_vitals": CARE,
	"health.suggestions": CARE,
	"health.treatments_requested": CARE,
	"health.update_consultation": {D},
	"inpatient.admit": CARE,
	"inpatient.discharge": CARE,
	"inpatient.free_beds": CARE,
	"inpatient.in_hospital": CARE,
	"lab.add_lab_test": {A},
	"lab.delete_lab_test": {A},
	"lab.lab_tests": EVERYONE,
	"lab.requested": CARE,
	"lab.update_lab_test": {A},
	"network.center_wards": NETWORK_ONLY,
	"network.companies": NETWORK_ONLY,
	"network.health_centers": NETWORK_ONLY,
	"network.patients": NETWORK_ONLY,
	"network.remove_unit": NETWORK_ONLY,
	"network.save_bed": NETWORK_ONLY,
	"network.save_health_center": NETWORK_ONLY,
	"network.save_staff": NETWORK_ONLY,
	"network.save_ward": NETWORK_ONLY,
	"network.staff": NETWORK_ONLY,
	"network.staff_history": NETWORK_ONLY,
}


class TestRoleMatrix(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.endpoints = {
			path.removeprefix("sky_healthcare."): fn
			for path, fn in app_endpoints().items()
			if path not in NO_CAPABILITY
		}
		center = make_center()
		cls.users = {role: make_staff(role, center=center) for role in (D, N, S, A)}
		cls.network_admin = make_network_admin()

	def refused(self, user, fn):
		"""Whether the role check stops `user`. It runs before the function, so no arguments are needed."""
		frappe.db.savepoint("matrix")
		try:
			run_as(user, fn)
		except frappe.PermissionError:
			return True
		except Exception:  # a missing argument: the person got past the check
			return False
		finally:
			frappe.db.rollback(save_point="matrix")
		return False

	def test_the_table_names_every_endpoint(self):
		self.assertEqual(set(self.endpoints), set(ALLOWED))

	def test_each_role_alone(self):
		for path, fn in self.endpoints.items():
			for role, user in self.users.items():
				with self.subTest(endpoint=path, role=role):
					self.assertEqual(self.refused(user, fn), role not in ALLOWED.get(path, set()))

	def test_the_network_admin_only_has_the_admin_space(self):
		for path, fn in self.endpoints.items():
			with self.subTest(endpoint=path):
				self.assertEqual(self.refused(self.network_admin, fn), not path.startswith("network."))

	def test_guests_are_refused_everywhere(self):
		for path, fn in self.endpoints.items():
			with self.subTest(endpoint=path):
				self.assertTrue(self.refused("Guest", fn))
