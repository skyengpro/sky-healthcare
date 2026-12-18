"""Phase 4: roles given in the admin space, what happens to them on a transfer, and their history."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from sky_healthcare import centers, network, rbac
from sky_healthcare.tests.test_centers import make_network_admin
from sky_healthcare.tests.utils import make_center, make_staff, run_as


class TestTransferRoles(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.network_admin = make_network_admin()
		cls.first, cls.second = make_center(), make_center()

	def save(self, email, center, **kwargs):
		with patch("frappe.in_test", False):  # Frappe keeps no change history during tests
			return run_as(
				self.network_admin,
				network.save_staff,
				email=email,
				full_name="Test Staff",
				center=center,
				**kwargs,
			)

	def history(self, email, kind):
		rows = run_as(self.network_admin, network.staff_history, email)
		self.assertEqual(rows, sorted(rows, key=lambda r: r["at"], reverse=True))
		return [r for r in rows if r.kind == kind]

	def test_each_role_can_be_given(self):
		for role in rbac.CENTER_ROLES:
			with self.subTest(role=role):
				self.assertEqual(centers.roles_of(make_staff(role, center=self.first)), [role])

	def test_a_clinic_admin_is_not_moved_without_confirming_the_role(self):
		both = [rbac.NURSE, rbac.CLINIC_ADMIN]
		email = make_staff(both, center=self.first)
		for roles in (both, None):  # ticked in the form, or left out and therefore kept
			with self.subTest(roles=roles), self.assertRaisesRegex(frappe.ValidationError, "confirm"):
				self.save(email, self.second, roles=roles)
		self.assertEqual(centers.user_center(email), self.first)

		self.save(email, self.second, roles=both, confirm_admin=1)
		self.assertEqual(centers.user_center(email), self.second)
		self.assertEqual(centers.roles_of(email), both)

	def test_no_confirmation_when_the_role_is_dropped_or_the_person_stays(self):
		email = make_staff([rbac.DOCTOR, rbac.CLINIC_ADMIN], center=self.first)
		self.save(email, self.first)
		self.save(email, self.second, roles=[rbac.DOCTOR])
		self.assertEqual(centers.roles_of(email), [rbac.DOCTOR])

	def test_clinical_and_stock_roles_follow_the_person(self):
		email = make_staff([rbac.NURSE, rbac.STOCK_MANAGER], center=self.first)
		self.save(email, self.second)
		self.assertEqual(centers.roles_of(email), [rbac.NURSE, rbac.STOCK_MANAGER])

	def test_the_history_keeps_the_roles_held_on_arrival(self):
		email = make_staff(rbac.DOCTOR, center=self.first)
		self.save(email, self.second, roles=[rbac.NURSE, rbac.STOCK_MANAGER])
		self.assertEqual(
			[(r.health_center, r.roles) for r in self.history(email, "center")],
			[(self.second, [rbac.NURSE, rbac.STOCK_MANAGER]), (self.first, [rbac.DOCTOR])],
		)

	def test_the_history_lists_only_the_roles_that_changed_and_who_did_it(self):
		email = make_staff([rbac.DOCTOR, rbac.NURSE], center=self.first)
		self.save(email, self.first, roles=[rbac.NURSE, rbac.STOCK_MANAGER])
		(change,) = self.history(email, "roles")
		self.assertEqual((change.added, change.removed), ([rbac.STOCK_MANAGER], [rbac.DOCTOR]))
		self.assertEqual(change.assigned_by, self.network_admin)
		self.assertTrue(change.by)

	def test_saving_the_same_roles_adds_no_history(self):
		email = make_staff([rbac.DOCTOR, rbac.NURSE], center=self.first)
		self.save(email, self.first, roles=[rbac.NURSE, rbac.DOCTOR])
		self.assertEqual(self.history(email, "roles"), [])

	def test_roles_outside_the_app_are_kept_and_never_listed(self):
		email = make_staff(rbac.NURSE, center=self.first)
		with patch("frappe.in_test", False):
			frappe.get_doc("User", email).add_roles("Accounts User")
			# only a system manager may change a person who has other access
			network.save_staff(email=email, full_name="Test Staff", center=self.first, roles=[rbac.DOCTOR])
		self.assertIn("Accounts User", frappe.get_roles(email))
		self.assertNotIn(
			"Accounts User", frappe.as_json(run_as(self.network_admin, network.staff_history, email))
		)

	def test_only_the_network_admin_reads_the_history(self):
		email = make_staff(rbac.CLINIC_ADMIN, center=self.first)
		with self.assertRaises(frappe.PermissionError):
			run_as(email, network.staff_history, email)
