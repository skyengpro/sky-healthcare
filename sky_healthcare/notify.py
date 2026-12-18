"""Bell notifications for one center's staff. Frappe's role-based Notification would reach every center."""

import frappe
from frappe.desk.doctype.notification_log.notification_log import make_notification_logs
from frappe.utils import add_days, escape_html, getdate, nowdate

from sky_healthcare import centers, rbac

EXPIRY_NOTICE_DAYS = 60


def center_users(center, roles):
	"""Emails of the enabled users of a center who hold one of `roles`."""
	return frappe.db.sql_list(
		"""select distinct u.email from `tabUser` u join `tabHas Role` hr on hr.parent = u.name
		where hr.parenttype = 'User' and hr.role in %(roles)s and u.enabled = 1 and u.custom_health_center = %(c)s""",
		{"roles": roles, "c": center},
	)


def _send(users, subject, message, doctype, docname):
	if users:
		make_notification_logs(
			frappe._dict(
				type="Alert",
				subject=subject,
				email_content=message,
				document_type=doctype,
				document_name=docname,
				from_user=frappe.session.user,
			),
			users,
		)


def request_created(doc, method=None):
	"""Material Request after_insert: tell the people who decide about a new purchase or issue request."""
	center = doc.get(centers.FIELD)
	if not center:
		return
	if doc.material_request_type == "Material Issue":
		return _issue_created(doc, center)
	if doc.material_request_type != "Purchase":
		return
	# the owner is still Administrator here when the app wrote the request; the flag holds the real person
	owner = frappe.flags.sky_healthcare_user or doc.owner
	if doc.get("auto_created_via_reorder"):
		subject = f"Low stock: reorder requested ({doc.name})"
		message = f"Stock fell below the minimum level. Request {doc.name} was created."
	else:
		subject = (
			f"Medical request waiting for approval: {doc.name} ({doc.get('custom_urgency') or 'Routine'})"
		)
		message = (
			f"{owner} asked for stock. Urgency: {doc.get('custom_urgency')}. {doc.get('custom_reason') or ''}"
		)
	roles = [rbac.CLINIC_ADMIN]
	if owner != "Administrator" and rbac.CLINIC_ADMIN in frappe.get_roles(owner):
		roles += sorted(rbac.CAPABILITIES["purchase.decide_admin_request"])
	users = [u for u in center_users(center, roles) if u != owner]
	_send(users, subject, message, doc.doctype, doc.name)


def _issue_created(doc, center):
	"""Only a clinic administrator who did not ask can approve, so only they are told."""
	owner = frappe.flags.sky_healthcare_user or doc.owner
	items = ", ".join(f"{frappe.format(row.qty)} x {row.item_name or row.item_code}" for row in doc.items)
	_send(
		[u for u in center_users(center, [rbac.CLINIC_ADMIN]) if u != owner],
		f"Stock out waiting for approval: {doc.get('custom_request_number') or doc.name}",
		escape_html(f"{owner} asked to give out {items}. Reason: {doc.get('custom_reason') or ''}"),
		doc.doctype,
		doc.name,
	)


def expiring_batches():
	"""Daily: each center hears about its own batches that expire in 60 days."""
	day = getdate(add_days(nowdate(), EXPIRY_NOTICE_DAYS))
	for center in frappe.get_all("Health Center", filters={"enabled": 1}, fields=["name", "warehouse"]):
		stock = centers.batch_stock(center.warehouse)
		if not stock:
			continue
		users = center_users(center.name, [rbac.CLINIC_ADMIN, rbac.STOCK_MANAGER])
		for b in frappe.get_all(
			"Batch",
			filters={"name": ["in", list(stock)], "expiry_date": day, "disabled": 0},
			fields=["name", "item", "expiry_date"],
		):
			_send(
				users,
				f"Expiring: {b.item} batch {b.name}",
				f"Batch {b.name} of {b.item} expires on {b.expiry_date}. Qty left: {stock[b.name]}.",
				"Batch",
				b.name,
			)
