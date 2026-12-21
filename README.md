<p align="center"><img src="docs/logo.png" alt="Healthcare Management" width="420"></p>

# Sky Healthcare

SkyEngPro healthcare extensions for Frappe, ERPNext and Frappe Health (version 16).

The app ships **Healthcare Management**: medicine stock and patient care for one or several health centers, as an
installable web app (PWA) at `/sky-healthcare`. ERPNext Stock and Frappe Health keep the records underneath. Each
center sees only its own stock, patients and requests. English and French, works offline for stock and care work.

| | |
|---|---|
| **Dashboard** | stock figures, 14-day activity, low stock, expiring batches, patients in hospital with their bed, last discharges, recent consultations and treatments |
| **Medicines / consumables** | one list with search and filters, for all, medicines only or consumables only; add a medicine or a consumable with its first stock; **Add stock** asks for the kind, then proposes the names of that kind |
| **Medicine page** | stock, minimum, nearest expiry, batches (oldest first), full history |
| **Give out stock** | for damaged or expired stock and authorized adjustments: a stock manager asks, a clinic administrator approves, and only then the stock goes down, earliest valid batch first |
| **Medical requests** | two lists. *To order*: anyone in the center asks for medicines and consumables and can change the request until it is approved or rejected; low stock creates requests automatically. *Stock out* (stock managers and clinic administrators): the requests to give stock out, who asked and who decided |
| **Patients** | register patients; the patient file gathers timeline, consultations, treatments, prescriptions, laboratory tests and vital signs, with a Hospital tab for the stays |
| **Consultations** | started from a patient file: symptoms, vital signs, observations, diagnosis, prescription, laboratory tests, treatments to do |
| **Treatments** | recorded from a patient file; the medicines the treatment uses leave the stock; a planned one can be cancelled, a done one cannot (the patient received it) |
| **Treatment types** | the cares you give and the medicines and consumables each one uses |
| **Laboratory tests** | the list a doctor chooses from in a consultation, shared by every center: the clinic administrator adds, renames, prices and deletes the tests; doctors never see the price |
| **Reports** | movements, expiry, stock levels, stock out requests; download for Excel, print |
| **Hospital stays** | the **Hospital** tab of the patient file: admit to a free bed after a finished consultation, discharge (the bed becomes free), and for each stay its dates, ward and bed, and day by day the consultations, treatments, prescriptions, laboratory tests and vital signs |
| **Admin space** (network administrator) | health centers (each with its own store), their wards and beds, the staff (roles, passwords, transfers between centers with their history), and the list of all patients by center |

## How it fits together

```
PWA (Vue 3 + frappe-ui)  ->  sky_healthcare.api / .health (Python, in the site)  ->  ERPNext Stock + Frappe Health
/sky-healthcare                    checks the user's role, one call per action
```

- **Roles:** a person works in one health center with one or more of these roles, and the roles add up:
  - `Clinic Doctor`: patients and their care; writes consultations and edits the patients assigned to them.
  - `Clinic Nurse`: patients and their care; registers patients, records vital signs and treatments.
  - `Clinic Stock Manager`: receives stock and asks to give it out. Sees no patient.
  - `Clinic Admin`: approves requests, never their own; manages the medicine list. Sees patient names only to
    choose a patient's doctor.

  `Health Network Admin` uses the admin space only: it sees the list of every center's patients (name, center,
  registration date), never their details or files, the stock or the requests. None needs the ERPNext desk. What each role may do is one
  table in `sky_healthcare/rbac.py`. The API checks it, then does the work on the user's behalf, and every record
  keeps the real user. Full list: [docs/default_install_configuration.md](docs/default_install_configuration.md#roles).
- **Centers:** a `Health Center` has its own warehouse, beds and staff. Every record is stamped with the center
  it was made in, and every call reads and writes the user's own center only. The medicine catalogue and the
  treatment types are shared. See [docs/default_install_configuration.md](docs/default_install_configuration.md#health-centers).
- **Stock side (ERPNext):** Item (medicine), Batch (lot and expiry), Warehouse "Medical Store", Stock Entry,
  Material Request (the app's "medical request"), Stock Ledger.
- **Care side (Frappe Health):** each medicine is also a Medication linked to its Item (a consumable is not, so it is never prescribed); patients are
  Patients; treatment types are Clinical Procedure Templates; treatments are Clinical Procedures;
  consultations are Patient Encounters; prescriptions are Medication Requests; treatments and laboratory tests asked in a
  consultation are Service Requests (a test is a Lab Test Template); hospital stays are Inpatient Records; wards and beds are Healthcare
  Service Units. Every doctor and nurse created in the app also gets a Healthcare Practitioner.
- **One rule joins both:** medicine only leaves the stock for a reason, and a patient only receives
  medicine through a treatment. A finished consultation is locked. A prescription does not move stock.

## Layout of this repository

```
sky_healthcare/                  the Frappe app (Python package)
  api.py                         stock API used by the app
  rbac.py                        what each role may do, in one table
  health.py                      patients, treatments, consultations (Frappe Health)
  lab.py                         laboratory tests asked in a consultation
  inpatient.py                   hospital stays: admit to a free bed, discharge
  centers.py                     the user's health center, stamping and checking records by center
  network.py                     admin space API: centers, staff, patient list, wards and beds
  wards.py                       wards and beds of a center (Healthcare Service Units)
  notify.py                      alerts to the staff of one center (new requests, expiring batches)
  sky_healthcare/doctype/        Health Center, Health Center Assignment
  hooks.py                       install hooks, /sky-healthcare route, roles
  setup/install.py               roles, custom fields, notifications, warehouse, medication sync
  service_worker.py              serves the service worker at /sky-healthcare/sw.js
  www/sky-healthcare.html              the app page (generated by the build, not in git)
  public/frontend/               compiled app (generated by the build, not in git)
  public/images/                 logo
frontend/                        Vue 3 + frappe-ui source of the app (edit here)
sky_healthcare/tests/            server tests, run with bench run-tests
tests/                           API and browser tests, run against a live site
docs/                            default install configuration, requirements, logo files
```

The compiled app is **not** in git. `package.json` at the root makes bench build it: installing the app's
node packages (`bench setup requirements --node`) runs `npm ci` in `frontend/`, and `bench build` runs
`npm run build`. The server therefore needs **Node 20 or newer** (the CI uses 24).

## Requirements

- Python 3.14 and the app versions below. These are the versions the app is tested with; install these
  exact tags so every site runs the same code.

  | App | Version (git tag) | Commit |
  |---|---|---|
  | Frappe Framework (`frappe`) | `v16.60.2` | `2df0425571` |
  | ERPNext (`erpnext`) | `v16.60.0` | `886ab6ae18` |
  | Frappe Health (`healthcare`) | `v16.8.0` | `b243ec7445` |

  Frappe 16.60 needs the system packages `libgl1` and `libglib2.0-0`. After moving a bench to new
  versions, run `bench --site <site> migrate` on each of its sites. All sites share the code, so a site
  left unmigrated fails, for example at login.
- ERPNext and Healthcare must be on the bench. Installing this app also installs them on the site if they are missing.
- A company must exist (ERPNext setup wizard done) when the app is installed. Otherwise create the store
  afterwards:

  ```bash
  bench --site <site> execute sky_healthcare.setup.install.create_warehouse
  ```

- Perpetual inventory stays on. The install gives the company the stock accounts it needs when they
  are empty (on a SYSCOHADA chart: `336 - Médicaments et consommables médicaux` and `6033`), so stock
  works without accounting setup. See [docs/default_install_configuration.md](docs/default_install_configuration.md#stock-accounts).

## Install on a site

```bash
bench init frappe-bench --frappe-branch v16.60.2 --python python3.14
cd frappe-bench
bench get-app erpnext --branch v16.60.0
bench get-app healthcare --branch v16.8.0
bench get-app https://github.com/skyengpro/sky-healthcare --branch <branch>
bench new-site <site> --admin-password <password>
bench --site <site> install-app erpnext healthcare sky_healthcare
```

Node packages are installed by `bench get-app` (or `bench setup requirements --node`). If the screens are missing at `/sky-healthcare`, build them:
`bench build --app sky_healthcare`. Run the setup wizard in the browser once before using the app. Then open `https://<site>/sky-healthcare`.

What the install configures, and what each migration overwrites, is listed in
[docs/default_install_configuration.md](docs/default_install_configuration.md).

The first migration creates one health center named after the company and puts the existing app users in it.
Create a network administrator from the desk (**User**, role `Health Network Admin`, no other role). They
sign in at `/sky-healthcare`, add the other centers (region, town and responsible are required) and their wards and beds, and create the staff of each center.

On Frappe Cloud / Press: add this repository under the bench's **Apps** next to ERPNext and Healthcare,
deploy, then install the app on the site.

## Set up a site in one command

After installing the apps, one command does every setup step: the ERPNext setup wizard (company,
country, currency), roles, custom fields, medicine and consumable categories, units, dosage forms, dosages and
durations, notifications, the Medical Store, local date format, no public sign-up, the users (each also
gets a doctor profile), and optionally a starting list of medicines with their stock and the treatment
types.

1. Copy `sky_healthcare/setup/site-setup.example.json`, and fill in the company, the users, and
   optionally more health centers, the medicines and the treatment types. A user's `role` is `doctor`, `nurse`,
   `stock` (stock manager), `admin` (clinic administrator), a list of these such as `["nurse", "stock"]`, or
   `network` (network administrator, always alone). `staff`, from older files, still means nurse and stock
   manager. `center` names the center the person works in (the first center when left out). Medicines and their stock go to the first center.
   A center is `{name, region, town, responsible}`; given only as a name, its details are filled in later.
   An entry of `medicines` with `"kind": "consumable"` is a consumable.
2. Run it (the path may be relative to the bench folder):

   ```bash
   bench --site <site> execute sky_healthcare.setup.site.setup --kwargs "{'config': 'site-setup.json'}"
   ```

3. It prints what it did and the password of every new user (shown once). Send each person the link
   `https://<site>/sky-healthcare` and their login.

It is safe to run again: existing users, medicines and treatment types are kept, never duplicated or
changed. Without `--kwargs` it only does the steps that need no choices (the setup wizard must then be
done already).

## Develop

```bash
cd frontend
npm ci
npm run dev       # http://localhost:8090/sky-healthcare, API proxied to SITE_URL (default http://localhost:8088)
npm run build     # writes sky_healthcare/public/frontend and sky_healthcare/www/sky-healthcare.html (not committed)
npm run icons     # re-renders the PWA icons from public/logo-mark.svg
```

Translations: English is in the code, French in `frontend/src/fr.js`.

Code style: `pre-commit install` in the repository. Python is checked with ruff (tabs, 110 columns).

## Android app (APK)

An APK that opens the PWA in Chrome (Trusted Web Activity, built with Bubblewrap) shows an address bar until the
site confirms the app is its own, in `/.well-known/assetlinks.json`. The site serves that file once its config
names the app and the SHA-256 fingerprint of its signing key:

```json
"android_apps": [{"package_name": "com.example.healthcare", "sha256_cert_fingerprints": ["AA:BB:..."]}]
```

The fingerprint is public. The signing key and its passwords are not: never commit them.

## Working offline

The app keeps working with no connection and syncs by itself when the connection returns. Full guide: [docs/offline.md](docs/offline.md).

- **Everything shows at once:** each action is saved on the device and shown as already done, before it is sent. Stock numbers and
  histories move, new patients, medicines, consultations and treatments appear in the lists and files, tagged "Waiting to be sent".
- **Sent in order, once:** changes are sent when the connection returns. Every change carries a `client_id`, so a change sent twice
  is done once. A record made offline gets a temporary `local:` id that is replaced by the real one.
- **Clear status:** a bar tells the person they are offline (with the age of the data shown), is sending, sent everything, could not
  send something, or needs to sign in again. A pill in the top bar lists the waiting changes, with Try again and Discard.
- **Errors:** a change the server refuses is kept with the reason. A busy server (5xx) is retried with a growing delay before it is
  reported.
- **Caching:** the app, logo and fonts (service worker) and the data used most (IndexedDB, filled in the background after sign-in).
  On a slow connection the copy on the device is shown after 2.5 s and refreshed when the answer arrives.
- **Needs a connection:** changing a password, approving or rejecting requests, changing, withdrawing or cancelling a stock
  out request (asking for one works offline), deleting a medicine or a category, admitting and discharging a patient, and everything
  in the admin space.
- **Build note:** after `npm run build`, restart the backend (or run `bench clear-website-cache`) so the page that points to the new
  files is served.

## Tests

Server tests run inside a site transaction:

```bash
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app sky_healthcare
```

The other tests run against a live site with the app installed. They need one person per role, all in the same center
except the network administrator. Copy `tests/accounts.example.json` to `tests/accounts.json` (git ignores it) and fill
in the emails and passwords:

| Account | Roles |
|---|---|
| `doctor`, `nurse`, `stock`, `admin` | one role each: `Clinic Doctor`, `Clinic Nurse`, `Clinic Stock Manager`, `Clinic Admin` |
| `network` | `Health Network Admin` |
| `all_round` | `Clinic Doctor`, `Clinic Nurse` and `Clinic Stock Manager`: one device then queues every kind of change (offline tests) |

Their language must be English. The tests create their own data (names start with `ZZ`, `E2E`, `Care` or `Offline`) and
leave it in place, so use a development site. To reach one site of a multi-site bench by IP, set `SITE_HOST=<site>` for
the Python tests. Run them one after the other: Frappe refuses one of two logins of the same person in the same second.

```bash
# API: stock in, asking for a stock out and deciding it, earliest expiry first, refusals, duplicate protection, requests
python3 tests/api_smoke.py <site-url> tests/accounts.json

# Frappe Health: patients, treatments and their stock, cancelling, doctors, consultations, hospital stay
# (the network admin creates a doctor and the ward "ZZ Smoke Ward" with a free bed)
python3 tests/health_smoke.py <site-url> tests/accounts.json

# Admin space: centers, roles, transfer and its history, isolation after a transfer, wards and beds,
# closing a center (uses the center "ZZ Smoke Center", created once)
python3 tests/network_smoke.py <site-url> tests/accounts.json
```

The browser tests need `puppeteer-core` and a Chrome it supports (`CHROME=/path` when it is not `/usr/bin/google-chrome`):

```bash
# Each role's journey: stock manager, clinic admin, doctor, nurse, network admin; PWA install, a stock out asked for
# offline and approved later, phone and French
node tests/e2e.mjs <site-url> tests/accounts.json [screenshot-dir]

# Care flow through the UI: medicine, patient, treatment type, treatments, cancel, consultation, dashboard
node tests/care_e2e.mjs <site-url> tests/accounts.json [screenshot-dir]

# Offline use, then its edge cases (in this order: the second uses patients of the first)
node tests/offline_e2e.mjs <site-url> tests/accounts.json
node tests/offline_review_e2e.mjs <site-url> tests/accounts.json

cd frontend && npm run test:offline      # unit tests of what the screens show while changes wait (no browser)
```

`tests/offline_e2e.mjs` cuts the network and uses the app: patient, consultation, treatment, medicine and stock offline, still there
after a reload, sent once on reconnecting; then a change the server refuses, a server error that is retried, and a slow connection.

## License

MIT
