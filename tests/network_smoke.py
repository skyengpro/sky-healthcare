"""Smoke test of the network admin space against a running site.

Usage: python3 tests/network_smoke.py http://localhost:8088 <network-email> <network-pw> <staff-email> <staff-pw>
Uses the center "ZZ Smoke Center" (created once, then reused) and creates the user
"zz.move.<random>@healthcenter.local". A center is never deleted, so both stay on the site.
"""

import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

BASE, N_USER, N_PW, S_USER, S_PW = sys.argv[1:6]
PASSWORD = "Tmp-Passw0rd!x9"


class Client:
	def __init__(self, user, pw):
		self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
		self.req("POST", "login", {"usr": user, "pwd": pw}, form=True)
		self.csrf = self.get("boot")["csrf_token"]

	def req(self, verb, method, data=None, form=False):
		# "boot" -> sky_healthcare.api.boot, "network.staff" -> sky_healthcare.network.staff
		path = (
			method
			if method == "login"
			else f"sky_healthcare.{method}"
			if "." in method
			else f"sky_healthcare.api.{method}"
		)
		url, body, headers = f"{BASE}/api/method/{path}", None, {}
		if os.environ.get("SITE_HOST"):
			headers["Host"] = os.environ["SITE_HOST"]
		if verb == "GET" and data:
			url += "?" + urllib.parse.urlencode(data)
		elif data is not None:
			body = urllib.parse.urlencode(data).encode() if form else json.dumps(data).encode()
			headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
			if getattr(self, "csrf", None):
				headers["X-Frappe-CSRF-Token"] = self.csrf
		try:
			return json.loads(
				self.op.open(urllib.request.Request(url, body, headers, method=verb)).read()
			).get("message")
		except urllib.error.HTTPError as e:
			raw = e.read().decode()
			try:
				msg = json.loads(json.loads(raw).get("_server_messages", "[]"))[0]
				msg = json.loads(msg).get("message")
			except Exception:
				msg = raw[:300]
			raise AssertionError(f"{e.code} {msg}")

	def get(self, m, data=None):
		return self.req("GET", m, data)

	def post(self, m, data):
		return self.req("POST", m, data)


ok = 0


def check(label, cond):
	global ok
	print(("PASS " if cond else "FAIL ") + label)
	if not cond:
		raise SystemExit(1)
	ok += 1


def fails(label, fn, text):
	try:
		fn()
	except AssertionError as e:
		check(f"{label} ({e})", text.lower() in str(e).lower())
		return
	check(label + " (no error raised)", False)


tag = uuid.uuid4().hex[:5]
net, staff = Client(N_USER, N_PW), Client(S_USER, S_PW)

# ---- the admin space holds no center data
boot = net.get("boot")
check("the network admin opens the admin space", boot["space"] == "network" and "options" not in boot)
check("the roles the admin can give are listed", "Clinic Staff" in boot["roles"])
for method in ("medicines", "requests", "health.patients"):
	fails(f"the network admin cannot read {method}", lambda m=method: net.get(m), "403")
for method, data in (("network.staff", None), ("network.health_centers", None), ("network.patients", None)):
	fails(
		f"center staff cannot call {method}",
		lambda m=method, d=data: staff.get(m, d),
		"network administrator",
	)

home = staff.get("boot")["center"]["name"]
centers = net.get("network.health_centers")
check("the staff user's center is listed", home in [c["name"] for c in centers])

# ---- a second center, made once and reused
smoke = next((c for c in centers if c["center_name"] == "ZZ Smoke Center"), None)
if smoke:
	net.post(
		"network.save_health_center", {"name": smoke["name"], "center_name": "ZZ Smoke Center", "enabled": 1}
	)
	smoke = smoke["name"]
else:
	smoke = net.post(
		"network.save_health_center",
		{
			"center_name": "ZZ Smoke Center",
			"region": "Littoral",
			"town": "Douala",
			"responsible": "ZZ Manager",
		},
	)["name"]
fails(
	"a new center needs its region, town and responsible",
	lambda: net.post("network.save_health_center", {"center_name": f"ZZ Incomplete {tag}"}),
	"region",
)
fails(
	"two centers cannot share a name",
	lambda: net.post("network.save_health_center", {"center_name": "ZZ Smoke Center"}),
	"already exists",
)

# ---- a person with two roles, then moved to the other center
email = f"zz.move.{tag}@healthcenter.local"
made = net.post(
	"network.save_staff",
	{
		"email": email,
		"full_name": f"ZZ Move {tag}",
		"center": home,
		"roles": ["Clinic Staff", "Clinic Admin"],
		"password": PASSWORD,
	},
)
row = next(r for r in net.get("network.staff", {"center": home}) if r["name"] == email)
check(
	"a person can hold several roles",
	row["roles"] == ["Clinic Staff", "Clinic Admin"] and made["center"] == home,
)
fails(
	"an unknown role is refused",
	lambda: net.post(
		"network.save_staff", {"email": email, "full_name": "X", "center": home, "roles": ["System Manager"]}
	),
	"invalid role",
)
fails(
	"a network administrator cannot work in a center",
	lambda: net.post("network.save_staff", {"email": N_USER, "full_name": "X", "center": home}),
	"cannot also work in a center",
)

patient = staff.post("health.save_patient", {"first_name": f"ZZ Iso {tag}", "sex": "Female"})["name"]
found = net.get("network.patients", {"search": f"ZZ Iso {tag}"})
check(
	"the patient list names the patient and their center",
	found["total"] == 1 and (found["rows"][0]["name"], found["rows"][0]["center"]) == (patient, home),
)
fails("the network admin cannot open the file", lambda: net.get("health.patient", {"name": patient}), "403")
transfer = {"email": email, "full_name": f"ZZ Move {tag}", "center": smoke}
fails(
	"a center manager is not moved without confirming the role",
	lambda: net.post("network.save_staff", transfer),
	"manages the new center",
)
moved = net.post("network.save_staff", {**transfer, "confirm_admin": 1})
check(
	"the transfer is recorded", moved["moved"] is True and moved["roles"] == ["Clinic Staff", "Clinic Admin"]
)
history = [h for h in net.get("network.staff_history", {"email": email}) if h["kind"] == "center"]
check(
	"the history keeps both centers, newest first",
	[h["health_center"] for h in history] == [smoke, home]
	and history[1]["to_datetime"]
	and not history[0]["to_datetime"],
)
mover = Client(email, PASSWORD)
check("after the transfer the person works in the new center", mover.get("boot")["center"]["name"] == smoke)
check(
	"the old center's patients are not visible from the new one",
	patient not in [p["name"] for p in mover.get("health.patients", {"search": f"ZZ Iso {tag}"})],
)
fails("nor can one be opened by name", lambda: mover.get("health.patient", {"name": patient}), "not found")

# ---- wards and beds of the new center
ward = net.post("network.save_ward", {"center": smoke, "label": f"ZZ Ward {tag}"})["name"]
bed = net.post("network.save_bed", {"ward": ward, "label": "Bed 1"})["name"]
net.post("network.save_ward", {"name": ward, "label": f"ZZ Ward {tag} B"})
tree = {w["name"]: w for w in net.get("network.center_wards", {"center": smoke})}
check(
	"a ward and its bed are listed with their names",
	tree[ward]["label"] == f"ZZ Ward {tag} B"
	and tree[ward]["beds"] == [{"name": bed, "label": "Bed 1", "occupied": False}],
)
check(
	"the free bed is offered to the center's staff",
	bed in [b["name"] for w in mover.get("inpatient.free_beds") for b in w["beds"]],
)
check(
	"and not to another center",
	bed not in [b["name"] for w in staff.get("inpatient.free_beds") for b in w["beds"]],
)
fails(
	"a ward with beds cannot be removed",
	lambda: net.post("network.remove_unit", {"name": ward}),
	"beds of this ward",
)
net.post("network.remove_unit", {"name": bed})
net.post("network.remove_unit", {"name": ward})
check(
	"an empty ward and an unused bed can be removed",
	ward not in [w["name"] for w in net.get("network.center_wards", {"center": smoke})],
)

# ---- closing a center locks its staff out, reopening lets them back
net.post("network.save_health_center", {"name": smoke, "center_name": "ZZ Smoke Center", "enabled": 0})
check("a closed center blocks its staff", Client(email, PASSWORD).get("boot")["space"] == "blocked")
fails(
	"nobody can be moved to a closed center",
	lambda: net.post("network.save_staff", {"email": email, "full_name": "X", "center": smoke}),
	"open health center",
)
net.post("network.save_health_center", {"name": smoke, "center_name": "ZZ Smoke Center", "enabled": 1})
check("reopened, the staff are back", Client(email, PASSWORD).get("boot")["space"] == "clinic")
net.post("network.save_staff", {"email": email, "full_name": f"ZZ Move {tag}", "center": smoke, "enabled": 0})
print(f"\n{ok} checks passed")
