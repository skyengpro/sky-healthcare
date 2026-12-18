"""Phase 5: a change made in one center is refused once the person works in another."""

from unittest.mock import patch
from urllib.parse import quote

import frappe
from frappe.tests import IntegrationTestCase

from sky_healthcare import api, network, rbac
from sky_healthcare.tests.test_centers import make_network_admin
from sky_healthcare.tests.utils import CENTER_DETAILS, make_center, make_staff, run_as, unique


class TestChangeFromAnotherCenter(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.network_admin = make_network_admin()
		# letters that cannot travel in a header as they are
		cls.first = network.save_health_center(center_name=unique("ZZ Cœur Édéa"), **CENTER_DETAILS)["name"]
		cls.second = make_center()

	def add_category(self, user, center):
		"""Send a change the way the app does, saying it was made in `center`."""
		name = unique("ZZ Category")
		headers = {"X-Sky-Healthcare-Center": quote(center, safe="")} if center else {}
		with (
			patch.object(frappe.local, "request", frappe._dict(headers=headers), create=True),
			patch("frappe.get_request_header", lambda key, default=None: headers.get(key, default)),
		):
			run_as(user, api.add_category, name=name)
		return name

	def test_a_change_of_the_current_center_is_recorded(self):
		staff = make_staff(rbac.STOCK_MANAGER, center=self.first)
		self.assertTrue(frappe.db.exists("Item Group", self.add_category(staff, self.first)))

	def test_a_change_made_before_a_transfer_is_refused(self):
		staff = make_staff(rbac.STOCK_MANAGER, center=self.first)
		run_as(
			self.network_admin, network.save_staff, email=staff, full_name="Test Staff", center=self.second
		)
		before = frappe.db.count("Item Group")
		with self.assertRaises(api.CenterChanged):
			self.add_category(staff, self.first)
		self.assertEqual(frappe.db.count("Item Group"), before)
		self.assertTrue(self.add_category(staff, self.second))

	def test_an_older_app_that_names_no_center_still_works(self):
		staff = make_staff(rbac.STOCK_MANAGER, center=self.first)
		self.assertTrue(self.add_category(staff, None))

	def test_the_admin_space_is_not_concerned(self):
		with (
			patch.object(frappe.local, "request", frappe._dict(), create=True),
			patch(
				"frappe.get_request_header",
				lambda key, default=None: self.first if key == "X-Sky-Healthcare-Center" else default,
			),
		):
			saved = run_as(
				self.network_admin,
				network.save_health_center,
				center_name=unique("ZZ Center"),
				**CENTER_DETAILS,
			)
		self.assertTrue(saved["name"])
