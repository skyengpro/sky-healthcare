"""Smoke test of the network admin space against a running site.

Usage: python3 tests/network_smoke.py http://localhost:8088 <accounts.json>
Uses the network and nurse accounts, and the center "ZZ Smoke Center" (created once, then reused). Creates
the user "zz.move.<random>@healthcenter.local". A center is never deleted, so both stay on the site.
"""

import uuid

from smoke import Client, check, fails, finish, sign_in

PASSWORD = "Tmp-Passw0rd!x9"

tag = uuid.uuid4().hex[:5]
net, nurse = sign_in("network"), sign_in("nurse")

# ---- the admin space holds no center data
boot = net.get("boot")
check("the network admin opens the admin space", boot["space"] == "network" and "options" not in boot)
check(
	"the roles the admin can give are listed",
	boot["roles"] == ["Clinic Doctor", "Clinic Nurse", "Clinic Stock Manager", "Clinic Admin"],
)
for method in ("medicines", "requests", "health.patients"):
	fails(f"the network admin cannot read {method}", lambda m=method: net.get(m), "403")
for method, data in (("network.staff", None), ("network.health_centers", None), ("network.patients", None)):
	fails(
		f"center staff cannot call {method}",
		lambda m=method, d=data: nurse.get(m, d),
		"do not have permission",
	)

home = nurse.get("boot")["center"]["name"]
centers = net.get("network.health_centers")
check("the nurse's center is listed", home in [c["name"] for c in centers])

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
		"roles": ["Clinic Nurse", "Clinic Admin"],
		"password": PASSWORD,
	},
)
row = next(r for r in net.get("network.staff", {"center": home}) if r["name"] == email)
check(
	"a person can hold several roles",
	row["roles"] == ["Clinic Nurse", "Clinic Admin"] and made["center"] == home,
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
	lambda: net.post("network.save_staff", {"email": net.user, "full_name": "X", "center": home}),
	"cannot also work in a center",
)

patient = nurse.post("health.save_patient", {"first_name": f"ZZ Iso {tag}", "sex": "Female"})["name"]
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
	"the transfer is recorded", moved["moved"] is True and moved["roles"] == ["Clinic Nurse", "Clinic Admin"]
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
	bed not in [b["name"] for w in nurse.get("inpatient.free_beds") for b in w["beds"]],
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
finish()
