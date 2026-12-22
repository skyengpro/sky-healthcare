import frappe
from frappe.tests import IntegrationTestCase

from sky_healthcare import api, health, lab
from sky_healthcare.tests.utils import (
	admin_in_center,
	ensure_stock_adjustment_account,
	make_medicine,
	make_patient,
	make_staff,
	practitioner_of,
	receive,
	unique,
)

TAG = "temp < 38 & stable <img src=x onerror=alert(1)>"


class TestRecordSafety(IntegrationTestCase):
	"""What staff type cannot harm the Desk, spoil a patient file, or move stock twice."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_stock_adjustment_account()
		admin_in_center(cls)
		cls.practitioner = practitioner_of(make_staff("Clinic Doctor"))

	def setUp(self):
		self.patient = make_patient()

	def consult(self, **kwargs):
		return health.save_consultation(patient=self.patient, practitioner=self.practitioner, **kwargs)[
			"name"
		]

	def desk_item(self):
		"""An item of the site that is not in the medical store."""
		return (
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": unique("ZZ Desk"),
					"item_group": "Products",
					"stock_uom": "Nos",
				}
			)
			.insert()
			.name
		)

	def test_typed_text_never_reaches_the_desk_history_as_html(self):
		medicine = make_medicine()
		name = self.consult(notes=TAG, prescriptions=[{"medicine": medicine, "comment": TAG}], finish=1)
		read = health.consultation(name)
		self.assertEqual((read.encounter_comment, read.prescriptions[0].comment), (TAG, TAG))
		self.assertEqual(health.patient(self.patient).consultations[0].encounter_comment, TAG)
		self.assertEqual(health.patient(self.patient).prescriptions[0].comment, TAG)
		health.update_consultation(name=name, notes=TAG + "!")
		self.assertEqual(health.consultation(name).encounter_comment, TAG + "!")
		for subject in frappe.get_all(
			"Patient Medical Record", filters={"patient": self.patient}, pluck="subject"
		):
			self.assertNotIn("<img", subject)

	def test_allergies_and_history_are_stored_escaped(self):
		health.save_patient(
			name=self.patient, first_name="ZZ", sex="Female", allergies=TAG, medical_history=TAG
		)
		file = health.patient(self.patient)
		self.assertEqual((file.allergies, file.medical_history), (TAG, TAG))
		for value in frappe.db.get_value("Patient", self.patient, ["allergies", "medical_history"]):
			self.assertNotIn("<", value)

	def test_vital_signs_are_numbers(self):
		name = self.consult(
			notes="x", vitals={"weight": "70,5", "temperature": " 37,5 ", "pulse": 80}, finish=1
		)
		vitals = health.consultation(name).vitals
		self.assertEqual((vitals.weight, vitals.temperature, vitals.pulse), (70.5, "37.5", "80"))
		for bad in ("<b>1</b>", "abc", "-5", "1e5", "1234", "nan"):
			with self.subTest(bad), self.assertRaisesRegex(frappe.ValidationError, "vital signs as numbers"):
				self.consult(notes="x", vitals={"pulse": bad})
			with self.subTest(bad), self.assertRaisesRegex(frappe.ValidationError, "vital signs as numbers"):
				health.update_consultation(name=name, notes="x", vitals={"weight": bad})

	def test_a_request_of_the_doctor_is_recorded_once(self):
		medicine = make_medicine()
		receive(medicine, qty=10)
		template = health.save_procedure_template(
			template=unique("ZZ Care"), items=[{"medicine": medicine, "qty": 2}]
		)["name"]
		self.consult(treatments=[template], finish=1)
		request = health.treatments_requested(patient=self.patient)[0].name
		record = {"patient": self.patient, "template": template, "service_request": request}
		first = health.record_procedure(**record, client_id="zz-first")["name"]
		self.assertTrue(health.record_procedure(**record, client_id="zz-first")["duplicate"])  # sent again
		with self.assertRaisesRegex(frappe.ValidationError, "already recorded"):
			health.record_procedure(**record)
		self.assertEqual(api.medicine(medicine).stock, 8)
		with self.assertRaisesRegex(frappe.ValidationError, "can no longer be cancelled"):
			health.cancel_procedure(first, reason="wrong patient")  # the patient has received it
		self.assertEqual(api.medicine(medicine).stock, 8)

	def test_a_product_may_share_the_name_of_a_test_or_a_treatment(self):
		test, treatment = unique("ZZ Test"), unique("ZZ Care")
		lab.create_test(test)
		health.save_procedure_template(template=treatment, items=[])
		for name, kind, category in (
			(test, "consumable", "Tests and Laboratory"),
			(treatment, "medicine", "Antibiotic"),
		):
			values = {"name": name, "category": category, "unit": "Box", "kind": kind}
			code = api.save_medicine(**values)["code"]
			self.assertEqual((code, api.medicine(code).name), (f"{name} ({kind})", name))
			with self.assertRaises(frappe.DuplicateEntryError):
				api.save_medicine(**values)

	def test_items_outside_the_medical_store_are_refused(self):
		item, medicine = self.desk_item(), make_medicine()
		with self.assertRaisesRegex(frappe.ValidationError, "not found"):
			api.request_stock(items=[{"medicine": item, "qty": 1}])
		with self.assertRaisesRegex(frappe.ValidationError, "not found"):
			health.save_procedure_template(template=unique("ZZ"), items=[{"medicine": item, "qty": 1}])

		# what the Desk already put in a request or a treatment type can stay there
		request = api.request_stock(items=[{"medicine": medicine, "qty": 1}])["request"]
		row = frappe.db.get_value("Material Request Item", {"parent": request}, "name")
		frappe.db.set_value("Material Request Item", row, "item_code", item)
		api.request_stock(name=request, items=[{"medicine": item, "qty": 3}])
		template = health.save_procedure_template(
			template=unique("ZZ"), items=[{"medicine": medicine, "qty": 1}]
		)["name"]
		frappe.db.set_value("Clinical Procedure Item", {"parent": template}, "item_code", item)
		health.save_procedure_template(template=template, name=template, items=[{"medicine": item, "qty": 2}])

	def test_a_medicine_that_was_only_prescribed_is_archived(self):
		medicine = make_medicine()
		name = self.consult(prescriptions=[{"medicine": medicine}], finish=1)
		self.assertTrue(api.delete_medicine(medicine)["archived"])
		self.assertEqual(health.consultation(name).prescriptions[0].medicine, medicine)

	def test_a_list_length_out_of_range_is_corrected(self):
		self.assertEqual([api._limit(x) for x in (-1, "20", 10**9, "x")], [0, 20, 1000, 0])
		self.assertEqual(api.movements(limit=-1), [])
