import json

import frappe
from werkzeug.exceptions import HTTPException
from werkzeug.wrappers import Response

ASSET_LINKS_PATH = "/.well-known/assetlinks.json"


def serve_asset_links():
	"""Serve /.well-known/assetlinks.json, which ties this site to its Android apps.

	Frappe answers 404 to unknown /.well-known/ paths before any page renderer runs, so the file is
	answered from before_request. The apps come from `android_apps` in the site config.
	"""
	request = frappe.local.request
	if request.path != ASSET_LINKS_PATH or request.method not in ("GET", "HEAD"):
		return
	apps = frappe.parse_json(frappe.conf.get("android_apps") or [])
	if not apps:
		return
	statements = [
		{
			"relation": ["delegate_permission/common.handle_all_urls"],
			"target": {
				"namespace": "android_app",
				"package_name": app["package_name"],
				"sha256_cert_fingerprints": app["sha256_cert_fingerprints"],
			},
		}
		for app in apps
	]
	raise HTTPException(response=Response(json.dumps(statements), content_type="application/json"))
