app_name = "sky_healthcare"
app_title = "Sky Healthcare"
app_publisher = "SkyEngPro"
app_description = "SkyEngPro healthcare extensions"
app_email = "contact@skyengpro.com"
app_license = "mit"

# Apps
# ------------------

required_apps = ["frappe/erpnext", "frappe/healthcare"]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "sky_healthcare",
# 		"logo": "/assets/sky_healthcare/logo.png",
# 		"title": "Sky Healthcare",
# 		"route": "/sky_healthcare",
# 		"has_permission": "sky_healthcare.api.permission.has_app_permission",
# 	}
# ]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `sky_healthcare/dock/sky_healthcare/sky_healthcare.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/sky_healthcare/css/sky_healthcare.css"
# app_include_js = "/assets/sky_healthcare/js/sky_healthcare.js"

# include js, css files in header of web template
# web_include_css = "/assets/sky_healthcare/css/sky_healthcare.css"
# web_include_js = "/assets/sky_healthcare/js/sky_healthcare.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "sky_healthcare/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "sky_healthcare/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "sky_healthcare.utils.jinja_methods",
# 	"filters": "sky_healthcare.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "sky_healthcare.install.before_install"
# after_install = "sky_healthcare.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "sky_healthcare.uninstall.before_uninstall"
# after_uninstall = "sky_healthcare.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "sky_healthcare.utils.before_app_install"
# after_app_install = "sky_healthcare.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "sky_healthcare.utils.before_app_uninstall"
# after_app_uninstall = "sky_healthcare.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "sky_healthcare.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "sky_healthcare.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["sky_healthcare.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"sky_healthcare.tasks.all"
# 	],
# 	"daily": [
# 		"sky_healthcare.tasks.daily"
# 	],
# 	"hourly": [
# 		"sky_healthcare.tasks.hourly"
# 	],
# 	"weekly": [
# 		"sky_healthcare.tasks.weekly"
# 	],
# 	"monthly": [
# 		"sky_healthcare.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "sky_healthcare.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "sky_healthcare.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "sky_healthcare.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "sky_healthcare.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["sky_healthcare.utils.before_request"]
# after_request = ["sky_healthcare.utils.after_request"]

# Job Events
# ----------
# before_job = ["sky_healthcare.utils.before_job"]
# after_job = ["sky_healthcare.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"sky_healthcare.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

after_install = "sky_healthcare.setup.install.after_install"
after_migrate = "sky_healthcare.setup.install.after_migrate"
setup_wizard_complete = "sky_healthcare.setup.install.after_setup_wizard"
before_tests = "sky_healthcare.tests.utils.before_tests"

app_include_js = "/assets/sky_healthcare/js/clinical_defaults.js"

doc_events = {
	"*": {"on_change": "sky_healthcare.api.record_real_user"},
	"Healthcare Practitioner": {"on_update": "sky_healthcare.health.open_practitioner_records"},
	"Material Request": {
		"before_insert": ["sky_healthcare.centers.stamp", "sky_healthcare.api.number_request"],
		"after_insert": "sky_healthcare.notify.request_created",
	},
	"User": {"validate": "sky_healthcare.centers.guard_user_center"},
	"Stock Entry": {"before_insert": "sky_healthcare.centers.stamp"},
	"Patient Encounter": {"before_insert": "sky_healthcare.centers.stamp"},
	"Clinical Procedure": {"before_insert": "sky_healthcare.centers.stamp"},
	"Vital Signs": {"before_insert": "sky_healthcare.centers.stamp"},
	"Inpatient Record": {"before_insert": "sky_healthcare.centers.stamp"},
	"Medication Request": {"before_insert": "sky_healthcare.centers.stamp"},
	"Service Request": {"before_insert": "sky_healthcare.centers.stamp"},
}

# Healthcare Management PWA, served at /sky-healthcare
website_route_rules = [{"from_route": "/sky-healthcare/<path:app_path>", "to_route": "sky-healthcare"}]
page_renderer = ["sky_healthcare.service_worker.ServiceWorkerPage"]
# /.well-known/assetlinks.json for the Android app (APK) of the PWA, see android_links.py
before_request = ["sky_healthcare.android_links.serve_asset_links"]
role_home_page = {
	"Clinic Admin": "sky-healthcare",
	"Clinic Doctor": "sky-healthcare",
	"Clinic Nurse": "sky-healthcare",
	"Clinic Stock Manager": "sky-healthcare",
}
add_to_apps_screen = [
	{
		"name": "sky_healthcare",
		"logo": "/assets/sky_healthcare/images/logo-mark.svg",
		"title": "Healthcare Management",
		"route": "/sky-healthcare",
	}
]

# each center hears about its own expiring batches (sky_healthcare.notify)
scheduler_events = {"daily": ["sky_healthcare.notify.expiring_batches"]}
