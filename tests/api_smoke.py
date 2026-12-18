"""Smoke test of the Healthcare Management API against a running site.

Usage: python3 tests/api_smoke.py http://localhost:8088 <accounts.json>
Uses the stock, nurse and admin accounts. Creates a test medicine "ZZ Test Medicine <random>" and moves
stock in and out.
"""

import uuid

from smoke import check, fails, finish, sign_in

stock, nurse, admin = sign_in("stock"), sign_in("nurse"), sign_in("admin")
REFUSED = "do not have permission"
boot = stock.get("boot")
check("boot as stock manager, not admin", boot["user"]["name"] == stock.user and boot["is_admin"] is False)
check("they work in a health center", boot["space"] == "clinic" and boot["center"]["name"])
check(
	"options loaded", "Antibiotic" in boot["options"]["categories"] and "Tablet" in boot["options"]["units"]
)
name = f"ZZ Test Medicine {uuid.uuid4().hex[:5]}"
res = stock.post(
	"save_medicine",
	{
		"name": name,
		"category": "Antibiotic",
		"unit": "Tablet",
		"form": "Tablet",
		"strength": "250mg",
		"location": "Shelf T",
		"minimum": 50,
		"qty": 100,
		"price": 12,
		"expiry": "2030-01-31",
		"lot": "",
	},
)
check("add medicine with starting stock", res["code"] == name and res.get("stock_entry"))
fails(
	"duplicate medicine refused",
	lambda: stock.post("save_medicine", {"name": name, "category": "Antibiotic", "unit": "Tablet"}),
	"already exists",
)
cid = str(uuid.uuid4())
a = stock.post(
	"add_stock", {"medicine": name, "qty": 40, "price": 10, "expiry": "2029-06-30", "client_id": cid}
)
b = stock.post(
	"add_stock", {"medicine": name, "qty": 40, "price": 10, "expiry": "2029-06-30", "client_id": cid}
)
check("add stock is idempotent per client_id", a["stock_entry"] == b["stock_entry"] and b.get("duplicate"))
med = stock.get("medicine", {"code": name})
check("stock 140 in 2 batches", med["stock"] == 140 and len(med["batches"]) == 2)
cid = str(uuid.uuid4())
ask = {
	"medicine": name,
	"qty": 50,
	"reason": "Other authorized adjustment",
	"recipient": "Test note",
	"client_id": cid,
}
asked = stock.post("give_out", ask)
check("asked twice, recorded once", stock.post("give_out", ask)["request"] == asked["request"])
check("asking moves no stock", stock.get("medicine", {"code": name})["stock"] == 140)
check(
	"the request waits for a decision, with its own number",
	any(
		r["name"] == asked["request"] and r["state"] == "pending" and r["number"].startswith("SKY-MI-")
		for r in admin.get("issues")
	),
)
decision = {"name": asked["request"], "action": "approve"}
fails("the person who asks cannot approve", lambda: stock.post("decide_issue", decision), REFUSED)
fails("a nurse cannot take stock out", lambda: nurse.post("give_out", ask), REFUSED)
fails("a nurse does not see the requests", lambda: nurse.get("issues"), REFUSED)
admin.post("decide_issue", decision)
med = stock.get("medicine", {"code": name})
check(
	"the approval takes earliest expiry first (2029 batch 40 -> 0, 2030 batch 100 -> 90)",
	med["stock"] == 90
	and len(med["batches"]) == 1
	and med["batches"][0]["qty"] == 90
	and str(med["batches"][0]["expiry_date"]).startswith("2030"),
)
fails(
	"the retired reasons are refused",
	lambda: stock.post("give_out", {"medicine": name, "qty": 1, "reason": "Dispensed to a patient"}),
	"reason",
)
fails(
	"cannot give out more than stock",
	lambda: stock.post("give_out", {"medicine": name, "qty": 1000, "reason": "Other authorized adjustment"}),
	"not enough",
)
fails(
	"cannot throw away expired stock when none is expired",
	lambda: stock.post("give_out", {"medicine": name, "qty": 1, "reason": "Expired stock"}),
	"expired units",
)
fails(
	"expiry before receipt date refused",
	lambda: stock.post("add_stock", {"medicine": name, "qty": 1, "expiry": "2020-01-01"}),
	"expiry",
)
st = stock.get("medicines", {"search": "ZZ Test"})
check("medicine list filter by search", any(r["code"] == name for r in st))
check("status ok (90 > min 50)", next(r for r in st if r["code"] == name)["status"] == "ok")
refused = stock.post("give_out", {"medicine": name, "qty": 5, "reason": "Damaged stock"})["request"]
admin.post("decide_issue", {"name": refused, "action": "reject", "note": "Count it again"})
check("a refused request moves no stock", stock.get("medicine", {"code": name})["stock"] == 90)
damaged = stock.post("give_out", {"medicine": name, "qty": 50, "reason": "Damaged stock"})["request"]
admin.post("decide_issue", {"name": damaged, "action": "approve"})
low = stock.get("medicines", {"status": "low"})
check("status low after stock 40 < min 50", any(r["code"] == name for r in low))
req = nurse.post(
	"request_stock",
	{
		"medicine": name,
		"qty": 200,
		"urgency": "Urgent",
		"reason": "Running low",
		"client_id": str(uuid.uuid4()),
	},
)
check("request created", req["request"].startswith("MAT-MR"))
fails(
	"a stock manager cannot approve a colleague's request",
	lambda: stock.post("decide_request", {"name": req["request"], "action": "approve"}),
	"clinic administrator decides",
)
# people and centers are managed in the network admin space only (tests/network_smoke.py)
fails("center staff cannot manage users", lambda: stock.get("network.staff"), REFUSED)
fails("a center manager cannot manage users", lambda: admin.get("network.staff"), REFUSED)
d = admin.post("decide_request", {"name": req["request"], "action": "approve", "note": "OK"})
check("admin approves request", d["state"] == "approved")
req2 = stock.post("request_stock", {"medicine": name, "qty": 5, "urgency": "Routine"})
d2 = admin.post("decide_request", {"name": req2["request"], "action": "reject", "note": "Not needed"})
check("admin rejects request", d2["state"] == "rejected")
rq = stock.get("requests")
check(
	"requests list shows both states",
	{r["name"]: r["state"] for r in rq}.get(req["request"]) == "approved"
	and {r["name"]: r["state"] for r in rq}.get(req2["request"]) == "rejected",
)
mv = stock.get("movements", {"medicine": name})
check(
	"movements: 2 in + 3 out rows with batch and user",
	len(mv) == 5 and all(m["batch"] for m in mv) and mv[0]["by"],
)
dash = stock.get("dashboard")
check("dashboard counts", dash["counts"]["medicines"] >= 1 and len(dash["activity"]) == 14)
exp = stock.get("expiring", {"days": 3650})
check("expiring report", any(r["medicine"] == name for r in exp))
check("admin boot", admin.get("boot")["is_admin"] is True)
cat = f"ZZ Category {uuid.uuid4().hex[:5]}"
made = stock.post("add_category", {"name": f"  {cat}  "})
check("a category can be added from the app", made["created"] and made["name"] == cat)
check("the new category is offered", cat in stock.get("boot")["options"]["categories"])
again = stock.post("add_category", {"name": cat.lower()})
check("adding it again returns the same one", not again["created"] and again["name"] == cat)
fails("a category needs a name", lambda: stock.post("add_category", {"name": "  "}), "name")
fails(
	"a name used elsewhere in ERPNext is refused",
	lambda: stock.post("add_category", {"name": "Products"}),
	"already exists",
)
fails(
	"a stock manager cannot delete a category", lambda: stock.post("delete_category", {"name": cat}), REFUSED
)
used = stock.get("medicine", {"code": name})["category"]
fails(
	"a category that medicines use cannot be deleted",
	lambda: admin.post("delete_category", {"name": used}),
	"still use",
)
admin.post("delete_category", {"name": cat})
check("a Clinic Admin can delete an unused category", cat not in stock.get("boot")["options"]["categories"])
mcid = str(uuid.uuid4())
ma = {
	"name": f"ZZ Retry Med {mcid[:5]}",
	"category": "Analgesic",
	"unit": "Tablet",
	"minimum": 5,
	"client_id": mcid,
}
m1, m2 = stock.post("save_medicine", ma), stock.post("save_medicine", ma)
check("a medicine sent twice is created once", m1["code"] == m2["code"])
# a tab can hold changes made by someone whose session ended while another person signed in
stock.extra = {"X-Sky-Healthcare-User": admin.user}
fails(
	"a change made by someone else is refused with this session",
	lambda: stock.post("add_category", {"name": f"ZZ Other {uuid.uuid4().hex[:5]}"}),
	"session ended",
)
stock.extra = {"X-Sky-Healthcare-User": stock.user}
check(
	"a change made by the signed-in person goes through",
	stock.post("add_category", {"name": used})["name"] == used,
)
stock.extra = {}
finish()
