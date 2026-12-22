"""Who may do what in the app, written once as a table of capabilities.

A capability is one thing a person may do. Roles add up: a nurse who is also a stock manager has both.
App calls run as Administrator after the check, so this table is what protects the data, not Frappe's
document permissions. See docs/rbac-and-stock-issue-approval-design.md.
"""

import frappe
from frappe import _

DOCTOR = "Clinic Doctor"
NURSE = "Clinic Nurse"
STOCK_MANAGER = "Clinic Stock Manager"
CLINIC_ADMIN = "Clinic Admin"
NETWORK_ADMIN = "Health Network Admin"
SYSTEM_MANAGER = "System Manager"

# The roles of a person working in a center. A network administrator never holds one of them.
CENTER_ROLES = (DOCTOR, NURSE, STOCK_MANAGER, CLINIC_ADMIN)
CLINICAL_ROLES = frozenset({DOCTOR, NURSE})

# System Manager reads patient files in the Desk only, so it appears in no center capability here.
CAPABILITIES = {
	# anyone who works in a center: the app itself, the dashboard, their notifications
	"center.use": frozenset(CENTER_ROLES),
	# patients and their care
	"patient.read": frozenset({DOCTOR, NURSE}),
	"patient.create": frozenset({DOCTOR, NURSE}),
	"patient.edit": frozenset({DOCTOR}),  # and only the doctor the patient is assigned to
	"patient.assign": frozenset({DOCTOR, CLINIC_ADMIN}),  # a doctor hands over only their own patients
	"consultation.write": frozenset({DOCTOR}),
	"vitals.write": frozenset({DOCTOR, NURSE}),
	"treatment.record": frozenset({DOCTOR, NURSE}),
	"stay.manage": frozenset({DOCTOR, NURSE}),
	"care.counts": frozenset({DOCTOR, NURSE, CLINIC_ADMIN}),
	# medicines and stock
	"stock.read": frozenset({DOCTOR, NURSE, STOCK_MANAGER, CLINIC_ADMIN}),
	"stock.receive": frozenset({STOCK_MANAGER}),
	"catalogue.edit": frozenset({STOCK_MANAGER, CLINIC_ADMIN}),
	"catalogue.delete": frozenset({CLINIC_ADMIN}),
	"treatment_type.edit": frozenset({DOCTOR, CLINIC_ADMIN}),
	"lab_test.edit": frozenset({CLINIC_ADMIN}),  # add, rename, price and delete laboratory tests
	"issue.request": frozenset({STOCK_MANAGER}),
	"issue.approve": frozenset({CLINIC_ADMIN}),  # never one's own request
	# medical (purchase) requests
	"purchase.request": frozenset({DOCTOR, NURSE, STOCK_MANAGER, CLINIC_ADMIN}),
	"purchase.decide": frozenset({CLINIC_ADMIN}),  # never one's own request
	# a request made by a clinic administrator is decided by a doctor or a stock manager instead
	"purchase.decide_admin_request": frozenset({DOCTOR, STOCK_MANAGER}),
	# the admin space
	"network.manage": frozenset({NETWORK_ADMIN, SYSTEM_MANAGER}),
}


def _caller_roles():
	from sky_healthcare.api import _roles  # the real user's roles, also inside an elevated call

	return _roles()


def capabilities(roles=None):
	"""The capabilities the given roles (the caller's by default) hold, sorted."""
	roles = set(_caller_roles() if roles is None else roles)
	return sorted(cap for cap, allowed in CAPABILITIES.items() if roles & allowed)


def can(cap, roles=None):
	"""Whether the roles (the caller's by default) hold `cap`. An unknown capability is a bug and raises."""
	allowed = CAPABILITIES[cap]
	return bool(set(_caller_roles() if roles is None else roles) & allowed)


def require(cap):
	if frappe.session.user == "Guest" or not can(cap):
		frappe.throw(_("You do not have permission to do this."), frappe.PermissionError)
