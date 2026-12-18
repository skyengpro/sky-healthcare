import frappe
from erpnext.stock.doctype.serial_and_batch_bundle.serial_and_batch_bundle import get_batch_qty_for_stock
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from sky_healthcare import api, centers, health, network
from sky_healthcare.tests.utils import (
	CENTER_DETAILS,
	ensure_stock_adjustment_account,
	issue,
	make_center,
	make_medicine,
	make_staff,
	run_as,
	unique,
)


def make_network_admin():
	email = f"{frappe.generate_hash(length=10)}@example.com"
	frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": "Network",
			"send_welcome_email": 0,
			"user_type": "Website User",
			"roles": [{"role": centers.NETWORK_ADMIN}],
		}
	).insert(ignore_permissions=True)
	return email


class TestCenterIsolation(IntegrationTestCase):
	"""Two centers in one company: nothing made in one is seen or changed from the other."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_stock_adjustment_account()
		cls.north, cls.south = make_center(), make_center()
		cls.north_staff = make_staff(center=cls.north)
		cls.north_admin = make_staff("Clinic Admin", center=cls.north)
		cls.south_staff = make_staff(center=cls.south)
		cls.south_admin = make_staff("Clinic Admin", center=cls.south)

	def setUp(self):
		# stock stays between tests of a class, so each test gets its own medicine
		self.medicine = run_as(self.north_staff, make_medicine)

	def receive(self, user, qty=10, days=300):
		return run_as(
			user,
			api.add_stock,
			medicine=self.medicine,
			qty=qty,
			expiry=add_days(nowdate(), days),
			lot=frappe.generate_hash(length=10),
		)

	def patient_of(self, user):
		return run_as(user, health.save_patient, first_name=unique("ZZ Patient"), sex="Female")["name"]

	def test_each_center_has_its_own_store(self):
		north, south = (frappe.get_doc("Health Center", c) for c in (self.north, self.south))
		self.assertTrue(north.warehouse)
		self.assertNotEqual(north.warehouse, south.warehouse)
		self.assertEqual(frappe.db.get_value("Warehouse", north.warehouse, "company"), north.company)

	def test_stock_and_batches_stay_in_their_center(self):
		self.receive(self.north_staff, qty=12)

		north = run_as(self.north_staff, api.medicine, self.medicine)
		south = run_as(self.south_staff, api.medicine, self.medicine)
		self.assertEqual((north.stock, len(north.batches)), (12, 1))
		self.assertEqual((south.stock, south.batches, south.movements), (0, [], []))
		self.assertIsNone(south.nearest_expiry)

		with self.assertRaisesRegex(frappe.ValidationError, "Not enough valid stock"):
			run_as(self.south_staff, api.give_out, medicine=self.medicine, qty=1, reason="Damaged stock")

	def test_a_batch_shared_by_two_centers_is_counted_per_store(self):
		lot = frappe.generate_hash(length=10)
		expiry = add_days(nowdate(), 20)
		for user, qty in ((self.north_staff, 5), (self.south_staff, 8)):
			run_as(user, api.add_stock, medicine=self.medicine, qty=qty, expiry=expiry, lot=lot)

		issue(self.medicine, 3, user=self.south_staff, center=self.south)

		self.assertEqual(frappe.db.get_value("Batch", lot, "batch_qty"), 10)  # ERPNext's site-wide total
		for user, center, qty in ((self.north_staff, self.north, 5), (self.south_staff, self.south, 5)):
			warehouse = frappe.db.get_value("Health Center", center, "warehouse")
			self.assertEqual(centers.batch_stock(warehouse, self.medicine).get(lot), qty)
			self.assertEqual(get_batch_qty_for_stock(batch_no=lot, warehouse=warehouse), qty)
			expiring = [r for r in run_as(user, api.expiring) if r.batch == lot]
			self.assertEqual([r.qty for r in expiring], [qty])

	def test_minimum_levels_are_kept_per_center(self):
		item = frappe.db.get_value(
			"Item", self.medicine, ["item_name", "item_group", "stock_uom"], as_dict=True
		)
		for user, minimum in ((self.north_staff, 10), (self.south_staff, 25)):
			run_as(
				user,
				api.save_medicine,
				name=item.item_name,
				category=item.item_group,
				unit=item.stock_uom,
				minimum=minimum,
				code=self.medicine,
			)
		self.assertEqual(run_as(self.north_staff, api.medicine, self.medicine).minimum, 10)
		self.assertEqual(run_as(self.south_staff, api.medicine, self.medicine).minimum, 25)

	def test_a_medicine_in_stock_elsewhere_cannot_be_deleted(self):
		self.receive(self.north_staff, qty=1)
		with self.assertRaisesRegex(frappe.ValidationError, "another health center"):
			run_as(self.south_admin, api.delete_medicine, self.medicine)
		self.assertFalse(frappe.db.get_value("Item", self.medicine, "disabled"))

	def test_patients_are_invisible_to_another_center(self):
		patient = self.patient_of(self.north_staff)

		self.assertIn(patient, [p.name for p in run_as(self.north_staff, health.patients)])
		self.assertNotIn(patient, [p.name for p in run_as(self.south_staff, health.patients)])
		calls = [
			(health.patient, {"name": patient}),
			(health.save_patient, {"name": patient, "first_name": "Changed", "sex": "Female"}),
			(health.save_consultation, {"patient": patient, "notes": "Seen"}),
			(health.record_procedure, {"patient": patient, "template": "Any"}),
		]
		for fn, kwargs in calls:
			with self.subTest(fn.__name__), self.assertRaises(frappe.DoesNotExistError):
				run_as(self.south_staff, fn, **kwargs)
		self.assertNotEqual(frappe.db.get_value("Patient", patient, "first_name"), "Changed")

	def test_care_records_carry_the_patient_center(self):
		patient = self.patient_of(self.north_staff)
		encounter = run_as(
			self.north_staff,
			health.save_consultation,
			patient=patient,
			notes="Fever",
			vitals={"temperature": "38"},
			finish=1,
		)["name"]

		self.assertEqual(frappe.db.get_value("Patient Encounter", encounter, centers.FIELD), self.north)
		self.assertEqual(
			frappe.db.get_value("Vital Signs", {"encounter": encounter}, centers.FIELD), self.north
		)
		with self.assertRaises(frappe.DoesNotExistError):
			run_as(self.south_staff, health.consultation, encounter)
		self.assertNotIn(encounter, [c.name for c in run_as(self.south_staff, health.consultations)])

	def test_a_doctor_of_another_center_cannot_be_chosen(self):
		patient = self.patient_of(self.north_staff)
		south_doctor = frappe.db.get_value("Healthcare Practitioner", {"user_id": self.south_staff}, "name")

		self.assertNotIn(south_doctor, [p.name for p in run_as(self.north_staff, health.practitioners)])
		with self.assertRaisesRegex(frappe.ValidationError, "choose the doctor"):
			run_as(
				self.north_staff,
				health.save_consultation,
				patient=patient,
				practitioner=south_doctor,
				notes="x",
			)

	def test_requests_stay_in_their_center(self):
		name = run_as(self.north_staff, api.request_stock, medicine=self.medicine, qty=4)["request"]

		self.assertEqual(frappe.db.get_value("Material Request", name, centers.FIELD), self.north)
		self.assertNotIn(name, [r.name for r in run_as(self.south_admin, api.requests)])
		with self.assertRaises(frappe.DoesNotExistError):
			run_as(self.south_admin, api.decide_request, name, "approve")
		with self.assertRaises(frappe.DoesNotExistError):
			run_as(self.south_admin, api.request_stock, name=name, medicine=self.medicine, qty=9)
		self.assertEqual(frappe.db.get_value("Material Request", name, "docstatus"), 0)

	def test_only_the_center_administrators_hear_about_a_request(self):
		name = run_as(self.north_staff, api.request_stock, medicine=self.medicine, qty=2)["request"]
		told = frappe.get_all("Notification Log", filters={"document_name": name}, pluck="for_user")
		self.assertEqual(told, [self.north_admin])

	def test_an_automatic_reorder_request_is_split_by_center(self):
		north_wh, south_wh = (
			frappe.db.get_value("Health Center", c, "warehouse") for c in (self.north, self.south)
		)
		mr = frappe.get_doc(
			{
				"doctype": "Material Request",
				"material_request_type": "Purchase",
				"company": frappe.db.get_value("Health Center", self.north, "company"),
				"schedule_date": add_days(nowdate(), 7),
				"auto_created_via_reorder": 1,
				"items": [
					{
						"item_code": self.medicine,
						"qty": 3,
						"warehouse": north_wh,
						"schedule_date": add_days(nowdate(), 7),
					},
					{
						"item_code": self.medicine,
						"qty": 4,
						"warehouse": south_wh,
						"schedule_date": add_days(nowdate(), 7),
					},
				],
			}
		)
		mr.flags.ignore_permissions = True
		mr.insert()
		mr.submit()

		self.assertEqual((mr.get(centers.FIELD), [r.qty for r in mr.items]), (self.north, [3]))
		other = frappe.get_all(
			"Material Request",
			filters={
				centers.FIELD: self.south,
				"auto_created_via_reorder": 1,
				"creation": [">=", mr.creation],
			},
			fields=["name", "docstatus"],
		)
		self.assertEqual(len(other), 1)
		self.assertEqual(other[0].docstatus, 1)
		self.assertEqual(
			frappe.get_all("Material Request Item", filters={"parent": other[0].name}, pluck="warehouse"),
			[south_wh],
		)


class TestNetworkAdministration(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.admin = make_network_admin()
		cls.first, cls.second = make_center(), make_center()

	def test_network_admin_opens_the_admin_space_only(self):
		boot = run_as(self.admin, api.boot)
		self.assertEqual(boot["space"], "network")
		self.assertNotIn("options", boot)
		for fn in (api.medicines, api.requests, api.dashboard, health.patients, health.consultations):
			with self.subTest(fn.__name__), self.assertRaises(frappe.PermissionError):
				run_as(self.admin, fn)

	def test_center_staff_cannot_use_network_endpoints(self):
		manager = make_staff("Clinic Admin", center=self.first)
		for fn, kwargs in (
			(network.staff, {}),
			(network.patients, {}),
			(network.health_centers, {}),
			(network.save_health_center, {"center_name": unique("ZZ Center")}),
			(network.save_staff, {"email": "x@example.com", "full_name": "X", "center": self.first}),
		):
			with self.subTest(fn.__name__), self.assertRaises(frappe.PermissionError):
				run_as(manager, fn, **kwargs)

	def test_the_patient_list_covers_every_center_sorted_by_center(self):
		tag = frappe.generate_hash(length=8)
		made = {}
		for center in (self.first, self.second):
			nurse = make_staff(center=center)
			for letter in ("B", "A"):
				patient = run_as(
					nurse,
					health.save_patient,
					first_name=f"ZZ {tag} {letter}",
					sex="Female",
					mobile="677 12 34 56",
				)["name"]
				made.setdefault(center, []).insert(0, patient)
		by_center = sorted(made, key=str.lower)
		expected = [p for center in by_center for p in made[center]]

		page = run_as(self.admin, network.patients, search=tag)
		self.assertEqual([p.name for p in page["rows"]], expected)
		self.assertEqual([p.center for p in page["rows"]], [c for c in by_center for _ in range(2)])
		self.assertEqual(page["total"], 4)

		second_page = run_as(self.admin, network.patients, search=tag, start=3, limit=3)
		self.assertEqual(([p.name for p in second_page["rows"]], second_page["total"]), (expected[3:], 4))

		one = run_as(self.admin, network.patients, search=tag, center=self.first)
		self.assertEqual([p.name for p in one["rows"]], made[self.first])
		# a phone number is the patient's data: it finds nobody
		phone = run_as(self.admin, network.patients, search="67712 3456", center=self.first)
		self.assertEqual(phone["rows"], [])

	def test_the_patient_list_holds_no_patient_data(self):
		nurse = make_staff(center=self.first)
		patient = run_as(
			nurse, health.save_patient, first_name=unique("ZZ Patient"), sex="Male", mobile="677 00 00 00"
		)["name"]

		rows = run_as(self.admin, network.patients, center=self.first, limit=1)["rows"]
		self.assertEqual(set(rows[0]), {"name", "patient_name", "creation", "center", "center_name"})
		with self.assertRaises(frappe.PermissionError):
			run_as(self.admin, health.patient, patient)

	def test_a_page_of_patients_is_limited(self):
		nurse = make_staff(center=self.first)
		run_as(nurse, health.save_patient, first_name=unique("ZZ Patient"), sex="Male")
		for limit in (0, -5, "x"):
			with self.subTest(limit):
				rows = run_as(self.admin, network.patients, center=self.first, start=-1, limit=limit)["rows"]
				self.assertEqual(len(rows), 1)

	def test_a_user_without_a_center_is_blocked(self):
		email = make_staff(center=self.first)
		frappe.db.set_value("User", email, centers.FIELD, None)
		centers.clear_cache()
		self.assertEqual(run_as(email, api.boot)["space"], "blocked")
		with self.assertRaises(centers.NoCenter):
			run_as(email, api.medicines)

	def test_a_closed_center_blocks_its_staff(self):
		center = make_center()
		email = make_staff(center=center)
		run_as(self.admin, network.save_health_center, center_name=center, name=center, enabled=0)
		centers.clear_cache()
		self.assertEqual(run_as(email, api.boot)["space"], "blocked")

	def test_a_transfer_keeps_past_records_where_they_were_made(self):
		nurse = run_as(self.admin, make_staff, center=self.first)
		patient = run_as(nurse, health.save_patient, first_name=unique("ZZ Patient"), sex="Male")["name"]

		result = run_as(
			self.admin, network.save_staff, email=nurse, full_name="Test Staff", center=self.second
		)

		self.assertTrue(result["moved"])
		self.assertEqual(frappe.db.get_value("Patient", patient, centers.FIELD), self.first)
		self.assertNotIn(patient, [p.name for p in run_as(nurse, health.patients)])
		history = run_as(self.admin, network.staff_history, nurse)
		self.assertEqual([h.health_center for h in history], [self.second, self.first])
		self.assertIsNone(history[0].to_datetime)
		self.assertIsNotNone(history[1].to_datetime)
		self.assertEqual(history[0].assigned_by, self.admin)

	def test_a_person_cannot_change_their_own_center(self):
		nurse = make_staff(center=self.first)
		user = frappe.get_doc("User", nurse)
		user.set(centers.FIELD, self.second)
		frappe.set_user(nurse)
		try:
			with self.assertRaisesRegex(frappe.PermissionError, "network administrator"):
				user.save()
		finally:
			frappe.set_user("Administrator")
		# not through a plain save by a system manager either: the transfer log would miss it
		user.reload()
		user.set(centers.FIELD, self.second)
		with self.assertRaises(frappe.PermissionError):
			user.save(ignore_permissions=True)
		self.assertEqual(centers.user_center(nurse), self.first)
		# other changes to the user still save
		user.reload()
		user.first_name = "Renamed"
		user.save(ignore_permissions=True)

	def test_saving_without_a_move_adds_no_history(self):
		nurse = make_staff(center=self.first)
		run_as(self.admin, network.save_staff, email=nurse, full_name="Renamed", center=self.first)
		self.assertEqual(len(run_as(self.admin, network.staff_history, nurse)), 1)

	def test_a_network_admin_cannot_be_given_a_center_role(self):
		other = make_network_admin()
		with self.assertRaisesRegex(frappe.ValidationError, "cannot also work in a center"):
			run_as(self.admin, network.save_staff, email=other, full_name="X", center=self.first)

	def test_a_new_center_needs_its_region_town_and_responsible(self):
		for field in CENTER_DETAILS:
			for value in (None, "  "):
				details = {**CENTER_DETAILS, field: value}
				with self.subTest(field, value=value), self.assertRaises(frappe.MandatoryError):
					run_as(self.admin, network.save_health_center, center_name=unique("ZZ Center"), **details)

		center = make_center()
		run_as(self.admin, network.save_health_center, center_name=center, name=center, town="Yaounde")
		saved = frappe.db.get_value("Health Center", center, list(CENTER_DETAILS), as_dict=True)
		self.assertEqual(saved, {**CENTER_DETAILS, "town": "Yaounde"})
		with self.assertRaises(frappe.MandatoryError):
			run_as(self.admin, network.save_health_center, center_name=center, name=center, town="")

	def test_a_center_made_before_the_details_can_still_be_edited(self):
		center = make_center()
		frappe.db.set_value("Health Center", center, dict.fromkeys(CENTER_DETAILS))
		run_as(self.admin, network.save_health_center, center_name=center, name=center, phone="677000000")
		self.assertEqual(frappe.db.get_value("Health Center", center, "phone"), "677000000")

	def test_a_person_needs_a_center(self):
		email = f"{frappe.generate_hash(length=10)}@example.com"
		with self.assertRaisesRegex(frappe.ValidationError, "open health center"):
			run_as(self.admin, network.save_staff, email=email, full_name="No Center", center="")
		self.assertFalse(frappe.db.exists("User", email))

	def test_a_center_is_never_deleted(self):
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be deleted"):
			frappe.delete_doc("Health Center", self.first, ignore_permissions=True)

	def test_staff_roles_are_a_list(self):
		email = f"{frappe.generate_hash(length=10)}@example.com"
		run_as(
			self.admin,
			network.save_staff,
			email=email,
			full_name="Two Roles",
			center=self.first,
			roles=["Clinic Admin", "Clinic Nurse"],
		)
		row = next(r for r in run_as(self.admin, network.staff, center=self.first) if r["name"] == email)
		self.assertEqual(row["roles"], ["Clinic Nurse", "Clinic Admin"])

		# a transfer without roles keeps them
		run_as(
			self.admin,
			network.save_staff,
			email=email,
			full_name="Two Roles",
			center=self.second,
			confirm_admin=1,
		)
		self.assertEqual(set(frappe.get_roles(email)) & set(api.APP_ROLES), {"Clinic Nurse", "Clinic Admin"})

		run_as(
			self.admin,
			network.save_staff,
			email=email,
			full_name="Two Roles",
			center=self.second,
			roles='["Clinic Nurse"]',
		)
		self.assertNotIn("Clinic Admin", frappe.get_roles(email))
		for bad in ([], ["System Manager"], ["Clinic Staff"], ["Clinic Nurse", centers.NETWORK_ADMIN]):
			with self.subTest(bad), self.assertRaises(frappe.ValidationError):
				run_as(
					self.admin, network.save_staff, email=email, full_name="X", center=self.second, roles=bad
				)


class TestWardsAndBeds(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.admin = make_network_admin()
		cls.first, cls.second = make_center(), make_center()

	def add_ward(self, center, label="Ward A"):
		return run_as(self.admin, network.save_ward, center=center, label=label)["name"]

	def add_bed(self, ward, label="Bed 1"):
		return run_as(self.admin, network.save_bed, ward=ward, label=label)["name"]

	def test_each_center_has_its_own_wards_with_the_same_names(self):
		a, b = self.add_ward(self.first), self.add_ward(self.second)
		bed_a, bed_b = self.add_bed(a), self.add_bed(b)
		self.assertNotEqual(bed_a, bed_b)
		# readable docnames: "Bed 1 - Ward A - <center> - <abbr>"
		self.assertTrue(a.startswith(f"Ward A - {self.first} - "), a)
		self.assertTrue(bed_a.startswith(f"Bed 1 - Ward A - {self.first} - "), bed_a)

		tree = run_as(self.admin, network.center_wards, self.first)
		ward = next(w for w in tree if w["name"] == a)
		self.assertEqual(ward["label"], "Ward A")
		self.assertEqual(ward["beds"], [{"name": bed_a, "label": "Bed 1", "occupied": False}])
		self.assertNotIn(b, [w["name"] for w in tree])

		bed = frappe.get_doc("Healthcare Service Unit", bed_a)
		self.assertEqual((bed.inpatient_occupancy, bed.occupancy_status), (1, "Vacant"))
		self.assertEqual(bed.get(centers.FIELD), self.first)
		root = frappe.db.get_value("Health Center", self.first, "service_unit")
		self.assertEqual(
			frappe.db.get_value("Healthcare Service Unit", a, "parent_healthcare_service_unit"), root
		)
		counts = {c.name: c.beds for c in run_as(self.admin, network.health_centers)}
		self.assertEqual(counts[self.first], 1)

	def test_names_are_unique_within_a_center(self):
		ward = self.add_ward(self.first, "Ward Dup")
		with self.assertRaises(frappe.DuplicateEntryError):
			self.add_ward(self.first, "Ward Dup")
		self.add_bed(ward, "Bed X")
		with self.assertRaises(frappe.DuplicateEntryError):
			self.add_bed(ward, "Bed X")

	def test_rename_keeps_the_record(self):
		ward = self.add_ward(self.first, "Ward R")
		bed = self.add_bed(ward, "Bed R")
		self.assertEqual(run_as(self.admin, network.save_bed, name=bed, label="Bed S")["name"], bed)
		run_as(self.admin, network.save_ward, name=ward, label="Ward S")
		tree = {w["name"]: w for w in run_as(self.admin, network.center_wards, self.first)}
		self.assertEqual(tree[ward]["label"], "Ward S")
		self.assertEqual(tree[ward]["beds"][0]["label"], "Bed S")

	def test_occupied_or_used_beds_stay(self):
		ward = self.add_ward(self.first, "Ward O")
		bed = self.add_bed(ward, "Bed O")
		with self.assertRaisesRegex(frappe.ValidationError, "beds of this ward first"):
			run_as(self.admin, network.remove_unit, ward)
		frappe.db.set_value("Healthcare Service Unit", bed, "occupancy_status", "Occupied")
		for fn, kwargs in ((network.remove_unit, {}), (network.save_bed, {"label": "Bed P"})):
			with self.subTest(fn.__name__), self.assertRaisesRegex(frappe.ValidationError, "occupied"):
				run_as(self.admin, fn, name=bed, **kwargs)
		frappe.db.set_value("Healthcare Service Unit", bed, "occupancy_status", "Vacant")
		run_as(self.admin, network.remove_unit, bed)
		run_as(self.admin, network.remove_unit, ward)
		self.assertFalse(frappe.db.exists("Healthcare Service Unit", ward))

	def test_roots_cannot_be_changed(self):
		self.add_ward(self.first, "Ward T")
		root = frappe.db.get_value("Health Center", self.first, "service_unit")
		company_root = frappe.db.get_value("Healthcare Service Unit", root, "parent_healthcare_service_unit")
		for unit in (root, company_root):
			with self.subTest(unit), self.assertRaises(frappe.DoesNotExistError):
				run_as(self.admin, network.remove_unit, unit)

	def test_center_staff_cannot_manage_beds(self):
		manager = make_staff("Clinic Admin", center=self.first)
		with self.assertRaises(frappe.PermissionError):
			run_as(manager, network.save_ward, center=self.first, label="Ward Z")
		with self.assertRaises(frappe.PermissionError):
			run_as(manager, network.center_wards, self.first)
