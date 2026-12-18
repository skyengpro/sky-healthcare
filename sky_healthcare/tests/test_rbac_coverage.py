import importlib
import pkgutil

import frappe
from frappe.tests import IntegrationTestCase

import sky_healthcare
from sky_healthcare import rbac

# Callable without a capability on purpose: the login screen asks it who is signed in.
NO_CAPABILITY = {"sky_healthcare.api.boot"}


def app_endpoints():
	"""Every whitelisted function of this app, after importing all its modules."""
	for module in pkgutil.walk_packages(sky_healthcare.__path__, "sky_healthcare."):
		if ".tests" not in module.name and not module.name.endswith("_probe"):
			importlib.import_module(module.name)
	return {
		f"{fn.__module__}.{fn.__name__}": fn
		for fn in frappe.whitelisted
		if (fn.__module__ or "").startswith("sky_healthcare.")
	}


class TestEveryEndpointDeclaresACapability(IntegrationTestCase):
	def test_no_endpoint_is_left_open(self):
		endpoints = app_endpoints()
		self.assertGreater(len(endpoints), 40)
		missing = [
			path
			for path, fn in endpoints.items()
			if path not in NO_CAPABILITY and not getattr(fn, "sky_capabilities", None)
		]
		self.assertEqual(missing, [], "these endpoints check no capability")

	def test_every_declared_capability_exists(self):
		for path, fn in app_endpoints().items():
			for cap in getattr(fn, "sky_capabilities", ()):
				self.assertIn(cap, rbac.CAPABILITIES, path)
