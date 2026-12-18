import frappe
from frappe import _
from frappe.model.document import Document

# asked when a center is created; a center made before these fields keeps them empty until someone fills them
DETAILS = {
	"region": "Please enter the region of the center",
	"town": "Please enter the town of the center",
	"responsible": "Please enter the person responsible for the center",
}


class HealthCenter(Document):
	def validate(self):
		self.center_name = " ".join((self.center_name or "").split())
		self._check_details()
		if self.warehouse:
			self._check_warehouse()

	def _check_details(self):
		"""Region, town and responsible are required on a new center and cannot be emptied later.

		The install and the setup file create centers nobody has described yet: they set `flags.details_later`.
		"""
		before = self.get_doc_before_save()
		for field, message in DETAILS.items():
			self.set(field, " ".join((self.get(field) or "").split()))
			if self.get(field) or self.flags.details_later:
				continue
			if self.is_new() or (before and before.get(field)):
				frappe.throw(_(message), frappe.MandatoryError)

	def before_insert(self):
		if not self.warehouse:
			self.warehouse = make_store(self.company, self.center_name)
			self._check_warehouse()

	def _check_warehouse(self):
		company, is_group = frappe.db.get_value("Warehouse", self.warehouse, ["company", "is_group"]) or (
			None,
			None,
		)
		if company != self.company or is_group:
			frappe.throw(_("The medical store must be a warehouse of {0}.").format(self.company))
		other = frappe.db.get_value(
			"Health Center", {"warehouse": self.warehouse, "name": ["!=", self.name or ""]}, "name"
		)
		if other:
			frappe.throw(_("The warehouse {0} already belongs to {1}.").format(self.warehouse, other))

	def on_trash(self):
		# records and stock stay tied to the center, so it can be disabled but never removed
		frappe.throw(_("A health center cannot be deleted. Disable it instead."))


def make_store(company, center_name):
	"""Create the center's medical store under the company's root warehouse and return its name."""
	abbr = frappe.db.get_value("Company", company, "abbr")
	if not abbr:
		frappe.throw(_("Company {0} not found").format(company))
	warehouse_name = f"{center_name} Medical Store"
	name = f"{warehouse_name} - {abbr}"
	if frappe.db.exists("Warehouse", name):
		return name
	parent = frappe.db.get_value(
		"Warehouse", {"company": company, "is_group": 1, "parent_warehouse": ["is", "not set"]}, "name"
	)
	doc = frappe.get_doc(
		{
			"doctype": "Warehouse",
			"warehouse_name": warehouse_name,
			"company": company,
			"parent_warehouse": parent or f"All Warehouses - {abbr}",
		}
	)
	# stock accounts are checked by configure_stock_accounts; a missing one must not block the center
	doc.flags.ignore_inventory_account_validation = True
	doc.insert(ignore_permissions=True)
	return doc.name
