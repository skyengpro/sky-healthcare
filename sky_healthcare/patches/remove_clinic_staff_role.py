"""Retire the Clinic Staff role, now that its users hold Clinic Nurse and Clinic Stock Manager.

Runs after give_clinic_staff_new_roles. The app no longer checks Clinic Staff, so keeping it would only
confuse whoever reads a user's roles.
"""

import frappe

ROLE = "Clinic Staff"


def execute():
	users = frappe.get_all(
		"Has Role", filters={"role": ROLE, "parenttype": "User"}, pluck="parent", distinct=True
	)
	for name in users:
		user = frappe.get_doc("User", name)
		user.flags.ignore_permissions = True
		user.remove_roles(ROLE)  # saved through the document, so the change history keeps it
	if frappe.db.exists("Role", ROLE) and not frappe.db.exists("Has Role", {"role": ROLE}):
		frappe.delete_doc("Role", ROLE, ignore_permissions=True, force=True)
