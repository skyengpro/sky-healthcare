from contextlib import ExitStack

import frappe
from frappe.utils import add_days, nowdate

from sky_healthcare import api, centers, health, network
from sky_healthcare.setup import install, site


def before_tests():
	"""A new CI site has no company yet, and the stock flows need one."""
	frappe.clear_cache()
	if not frappe.is_setup_complete():
		site._setup_wizard(
			{"name": "Sky Test Clinic", "abbr": "STC", "country": "Cameroon", "currency": "XAF"},
			None,
			{"steps": []},
		)
	install.after_install()
	frappe.db.commit()  # nosemgrep


def unique(prefix):
	return f"{prefix} {frappe.generate_hash(length=8)}"


def default_center():
	return frappe.db.get_value("Health Center", {}, "name", order_by="creation asc")


CENTER_DETAILS = {"region": "Littoral", "town": "Douala", "responsible": "Test Manager"}


def make_center():
	return network.save_health_center(center_name=unique("ZZ Center"), **CENTER_DETAILS)["name"]


def admin_in_center(test_class, center=None):
	"""Let Administrator call the app API in `center` (the first one by default) for a whole test class."""
	stack = ExitStack()
	stack.enter_context(centers.acting_in(center or default_center()))
	test_class.addClassCleanup(stack.close)


# a person who does every job of a center except administration, as Clinic Staff did before the roles split
ALL_ROUND = ["Clinic Doctor", "Clinic Nurse", "Clinic Stock Manager"]


def make_staff(role=None, center=None):
	"""A center user with `role` (a role or a list), all-round staff by default."""
	roles = ALL_ROUND if role is None else role if isinstance(role, list) else [role]
	email = f"{frappe.generate_hash(length=10)}@example.com"
	network.save_staff(email=email, full_name="Test Staff", roles=roles, center=center or default_center())
	return email


def practitioner_of(user):
	return frappe.db.get_value("Healthcare Practitioner", {"user_id": user}, "name")


def make_medicine():
	return api.save_medicine(name=unique("ZZ Medicine"), category="Other Medicine", unit="Tablet")["code"]


def make_patient():
	return health.save_patient(first_name=unique("ZZ Patient"), sex="Female")["name"]


def ensure_stock_adjustment_account():
	"""Stock entries need one, and a company from the setup wizard may not have it."""
	company = install.default_company()
	if frappe.db.get_value("Company", company, "stock_adjustment_account"):
		return
	base = {"company": company, "is_group": 0}
	account = frappe.db.get_value(
		"Account", {**base, "account_type": "Stock Adjustment"}, "name"
	) or frappe.db.get_value("Account", {**base, "root_type": "Expense"}, "name")
	frappe.db.set_value("Company", company, "stock_adjustment_account", account)


def receive(medicine, days_to_expiry=300, qty=10):
	ensure_stock_adjustment_account()
	return api.add_stock(
		medicine=medicine,
		qty=qty,
		price=100,
		expiry=add_days(nowdate(), days_to_expiry),
		lot=frappe.generate_hash(length=10),
	)


def issue(medicine, qty, reason="Damaged stock", user=None, center=None):
	"""Take stock out the way the app does: `user` asks, another person approves. Returns the approval."""
	request = run_as(user or "Administrator", api.give_out, medicine=medicine, qty=qty, reason=reason)
	return run_as(make_staff("Clinic Admin", center), api.decide_issue, request["request"], "approve")


def run_as(user, function, *args, **kwargs):
	frappe.set_user(user)
	try:
		return function(*args, **kwargs)
	finally:
		frappe.set_user("Administrator")
