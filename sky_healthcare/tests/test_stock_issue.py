"""Phase 6: giving stock out takes two people. Asking moves nothing; approving moves exactly what was asked."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, nowdate

from sky_healthcare import api, rbac
from sky_healthcare.tests.test_rbac_enforcement import RoleCase
from sky_healthcare.tests.utils import (
	ensure_stock_adjustment_account,
	make_center,
	make_medicine,
	make_staff,
	receive,
	run_as,
)


class IssueCase(RoleCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.admin2 = make_staff(rbac.CLINIC_ADMIN, center=cls.center)

	def setUp(self):
		super().setUp()
		self.item = run_as(self.stock, make_medicine)

	def receive(self, qty=10, days=300):
		return run_as(self.stock, receive, self.item, days_to_expiry=days, qty=qty)["batch"]

	def expired_batch(self, qty=4):
		batch = self.receive(qty)
		frappe.db.set_value("Batch", batch, "expiry_date", add_days(nowdate(), -1))
		return batch

	def ask(self, qty=3, reason="Damaged stock", user=None, **kwargs):
		return run_as(user or self.stock, api.give_out, medicine=self.item, qty=qty, reason=reason, **kwargs)[
			"request"
		]

	def decide(self, name, action="approve", user=None, **kwargs):
		return run_as(user or self.admin, api.decide_issue, name, action, **kwargs)

	def on_shelf(self):
		return flt(run_as(self.stock, api.medicine, self.item).stock)

	def row(self, name, user=None):
		return next(r for r in run_as(user or self.stock, api.issues) if r.name == name)

	def entries(self, name):
		return frappe.get_all(
			"Stock Entry Detail",
			filters={"material_request": name, "docstatus": 1},
			fields=["parent", "batch_no", "qty"],
			order_by="idx",
		)


class TestAsking(IssueCase):
	def test_asking_moves_nothing(self):
		self.receive(10)
		answer = run_as(
			self.stock, api.give_out, medicine=self.item, qty=3, reason="Damaged stock", recipient="Broken"
		)
		self.assertEqual(answer["state"], "pending")
		self.assertEqual(self.on_shelf(), 10)
		self.assertEqual(self.entries(answer["request"]), [])
		item = run_as(self.stock, api.medicine, self.item)
		self.assertEqual((item.waiting_out, item.waiting_out_expired), (3, 0))
		row = self.row(answer["request"])
		self.assertEqual(
			(row.state, row.medicine, row.qty, row.reason, row.recipient),
			("pending", self.item, 3, "Damaged stock", "Broken"),
		)

	def test_what_already_waits_cannot_be_asked_for_again(self):
		self.receive(10)
		first = self.ask(7)
		with self.assertRaisesRegex(frappe.ValidationError, "already waiting"):
			self.ask(4)
		self.ask(3)
		self.decide(first, "reject")
		self.ask(7)

	def test_expired_and_valid_stock_are_counted_apart(self):
		self.receive(5)
		self.expired_batch(4)
		self.ask(4, "Expired stock")
		self.ask(5)
		with self.assertRaisesRegex(frappe.ValidationError, "already waiting"):
			self.ask(1, "Expired stock")

	def test_a_request_sent_twice_is_kept_once(self):
		self.receive(10)
		client_id = frappe.generate_hash()
		name = self.ask(client_id=client_id)
		again = run_as(
			self.stock,
			api.give_out,
			medicine=self.item,
			qty=3,
			reason="Damaged stock",
			client_id=client_id,
		)
		self.assertEqual((again["request"], again["state"], again["duplicate"]), (name, "pending", True))

	def test_a_give_out_recorded_before_the_update_is_not_asked_for_again(self):
		"""A device can retry a change that the former version had already recorded as a stock movement."""
		self.receive(10)
		entry = self.decide(self.ask())["stock_entry"]
		frappe.db.set_value("Stock Entry", entry, "custom_client_id", "old-device-change")
		again = run_as(
			self.stock,
			api.give_out,
			medicine=self.item,
			qty=3,
			reason="Damaged stock",
			client_id="old-device-change",
		)
		self.assertEqual((again["stock_entry"], again["duplicate"]), (entry, True))

	def test_the_day_asked_is_kept_and_never_in_the_future(self):
		self.receive(10)
		for sent, kept in ((-2, -2), (3, 0)):
			name = self.ask(1, date=add_days(nowdate(), sent))
			self.assertEqual(str(self.row(name).date), add_days(nowdate(), kept))

	def test_issues_have_their_own_numbers(self):
		self.receive(10)
		numbers = [self.row(self.ask(1)).number for _ in range(2)]
		year = frappe.utils.getdate().year
		self.assertRegex(numbers[0], rf"^SKY-MI-{year}-\d{{3,}}$")
		self.assertEqual(int(numbers[1].split("-")[-1]), int(numbers[0].split("-")[-1]) + 1)


class TestDeciding(IssueCase):
	def test_approval_moves_the_stock_from_the_batches_that_expire_first(self):
		later = self.receive(5, days=300)
		name = self.ask(5)
		sooner = self.receive(2, days=100)  # arrives after the request: batches are picked at approval
		answer = self.decide(name)
		self.assertEqual(answer["batches"], [sooner, later])
		self.assertEqual([(e.batch_no, e.qty) for e in self.entries(name)], [(sooner, 2), (later, 3)])
		self.assertEqual(self.on_shelf(), 2)
		self.assertEqual(frappe.db.get_value("Material Request", name, "status"), "Issued")
		self.assertEqual(run_as(self.stock, api.medicine, self.item).waiting_out, 0)

	def test_the_request_names_who_asked_and_who_approved(self):
		self.receive(5)
		name = self.ask()
		entry = self.decide(name, note="Seen")["stock_entry"]
		self.assertEqual(frappe.db.get_value("Material Request", name, "owner"), self.stock)
		self.assertEqual(frappe.db.get_value("Stock Entry", entry, "owner"), self.admin)
		row = self.row(name)
		self.assertEqual((row.state, row.note, row.stock_entry), ("approved", "Seen", entry))
		self.assertTrue(row.requested_by and row.decided_by)

	def test_nobody_approves_their_own_request_whatever_their_roles(self):
		self.receive(5)
		both = make_staff(rbac.STOCK_MANAGER, center=self.center)
		name = self.ask(user=both)
		frappe.get_doc("User", both).add_roles(rbac.CLINIC_ADMIN)
		self.assertFalse(self.row(name, both).can_decide)
		for action in ("approve", "reject"):
			self.refused(both, api.decide_issue, name, action)
		self.assertEqual(self.on_shelf(), 5)

	def test_only_a_clinic_admin_decides(self):
		self.receive(5)
		name = self.ask()
		other = make_staff(rbac.STOCK_MANAGER, center=self.center)
		for user in (self.doctor, self.nurse, other):
			self.refused(user, api.decide_issue, name, "approve")
		for user in (self.doctor, self.nurse):
			self.refused(user, api.issues)

	def test_a_request_is_decided_once(self):
		self.receive(10)
		for action in ("approve", "reject"):
			with self.subTest(action):
				name = self.ask(2)
				self.decide(name, action)
				before = self.on_shelf()
				for again in ("approve", "reject"):
					with self.assertRaisesRegex(frappe.ValidationError, "already been handled"):
						self.decide(name, again, user=self.admin2)
				self.assertEqual(self.on_shelf(), before)

	def test_stock_that_ran_short_refuses_the_approval(self):
		self.receive(5)
		name = self.ask(5)
		frappe.db.set_value("Material Request Item", {"parent": name}, {"qty": 6, "stock_qty": 6})
		with self.assertRaisesRegex(frappe.ValidationError, "Only 5"):
			self.decide(name)
		self.assertEqual((self.on_shelf(), self.row(name).state), (5, "pending"))

	def test_a_batch_that_expired_while_waiting_is_not_given_out(self):
		batch = self.receive(5)
		name = self.ask(5)
		frappe.db.set_value("Batch", batch, "expiry_date", add_days(nowdate(), -1))
		with self.assertRaisesRegex(frappe.ValidationError, "Not enough valid stock"):
			self.decide(name)

	def test_expired_stock_takes_expired_batches_only(self):
		self.receive(5)
		expired = self.expired_batch(4)
		self.assertEqual(self.decide(self.ask(4, "Expired stock"))["batches"], [expired])
		self.assertEqual(self.on_shelf(), 5)

	def test_a_rejected_request_moves_nothing_and_says_why(self):
		self.receive(5)
		name = self.ask()
		self.decide(name, "reject", note="Count again")
		row = self.row(name)
		self.assertEqual((row.state, row.note, self.on_shelf()), ("rejected", "Count again", 5))
		self.assertTrue(row.decided_by)

	def test_a_request_changed_since_it_was_seen_is_not_approved(self):
		self.receive(5)
		name = self.ask(1)
		seen = str(self.row(name, self.admin).modified)
		run_as(self.stock, api.change_issue, name, qty=5)
		with self.assertRaisesRegex(frappe.ValidationError, "changed since"):
			self.decide(name, seen=seen)
		self.decide(name, seen=str(self.row(name, self.admin).modified))

	def test_another_center_sees_and_decides_nothing(self):
		self.receive(5)
		name = self.ask()
		stranger = make_staff(rbac.CLINIC_ADMIN, center=make_center())
		self.assertEqual(run_as(stranger, api.issues), [])
		for call in (
			lambda: run_as(stranger, api.decide_issue, name, "approve"),
			lambda: run_as(stranger, api.change_issue, name, qty=1),
			lambda: run_as(stranger, api.withdraw_issue, name),
			lambda: run_as(stranger, api.cancel_issue, name, "x"),
		):
			with self.assertRaises(frappe.DoesNotExistError):
				call()

	def test_purchases_and_issues_do_not_mix(self):
		self.receive(5)
		issue, purchase = self.ask(), self.request_by(self.nurse)
		rows = [{"medicine": self.item, "qty": 1}]
		for call in (
			lambda: run_as(self.admin, api.decide_request, issue, "approve"),
			lambda: run_as(self.stock, api.request_stock, name=issue, items=rows),
			lambda: self.decide(purchase),
			lambda: run_as(self.admin, api.change_issue, purchase, qty=1),
			lambda: run_as(self.admin, api.withdraw_issue, purchase),
		):
			with self.assertRaises(frappe.DoesNotExistError):
				call()
		self.assertNotIn(issue, [r.name for r in run_as(self.stock, api.requests)])
		self.assertNotIn(purchase, [r.name for r in run_as(self.stock, api.issues)])


class TestChangingAndCancelling(IssueCase):
	def test_the_person_who_asked_changes_a_waiting_request(self):
		self.receive(10)
		name = self.ask(8)
		run_as(
			self.stock, api.change_issue, name, qty=10, reason="Other authorized adjustment", recipient="N"
		)
		row = self.row(name)
		self.assertEqual((row.qty, row.reason, row.recipient), (10, "Other authorized adjustment", "N"))
		with self.assertRaisesRegex(frappe.ValidationError, "Not enough valid stock"):
			run_as(self.stock, api.change_issue, name, qty=11)
		self.decide(name)
		self.assertEqual(self.on_shelf(), 0)

	def test_an_admin_only_lowers_the_quantity(self):
		self.receive(10)
		name = self.ask(5)
		self.refused(self.admin, api.change_issue, name, qty=6)
		self.refused(self.admin, api.change_issue, name, qty=5, reason="Expired stock")
		self.refused(self.admin, api.change_issue, name, qty=5, recipient="Someone")
		run_as(self.admin, api.change_issue, name, qty=2)
		self.decide(name)
		self.assertEqual(self.on_shelf(), 8)

	def test_another_stock_manager_changes_nothing(self):
		self.receive(10)
		name, other = self.ask(5), make_staff(rbac.STOCK_MANAGER, center=self.center)
		self.refused(other, api.change_issue, name, qty=1)
		self.refused(other, api.withdraw_issue, name)

	def test_a_withdrawn_request_is_kept_and_holds_nothing(self):
		self.receive(5)
		name = self.ask(5)
		run_as(self.stock, api.withdraw_issue, name)
		self.assertEqual(self.row(name).state, "cancelled")
		self.assertEqual(run_as(self.stock, api.medicine, self.item).waiting_out, 0)
		with self.assertRaisesRegex(frappe.ValidationError, "already been handled"):
			self.decide(name)

	def test_a_decided_request_is_not_changed_or_withdrawn(self):
		self.receive(5)
		name = self.ask()
		self.decide(name)
		for fn, kwargs in ((api.change_issue, {"qty": 1}), (api.withdraw_issue, {})):
			with self.assertRaisesRegex(frappe.ValidationError, "already been handled"):
				run_as(self.stock, fn, name, **kwargs)

	def test_cancelling_returns_the_stock_to_its_batch(self):
		batch = self.receive(5)
		name = self.ask(3)
		self.decide(name, note="Fine")
		self.refused(self.stock, api.cancel_issue, name, "Mistake")
		with self.assertRaisesRegex(frappe.ValidationError, "reason"):
			run_as(self.admin, api.cancel_issue, name, " ")
		run_as(self.admin, api.cancel_issue, name, "Mistake")
		item = run_as(self.stock, api.medicine, self.item)
		self.assertEqual([(b.batch, b.qty) for b in item.batches], [(batch, 5)])
		row = self.row(name)
		self.assertEqual((row.state, row.note), ("cancelled", "Fine\nCancelled: Mistake"))
		with self.assertRaisesRegex(frappe.ValidationError, "Only an approved"):
			run_as(self.admin, api.cancel_issue, name, "Again")

	def test_an_entry_cancelled_in_the_desk_shows_the_request_as_cancelled(self):
		self.receive(5)
		name = self.ask()
		frappe.get_doc("Stock Entry", self.decide(name)["stock_entry"]).cancel()
		self.assertEqual(self.row(name).state, "cancelled")


class TestWhoIsTold(IssueCase):
	def told(self, name):
		return set(
			frappe.get_all(
				"Notification Log",
				filters={"document_type": "Material Request", "document_name": name},
				pluck="for_user",
			)
		)

	def test_only_the_clinic_admins_of_the_center_are_told(self):
		stranger = make_staff(rbac.CLINIC_ADMIN, center=make_center())
		self.receive(5)
		told = self.told(self.ask())
		self.assertEqual(told, {self.admin, self.admin2})
		self.assertNotIn(stranger, told)

	def test_what_waits_is_counted_for_those_who_decide_only(self):
		self.receive(5)
		before = run_as(self.admin, api.dashboard)["counts"]["issues_to_decide"]
		name = self.ask()
		self.assertEqual(run_as(self.admin, api.dashboard)["counts"]["issues_to_decide"], before + 1)
		self.assertIn(name, [r.name for r in run_as(self.admin, api.notifications)["issues"]])
		for user in (self.stock, self.doctor, self.nurse):
			self.assertEqual(run_as(user, api.dashboard)["counts"]["issues_to_decide"], 0)
			self.assertEqual(run_as(user, api.notifications)["issues"], [])
		self.decide(name)
		self.assertEqual(run_as(self.admin, api.dashboard)["counts"]["issues_to_decide"], before)

	def test_the_history_names_who_asked_and_who_approved(self):
		for user, full_name in ((self.stock, "Ada Asks"), (self.admin, "Ben Approves")):
			frappe.db.set_value("User", user, "full_name", full_name)
		self.receive(5)
		name = self.ask(2)
		self.decide(name)
		given, received = run_as(self.stock, api.movements, medicine=self.item)
		self.assertEqual((given.requested_by, given.by, given.qty), ("Ada Asks", "Ben Approves", 2))
		self.assertEqual((received.requested_by, received.by), (None, "Ada Asks"))
		run_as(self.admin, api.cancel_issue, name, "Mistake")
		rows = run_as(self.stock, api.movements, medicine=self.item)
		given = next(r for r in rows if r.direction == "out")
		self.assertEqual((given.cancelled, given.requested_by), (True, "Ada Asks"))

	def test_the_list_is_filtered_by_state_and_day(self):
		self.receive(10)
		old, new, refused = self.ask(1, date=add_days(nowdate(), -5)), self.ask(1), self.ask(1)
		self.decide(refused, "reject")

		def found(**kwargs):
			return {r.name for r in run_as(self.admin, api.issues, **kwargs)} & {old, new, refused}

		self.assertEqual(found(status="pending"), {old, new})
		self.assertEqual(found(status="rejected"), {refused})
		self.assertEqual(found(from_date=nowdate()), {new, refused})
		self.assertEqual(found(to_date=add_days(nowdate(), -1)), {old})


class TestSimultaneousDecisions(IntegrationTestCase):
	"""Two people on two database connections. What they share is committed, so it stays in the test site."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_stock_adjustment_account()
		cls.center = make_center()
		cls.stock = make_staff(rbac.STOCK_MANAGER, center=cls.center)
		cls.admins = [make_staff(rbac.CLINIC_ADMIN, center=cls.center) for _ in range(2)]
		cls.item = run_as(cls.stock, make_medicine)
		run_as(cls.stock, receive, cls.item, qty=100)

	def ask(self, qty=10):
		return run_as(self.stock, api.give_out, medicine=self.item, qty=qty, reason="Damaged stock")[
			"request"
		]

	def entries(self, name):
		return frappe.db.count("Stock Entry Detail", {"material_request": name, "docstatus": 1})

	def both_snapshot_modes(self):
		"""An older MariaDB gives the second person the old row, a newer one raises an error. Both must refuse."""
		if not frappe.db.sql("show variables like 'innodb_snapshot_isolation'"):
			return ["off"]
		return ["off", "on"]

	def refused_after(self, mode, first, second, message):
		"""`second` opened its transaction before `first` was committed, then runs on another connection."""
		frappe.db.commit()  # nosemgrep
		with self.secondary_connection():
			if len(self.both_snapshot_modes()) > 1:
				frappe.db.sql(f"set session innodb_snapshot_isolation = {mode}")
			frappe.db.commit()  # nosemgrep
			frappe.db.sql("select count(*) from `tabMaterial Request`")  # its snapshot starts here
			with self.primary_connection():
				run_as(self.admins[0], *first)
				frappe.db.commit()  # nosemgrep
			with self.assertRaisesRegex(frappe.ValidationError, message):
				run_as(self.admins[1], *second)
			frappe.db.rollback()

	def test_two_approvals_of_one_request_make_one_stock_entry(self):
		for mode in self.both_snapshot_modes():
			with self.subTest(snapshot_isolation=mode):
				name = self.ask()
				call = (api.decide_issue, name, "approve")
				self.refused_after(mode, call, call, "already been handled|at the same moment")
				self.assertEqual(self.entries(name), 1)

	def test_two_approvals_never_count_on_the_same_units(self):
		for mode in self.both_snapshot_modes():
			with self.subTest(snapshot_isolation=mode):
				one, two = self.ask(), self.ask()
				self.refused_after(
					mode,
					(api.decide_issue, one, "approve"),
					(api.decide_issue, two, "approve"),
					"at the same moment",
				)
				self.assertEqual(self.entries(two), 0)
				run_as(self.admins[1], api.decide_issue, two, "approve")  # trying again works

	def test_a_purchase_request_is_decided_once_too(self):
		for mode in self.both_snapshot_modes():
			with self.subTest(snapshot_isolation=mode):
				name = run_as(self.stock, api.request_stock, medicine=self.item, qty=1)["request"]
				self.refused_after(
					mode,
					(api.decide_request, name, "approve"),
					(api.decide_request, name, "reject"),
					"already been handled|at the same moment",
				)
				self.assertEqual(
					frappe.db.get_value("Material Request", name, ["docstatus", "custom_rejected"]), (1, 0)
				)
