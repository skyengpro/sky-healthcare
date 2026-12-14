import json
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase
from frappe.utils import set_request
from werkzeug.exceptions import HTTPException

from sky_healthcare.android_links import ASSET_LINKS_PATH, serve_asset_links

APPS = [{"package_name": "com.example.app", "sha256_cert_fingerprints": ["AA:BB:CC"]}]


class TestAndroidLinks(UnitTestCase):
	def serve(self, apps, path=ASSET_LINKS_PATH, method="GET"):
		"""The response that replaces Frappe's own, or None when the request goes on as usual."""
		set_request(method=method, path=path)
		with patch.dict(frappe.local.conf, {"android_apps": apps}):
			try:
				serve_asset_links()
			except HTTPException as e:
				return e.get_response()

	def test_hook_is_registered(self):
		self.assertIn("sky_healthcare.android_links.serve_asset_links", frappe.get_hooks("before_request"))

	def test_configured_app_is_served_as_json(self):
		# The site config can hold the list itself or, typed as text in a dashboard, its JSON.
		for apps in (APPS, json.dumps(APPS)):
			with self.subTest(type=type(apps).__name__):
				response = self.serve(apps)
				self.assertEqual(response.status_code, 200)
				self.assertEqual(response.content_type, "application/json")
				self.assertEqual(
					json.loads(response.get_data(as_text=True)),
					[
						{
							"relation": ["delegate_permission/common.handle_all_urls"],
							"target": {"namespace": "android_app", **APPS[0]},
						}
					],
				)

	def test_nothing_is_served_without_configured_apps(self):
		for apps in (None, [], ""):
			with self.subTest(apps=apps):
				self.assertIsNone(self.serve(apps))

	def test_other_requests_are_left_alone(self):
		self.assertIsNone(self.serve(APPS, path="/.well-known/openid-configuration"))
		self.assertIsNone(self.serve(APPS, path="/"))
		self.assertIsNone(self.serve(APPS, method="POST"))
