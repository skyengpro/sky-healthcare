import frappe
from frappe.tests import IntegrationTestCase

from sky_healthcare import api, health, lab
from sky_healthcare.tests.utils import make_center, make_patient, make_staff, run_as, unique


class TestLabTests(IntegrationTestCase):
	"""A doctor asks for laboratory tests in a consultation, apart from treatments and prescriptions."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		lab.create_tests()
		cls.staff = make_staff(center=make_center())
		cls.outsider = make_staff(center=make_center())
		cls.manager = make_staff(role="Clinic Admin", center=make_center())

	def setUp(self):
		self.patient = run_as(self.staff, make_patient)

	def save(self, tests, user=None, **kwargs):
		return run_as(
			user or self.staff,
			health.save_consultation,
			patient=self.patient,
			lab_tests=tests,
			**kwargs,
		)["name"]

	def listed(self, used=False):
		tests = run_as(self.staff, lab.lab_tests)
		return [(t["name"], t["used"]) if used else t["name"] for t in tests]

	def read(self, name):
		return run_as(self.staff, health.consultation, name=name)

	def test_finishing_orders_each_test_once_and_no_treatment(self):
		tests = [{"test": "Urinalysis", "note": "fasting"}, {"test": "urinalysis"}, {"test": "Blood Glucose"}]
		name = self.save(tests, finish=1)
		self.assertEqual(
			[(x.test, x.note) for x in self.read(name).lab_tests],
			[("Urinalysis", "fasting"), ("Blood Glucose", "")],
		)
		file = run_as(self.staff, health.patient, name=self.patient)
		self.assertEqual(
			{(x.test, x.note) for x in file.lab_tests}, {("Urinalysis", "fasting"), ("Blood Glucose", "")}
		)
		self.assertEqual(file.consultations[0].lab_test_count, 2)
		self.assertEqual((file.treatments_requested, file.prescriptions), ([], []))

	def test_a_draft_orders_nothing_and_keeps_its_tests(self):
		name = self.save([{"test": "Urea"}], notes="x")
		self.assertEqual(run_as(self.staff, lab.requested, patient=self.patient), [])
		self.save(None, name=name, notes="saved by an older version of the app")
		self.assertEqual([x.test for x in self.read(name).lab_tests], ["Urea"])
		self.save([], name=name, notes="x")
		self.assertEqual(self.read(name).lab_tests, [])

	def test_a_name_not_in_the_list_is_refused(self):
		new = unique("ZZ Test")
		with self.assertRaisesRegex(frappe.ValidationError, "not in the list"):
			self.save([{"test": new}], finish=1)
		self.assertFalse(frappe.db.exists(lab.DOCTYPE, new))

	def test_a_listed_test_is_not_in_the_stock(self):
		new = unique("ZZ Test")
		run_as(self.manager, lab.add_lab_test, name=new)
		self.save([{"test": new}], finish=1)
		self.assertEqual(self.listed(used=True)[0], (new, 1))  # asked for in this center
		self.assertNotIn(new, [r.name for r in run_as(self.staff, api.medicines)])

	def test_a_test_named_like_a_stock_item(self):
		code = run_as(
			self.staff,
			api.save_medicine,
			name=unique("ZZ Kit"),
			category="Tests and Laboratory",
			unit="Box",
			kind="consumable",
		)["code"]
		run_as(self.manager, lab.add_lab_test, name=code)
		self.assertEqual(frappe.db.get_value(lab.DOCTYPE, code, "item"), f"{code} (lab test)")

	def test_the_note_is_stored_escaped_and_read_as_typed(self):
		note = "if Hb < 7 <img src=x onerror=alert(1)>"
		name = self.save([{"test": "Urea", "note": note}], finish=1)
		self.assertEqual(self.read(name).lab_tests[0].note, note)
		self.assertEqual(run_as(self.staff, lab.requested, patient=self.patient)[0].note, note)
		self.assertNotIn("<", frappe.db.get_value("Lab Prescription", {"parent": name}, "lab_test_comment"))

	def test_refusals(self):
		hidden = lab.create_test(unique("ZZ Hidden"))
		frappe.db.set_value(lab.DOCTYPE, hidden, "disabled", 1)
		self.assertNotIn(hidden, self.listed())
		for tests, message in (
			([{"test": hidden}], "deleted from the list"),
			([{"test": "<b>x</b>"}], "without < or >"),
			([{"test": "x" * 101}], "100 characters"),
			([{"test": "Urea"}] * 41, "40 laboratory tests"),
		):
			with self.subTest(message), self.assertRaisesRegex(frappe.ValidationError, message):
				self.save(tests)

	def test_another_center_sees_nothing(self):
		name = self.save([{"test": "Urea"}], finish=1)
		with self.assertRaises(frappe.DoesNotExistError):
			run_as(self.outsider, lab.requested, patient=self.patient)
		with self.assertRaises(frappe.DoesNotExistError):
			run_as(self.outsider, health.consultation, name=name)
		with self.assertRaises(frappe.PermissionError):
			run_as("Guest", lab.lab_tests)

	def test_adding_and_deleting(self):
		name = unique("ZZ Listed")
		self.assertTrue(run_as(self.manager, lab.add_lab_test, name=name)["created"])
		self.assertEqual(
			run_as(self.manager, lab.add_lab_test, name=f" {name.upper()} "), {"name": name, "created": False}
		)
		draft = self.save([{"test": name}], notes="x")
		done = self.save([{"test": name}], finish=1)
		with self.assertRaises(frappe.PermissionError):
			run_as(self.staff, lab.delete_lab_test, name=name)

		run_as(self.manager, lab.delete_lab_test, name=name)
		self.assertNotIn(name, self.listed())
		lab.create_tests()  # a migration
		self.assertNotIn(name, self.listed())
		self.assertEqual([x.test for x in self.read(done).lab_tests], [name])
		self.save([{"test": name}], name=draft, finish=1)  # the draft had it before
		with self.assertRaisesRegex(frappe.ValidationError, "deleted from the list"):
			self.save([{"test": name}])

		self.assertTrue(run_as(self.manager, lab.add_lab_test, name=name)["created"])
		self.assertIn(name, self.listed())

	def priced(self, name):
		return {r["name"]: r["price"] for r in run_as(self.manager, lab.lab_tests)}.get(name)

	def selling_price(self, name):
		item = frappe.db.get_value(lab.DOCTYPE, name, "item")
		return frappe.get_all(
			"Item Price",
			filters={"item_code": item, "selling": 1},
			pluck="price_list_rate",
			order_by="valid_from desc",
		)

	def test_the_price_is_frappe_healths_rate(self):
		name = unique("ZZ Priced")
		run_as(self.manager, lab.add_lab_test, name=name, price=4000)
		self.assertEqual(self.priced(name), 4000)
		self.assertEqual(frappe.db.get_value(lab.DOCTYPE, name, "is_billable"), 1)
		self.assertEqual(self.selling_price(name), [4000])
		run_as(self.manager, lab.update_lab_test, name=name, price=4500)
		self.assertEqual((self.priced(name), self.selling_price(name)), (4500, [4500]))
		run_as(self.manager, lab.update_lab_test, name=name, price="")  # no longer charged
		self.assertEqual((self.priced(name), frappe.db.get_value(lab.DOCTYPE, name, "is_billable")), (0, 0))
		self.save([{"test": name}], finish=1)  # still asked for
		for bad in (-1, "abc", 10**10):
			with self.subTest(bad), self.assertRaises(frappe.ValidationError):
				run_as(self.manager, lab.update_lab_test, name=name, price=bad)

	def test_a_doctor_never_sees_the_price(self):
		name = unique("ZZ Priced")
		run_as(self.manager, lab.add_lab_test, name=name, price=3000)
		row = next(r for r in run_as(self.staff, lab.lab_tests) if r["name"] == name)
		self.assertEqual(set(row), {"name", "used"})

	def test_renaming_keeps_what_was_asked(self):
		old, new = unique("ZZ Old"), unique("ZZ New")
		run_as(self.manager, lab.add_lab_test, name=old, price=1000)
		done = self.save([{"test": old}], finish=1)
		self.assertEqual(
			run_as(self.manager, lab.update_lab_test, name=old, new_name=f" {new} ", price=1000),
			{"name": new},
		)
		self.assertEqual([x.test for x in self.read(done).lab_tests], [new])
		self.assertEqual([x.test for x in run_as(self.staff, lab.requested, patient=self.patient)], [new])
		self.assertIn(new, self.listed())
		self.assertNotIn(old, self.listed())
		other = unique("ZZ Other")
		run_as(self.manager, lab.add_lab_test, name=other)
		with self.assertRaisesRegex(frappe.ValidationError, "already in the list"):
			run_as(self.manager, lab.update_lab_test, name=new, new_name=other, price=1000)
		with self.assertRaises(frappe.DoesNotExistError):
			run_as(self.manager, lab.update_lab_test, name=unique("ZZ Missing"), price=1)

	def test_the_list_refuses_bad_names(self):
		for name in ("  ", "<i>x</i>", "x" * 101):
			with self.subTest(name), self.assertRaises(frappe.ValidationError):
				run_as(self.manager, lab.add_lab_test, name=name)
		with self.assertRaises(frappe.DoesNotExistError):
			run_as(self.manager, lab.delete_lab_test, name=unique("ZZ Missing"))
