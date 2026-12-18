import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, nowdate

from sky_healthcare import api, health
from sky_healthcare.setup import install
from sky_healthcare.tests.utils import (
	admin_in_center,
	ensure_stock_adjustment_account,
	make_medicine,
	make_patient,
	receive,
	unique,
)


class TestConsumables(IntegrationTestCase):
	"""Gloves and syringes are stocked like medicines, but may have no expiry date and are never prescribed."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		install.create_catalogue()
		ensure_stock_adjustment_account()
		admin_in_center(cls)

	def consumable(self, **kwargs):
		values = {"name": unique("ZZ Gloves"), "category": "Gloves and Protection", "unit": "Box", **kwargs}
		return api.save_medicine(kind="consumable", **values)["code"]

	def test_both_kinds_are_listed_and_marked(self):
		gloves, medicine = self.consumable(), make_medicine()
		kinds = {r.code: (r.kind, r.needs_expiry) for r in api.medicines()}
		self.assertEqual(kinds[gloves], ("consumable", False))
		self.assertEqual(kinds[medicine], ("medicine", True))

	def test_boot_gives_the_categories_of_each_kind(self):
		self.assertNotIn("Gloves and Protection", api._categories("medicine"))
		self.assertIn("Gloves and Protection", api._categories("consumable"))
		self.assertNotIn("Medical Consumable", api._categories("consumable"))

	def test_stock_without_an_expiry_date(self):
		gloves = self.consumable(qty=5)
		api.add_stock(medicine=gloves, qty=3)
		item = api.medicine(gloves)
		self.assertEqual(item.stock, 8)
		self.assertIsNone(item.nearest_expiry)
		self.assertEqual([b.expiry_date for b in item.batches], [None, None])
		self.assertFalse(item.has_expired or item.is_expiring)
		api.give_out(medicine=gloves, qty=6, reason="Damaged stock")
		self.assertEqual(api.medicine(gloves).stock, 2)

	def test_a_dated_batch_goes_out_before_one_without_a_date(self):
		gloves = self.consumable()
		undated = api.add_stock(medicine=gloves, qty=5)["batch"]
		dated = api.add_stock(medicine=gloves, qty=5, expiry=add_days(nowdate(), 200))["batch"]
		self.assertEqual(
			api.give_out(medicine=gloves, qty=7, reason="Damaged stock")["batches"], [dated, undated]
		)

	def test_a_medicine_still_needs_an_expiry_date(self):
		with self.assertRaisesRegex(frappe.ValidationError, "expiry date"):
			api.add_stock(medicine=make_medicine(), qty=1)

	def test_a_lot_without_a_date_does_not_lose_the_date_typed_later(self):
		gloves, lot = self.consumable(), unique("LOT")
		api.add_stock(medicine=gloves, qty=1, lot=lot)
		api.add_stock(medicine=gloves, qty=1, lot=lot)
		with self.assertRaisesRegex(frappe.ValidationError, "without an expiry date"):
			api.add_stock(medicine=gloves, qty=1, lot=lot, expiry=add_days(nowdate(), 200))

	def test_stock_is_refused_for_items_outside_the_medical_store(self):
		item = frappe.get_doc(
			{"doctype": "Item", "item_code": unique("ZZ Desk"), "item_group": "Products", "stock_uom": "Nos"}
		).insert()
		with self.assertRaisesRegex(frappe.ValidationError, "not found"):
			api.add_stock(medicine=item.name, qty=1)

	def test_kinds_and_categories_do_not_mix(self):
		with self.assertRaisesRegex(frappe.ValidationError, "medicine category"):
			api.save_medicine(name=unique("ZZ"), category="Other Consumable", unit="Box")
		with self.assertRaisesRegex(frappe.ValidationError, "consumable category"):
			self.consumable(category="Antibiotic")
		with self.assertRaisesRegex(frappe.ValidationError, "medicine or consumable"):
			api.save_medicine(name=unique("ZZ"), category="Antibiotic", unit="Box", kind="Products")
		gloves = self.consumable()
		with self.assertRaisesRegex(frappe.ValidationError, "another kind"):
			api.save_medicine(name=gloves, code=gloves, category="Antibiotic", unit="Box")

	def test_an_archived_name_comes_back_only_as_its_own_kind(self):
		gloves = self.consumable(qty=1)
		api.give_out(medicine=gloves, qty=1, reason="Damaged stock")
		self.assertTrue(api.delete_medicine(gloves)["archived"])
		with self.assertRaisesRegex(frappe.ValidationError, "another kind"):
			api.save_medicine(name=gloves, category="Antibiotic", unit="Box")
		self.assertTrue(frappe.db.get_value("Item", gloves, "disabled"))
		self.assertEqual(self.consumable(name=gloves), gloves)
		self.assertFalse(frappe.db.get_value("Item", gloves, "disabled"))

	def test_a_new_category_goes_under_its_kind(self):
		name = unique("ZZ Category")
		self.assertTrue(api.add_category(name, kind="consumable")["created"])
		self.assertIn(name, api._categories("consumable"))
		self.assertNotIn(name, api._categories("medicine"))
		api.delete_category(name)
		with self.assertRaises(frappe.DoesNotExistError):
			api.delete_category("Medical Consumable")

	def test_a_request_can_ask_for_both(self):
		gloves, medicine = self.consumable(), make_medicine()
		name = api.request_stock(
			items=[{"medicine": medicine, "qty": 10}, {"medicine": gloves, "qty": 2}], reason="Ward"
		)["request"]
		lines = next(r for r in api.requests() if r.name == name)["items"]
		self.assertEqual([(r["medicine"], flt(r["qty"])) for r in lines], [(medicine, 10), (gloves, 2)])

	def test_a_treatment_uses_both(self):
		gloves, medicine = self.consumable(qty=10), make_medicine()
		receive(medicine, qty=10)
		template = health.save_procedure_template(
			template=unique("ZZ Dressing"),
			items=[{"medicine": medicine, "qty": 2}, {"medicine": gloves, "qty": 1}],
		)["name"]
		health.record_procedure(patient=make_patient(), template=template)
		self.assertEqual((api.medicine(medicine).stock, api.medicine(gloves).stock), (8, 9))

	def test_a_consumable_is_never_prescribed(self):
		gloves = self.consumable()
		self.assertIsNone(health._medication_of(gloves))
		with self.assertRaisesRegex(frappe.ValidationError, "Medicine not found"):
			health._prescription_rows([{"medicine": gloves}])
