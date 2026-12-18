"""What the smoke tests share: the accounts, a small API client and the checks.

Every script takes the site's address and a file of accounts, one person per role (see
tests/accounts.example.json). Passwords stay in that file, so they never appear in a command line.
"""

import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

if len(sys.argv) != 3:
	raise SystemExit(f"Usage: python3 {sys.argv[0]} <site address> <accounts.json>")
BASE = sys.argv[1]
with open(sys.argv[2]) as f:
	ACCOUNTS = json.load(f)


class Client:
	def __init__(self, user, pw):
		self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
		self.user = user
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
		if os.environ.get("SITE_HOST"):  # talk to one site of a multi-site bench directly
			headers["Host"] = os.environ["SITE_HOST"]
		if verb == "GET" and data:
			url += "?" + urllib.parse.urlencode(data)
		elif data is not None:
			body = urllib.parse.urlencode(data).encode() if form else json.dumps(data).encode()
			headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
			if getattr(self, "csrf", None):
				headers["X-Frappe-CSRF-Token"] = self.csrf
			headers.update(getattr(self, "extra", {}))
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


def sign_in(role):
	account = ACCOUNTS[role]
	return Client(account["email"], account["password"])


passed = 0


def check(label, cond):
	global passed
	print(("PASS " if cond else "FAIL ") + label)
	if not cond:
		raise SystemExit(1)
	passed += 1


def fails(label, fn, text):
	try:
		fn()
	except AssertionError as e:
		check(f"{label} -> {e}", text.lower() in str(e).lower())
		return
	check(label + " (expected an error)", False)


def finish():
	print(f"\n{passed} checks passed")
