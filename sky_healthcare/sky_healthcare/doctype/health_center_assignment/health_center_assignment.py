import frappe
from frappe.model.document import Document


class HealthCenterAssignment(Document):
	def on_trash(self):
		# the log is the audit trail of where each person worked
		frappe.throw(frappe._("A center assignment cannot be deleted."))
