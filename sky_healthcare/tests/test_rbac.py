import frappe
from frappe.tests import IntegrationTestCase

from sky_healthcare import network, rbac
from sky_healthcare.patches import give_clinic_staff_new_roles
from sky_healthcare.setup import install
from sky_healthcare.tests.test_centers import make_network_admin
from sky_healthcare.tests.utils import default_center, make_staff, run_as


def staff_with(role):
	# the admin space gives the new roles from phase 4; until then they are added here
	user = make_staff("Clinic Staff")
	frappe.get_doc("User", user).add_roles(role)
	return user


def roles_of(user):
	return {r.role for r in frappe.get_doc("User", user).roles}


class TestCapabilityTable(IntegrationTestCase):
	"""The table matches the decisions in docs/rbac-and-stock-issue-approval-design.md."""

	def holders(self, cap):
		return rbac.CAPABILITIES[cap]

	def test_every_role_in_the_table_is_created_by_the_install(self):
		used = set().union(*rbac.CAPABILITIES.values())
		self.assertLessEqual(used - {rbac.SYSTEM_MANAGER}, set(install.ROLES))

	def test_only_doctors_and_nurses_see_patients(self):
		for cap in ("patient.read", "patient.create", "vitals.write", "treatment.record", "stay.manage"):
			self.assertEqual(self.holders(cap), rbac.CLINICAL_ROLES, cap)

	def test_only_doctors_edit_patients_and_write_consultations(self):
		self.assertEqual(self.holders("patient.edit"), {rbac.DOCTOR})
		self.assertEqual(self.holders("consultation.write"), {rbac.DOCTOR})

	def test_a_clinic_admin_sees_counts_and_never_moves_stock(self):
		admin = set(rbac.capabilities([rbac.CLINIC_ADMIN]))
		self.assertIn("care.counts", admin)
		self.assertTrue(admin.isdisjoint({"patient.read", "stock.receive", "issue.request"}))
		self.assertLessEqual({"issue.approve", "purchase.decide"}, admin)

	def test_a_stock_manager_has_no_patient_capability(self):
		caps = rbac.capabilities([rbac.STOCK_MANAGER])
		self.assertFalse([c for c in caps if c.startswith(("patient.", "consultation.", "care."))])

	def test_admin_requests_are_decided_by_a_doctor_or_a_stock_manager(self):
		self.assertEqual(self.holders("purchase.decide_admin_request"), {rbac.DOCTOR, rbac.STOCK_MANAGER})

	def test_network_and_system_managers_have_no_center_capability(self):
		for role in (rbac.NETWORK_ADMIN, rbac.SYSTEM_MANAGER):
			self.assertEqual(rbac.capabilities([role]), ["network.manage"])

	def test_roles_add_up(self):
		both = set(rbac.capabilities([rbac.NURSE, rbac.STOCK_MANAGER]))
		self.assertEqual(
			both, set(rbac.capabilities([rbac.NURSE])) | set(rbac.capabilities([rbac.STOCK_MANAGER]))
		)

	def test_an_unknown_capability_is_refused_loudly(self):
		with self.assertRaises(KeyError):
			rbac.can("patient.reed", roles=[rbac.DOCTOR])


class TestChecks(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		install.create_roles()
		cls.stock = staff_with(rbac.STOCK_MANAGER)

	def test_require_refuses_a_missing_capability(self):
		run_as(self.stock, rbac.require, "stock.receive")
		with self.assertRaises(frappe.PermissionError):
			run_as(self.stock, rbac.require, "patient.read")

	def test_guest_is_refused(self):
		with self.assertRaises(frappe.PermissionError):
			run_as("Guest", rbac.require, "stock.read")

	def test_an_elevated_call_checks_the_real_user(self):
		# inside api._writes the session is Administrator; the saved roles are the real user's
		frappe.flags.update(sky_healthcare_elevated=True, sky_healthcare_roles={rbac.STOCK_MANAGER})
		try:
			self.assertFalse(rbac.can("patient.read"))
			self.assertTrue(rbac.can("stock.receive"))
		finally:
			frappe.flags.update(sky_healthcare_elevated=False, sky_healthcare_roles=None)


class TestClinicStaffMigration(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		install.create_roles()

	def test_clinic_staff_gets_nurse_and_stock_manager_and_keeps_its_role(self):
		staff = make_staff("Clinic Staff")
		give_clinic_staff_new_roles.execute()
		self.assertLessEqual({"Clinic Staff", rbac.NURSE, rbac.STOCK_MANAGER}, roles_of(staff))

	def test_running_it_again_changes_nothing(self):
		staff = make_staff("Clinic Staff")
		give_clinic_staff_new_roles.execute()
		before = frappe.db.get_value("User", staff, "modified")
		give_clinic_staff_new_roles.execute()
		self.assertEqual(frappe.db.get_value("User", staff, "modified"), before)

	def test_other_users_are_left_alone(self):
		admin = make_staff(rbac.CLINIC_ADMIN)
		give_clinic_staff_new_roles.execute()
		self.assertTrue(roles_of(admin).isdisjoint({rbac.NURSE, rbac.STOCK_MANAGER}))

	def test_the_network_admin_can_still_edit_a_migrated_person(self):
		staff = make_staff("Clinic Staff")
		give_clinic_staff_new_roles.execute()
		run_as(
			make_network_admin(),
			network.save_staff,
			email=staff,
			full_name="Renamed Staff",
			center=default_center(),
			roles=["Clinic Staff"],
		)
		self.assertEqual(frappe.db.get_value("User", staff, "first_name"), "Renamed")
		self.assertLessEqual({rbac.NURSE, rbac.STOCK_MANAGER}, roles_of(staff))
