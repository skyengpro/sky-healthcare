"""Give every Clinic Staff user the roles Clinic Nurse and Clinic Stock Manager.

Clinic Staff could do both jobs before roles were split, so nobody loses access on the day of the update.
The network administrator then reviews each person. The users changed are printed for that review.
"""

import frappe

from sky_healthcare.setup.install import create_roles

NEW_ROLES = ("Clinic Nurse", "Clinic Stock Manager")


def execute():
	create_roles()  # after_migrate creates them too, but it runs after the patches
	users = frappe.get_all(
		"Has Role",
		filters={"role": "Clinic Staff", "parenttype": "User"},
		pluck="parent",
		distinct=True,
	)
	changed = []
	for name in users:
		user = frappe.get_doc("User", name)
		missing = [r for r in NEW_ROLES if r not in {row.role for row in user.roles}]
		if not missing:
			continue
		for role in missing:
			user.append("roles", {"role": role})
		user.flags.ignore_permissions = True
		user.save()
		changed.append(name)
	if changed:
		print(
			f"Clinic Staff users given {', '.join(NEW_ROLES)}. Please review their roles: {', '.join(changed)}"
		)
