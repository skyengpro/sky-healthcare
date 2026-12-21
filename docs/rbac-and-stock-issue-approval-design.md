# Role-based access and stock issue approval: analysis and design

| | |
|---|---|
| Status | Phases 1 to 7 are built. Phases 6 and 7 must be deployed together. In Phase 8 the tests and documents are done; the rollout on each site remains |
| Date | 2026-12-18 |
| Branch | `docs/rbac-stock-approval-design`, from `upstream/develop` (`c098f39`) |
| Builds on | `feat/multi-center` (health centers, network admin space, staff transfers), which must be merged first |
| Versions checked | Frappe `v16.60.2`, ERPNext `v16.60.0`, Frappe Health `v16.8.0`, the versions in the README |

This document covers two requirements:

1. Role-based access control (RBAC): each person works within the roles they hold. Doctors, nurses and non-clinical staff are told apart. Only doctors and nurses see patients' personal information, and only doctors edit it.
2. Approval of outgoing medicine stock: an issue is approved by an authorized person before the medicines leave the store, and the stock changes only after approval.

The work is split into nine phases (0 to 8). Each phase has its own analysis, the options considered with their trade-offs, the chosen design, and a test that says when it is done. The decisions taken with the product owner on 2026-12-18 are listed first, because every phase depends on them.

## Decisions taken

| # | Question | Decision |
|---|---|---|
| D1 | Does a Clinic Admin without a clinical role see patient files? | No. They see counts only (patients, treatments, admissions). A manager who is also a clinician gets the Doctor or Nurse role as well |
| D2 | Which outgoing movements need approval? | "Give out stock" (damaged, expired, other adjustment). Medicines used in a treatment leave at once |
| D3 | Who approves an issue? | The Clinic Admin of that center, never for their own request |
| D4 | Who ticks the roles of a person? | The Health Network Admin only, as today |
| D5 | May a nurse register a patient? | Yes, create only. Later edits to the patient need a doctor |
| D6 | What happens to today's `Clinic Staff` users? | They get Nurse and Stock Manager automatically on deploy. The network admin then reviews them |
| D7 | Who edits the shared medicine catalogue? | Stock Manager or Clinic Admin of any center adds and edits; only a Clinic Admin deletes. Treatment types: Doctor and Clinic Admin |
| D8 | Staff transfers | A person can be moved from one center to another by the network admin (built on `feat/multi-center`). The design must hold across a transfer |
| D9 | Q1: do nurses record treatments, admit and discharge? | Yes |
| D10 | Q2: a center with one Clinic Admin | A Clinic Admin never records stock: no deliveries, no give-out, no issue requests. A Clinic Admin decides the medical requests of others. A medical request made by a Clinic Admin is decided by a Doctor or a Stock Manager of the center. Nobody decides their own request |
| D11 | Q3: which patients does a doctor see and edit? | Every patient of the center. Each patient has an assigned doctor, and only that doctor edits the patient. The Clinic Admin or the assigned doctor changes the assignment. Any doctor of the center may write a consultation |
| D12 | Q4: System Manager and patient files | Only in the Desk. In the app a System Manager has no center capability |
| D13 | Q5: issues that need no approval | None. Every give-out waits for approval |
| D14 | Q6: what is personal information | Name, date of birth, phone, address, allergies, medical history, and every clinical record |
| D15 | What does the Health Network Admin see of patients? (2026-12-18, after the browser tests) | The list only: name, center and day of registration, to know who is registered where. No phone, date of birth, sex or file, and no search by phone. Every patient endpoint answers 403 |
| D16 | The Clinic Admin and patient names (D1 and D11) | The "Patient doctors" page shows the name of each patient of the center and their assigned doctor, nothing else, so the Clinic Admin can choose a doctor (D11). It is the one exception to D1 |
| D17 | Purchase request made by a Clinic Admin (D10) | Decided by a Doctor, a Stock Manager or another Clinic Admin of the center, never by the person who asked |
| D18 | Cancelling a treatment | Only a planned one. A done treatment was received by the patient and used its medicines: it is never cancelled, so nothing goes back to the stock |
| D19 | Laboratory tests | Only the Clinic Admin adds, renames, prices and deletes them (shared by every center). The price is Frappe Health's own rate on the Lab Test Template, kept in the default selling price list; no price means not billed. Doctors pick from the list and never see the price; a name that is not in the list is refused |

## 1. What the system does today

This section describes `feat/multi-center` as of 2026-12-18.

### Roles

`sky_healthcare/setup/install.py` creates three roles, all with `desk_access = 0` and no document permissions (DocPerm):

| Role | Today |
|---|---|
| `Clinic Staff` | Everything in a center: patients, consultations, treatments, stays, medicines, stock in and out, requests, reports |
| `Clinic Admin` | Same, plus approving or rejecting purchase requests and deleting categories |
| `Health Network Admin` | The admin space only: centers, wards and beds, staff. Never patients or stock |

The staff screen of the admin space (`frontend/src/components/admin/StaffSheet.vue`) already shows one checkbox per role. The list comes from `network.ASSIGNABLE_ROLES`, sent to the browser in `boot().roles`. A person may hold several roles. The ticking part of the requirement therefore exists; what is missing is the meaning of each role.

### How a call is checked

Every call goes through the app API (`api.py`, `health.py`, `inpatient.py`, `network.py`). There are two kinds of checks:

- `_require_staff()` and `_require_admin()` (in `api.py`) test the role, then `centers.current()` gives the caller's center. `centers.check(doctype, name)` answers "not found" for a record of another center.
- `_writes(admin=..., network=...)` does the same check, then runs the write as `Administrator` (`_as_system`). Before switching user it saves the caller's roles in `frappe.flags.sky_healthcare_roles`, so `_roles()` still answers for the real person. `record_real_user` puts the real user back as owner and last editor of every document.

Two consequences shape the whole design:

- Frappe's own permission system (DocPerm, User Permission, permlevel, field masking, Workflow role checks) does not protect the app's data. Inside `_as_system` the session user is Administrator, and the read endpoints use `frappe.db.sql` and `frappe.db.get_value`, which do not apply permissions. RBAC must therefore be enforced in the app's code, at the same place as the center check.
- Any role check made inside an elevated call must use `_roles()`. `frappe.get_roles()` there returns Administrator's roles, which means every role.

### Stock out today

| Path | Function | What leaves | Patient |
|---|---|---|---|
| Give out stock | `api.give_out` | Damaged, expired, other adjustment. A submitted Material Issue Stock Entry, batches chosen at once (earliest expiry first) | None. `recipient` is free text |
| Treatment | `health._complete` (from `record_procedure`, `complete_procedure`) | The medicines of the treatment, as a Material Issue Stock Entry with reason "Used in a procedure" | Yes. `custom_recipient` holds the patient's name |
| Cancel a treatment | `health.cancel_procedure` | Nothing: only a planned treatment is cancelled. A done one is refused, the patient has received it (D18) | Yes |

Purchase requests ("medical requests") already have an approval: a Material Request of type `Purchase` stays a draft while pending, `decide_request` submits it on approval or sets `custom_rejected` on rejection. Only `Clinic Admin` may decide.

### Staff transfers (D8)

`network.save_staff` receives the center and the roles in one form. `centers.assign` closes the open `Health Center Assignment`, opens a new one and changes `User.custom_health_center`. Records keep the center they were made in. Roles are not touched by a transfer.

### Gaps found

These are found in the current code and are relevant to the two requirements:

1. Every center user can read and edit every patient. There is no difference between clinical and non-clinical staff.
2. Patient names reach screens that are not about patients. The stock movements report (`api._movements`) returns `custom_recipient`, which for a treatment is the patient's name. The medicine page, the reports and the dashboard ("recent consultations and treatments") show the same. Restricting the patient screens alone would leave this open.
3. Every app user gets a Healthcare Practitioner (`health.sync_practitioner`), including people who only handle stock.
4. The offline copy (`frontend/src/offline/prefetch.js`) keeps the files of the 40 latest patients on every device that signs in, whatever the person's job.
5. Frappe roles are global to the user, so a person moved from center A to center B keeps their roles. A Clinic Admin moved to B is an administrator of B from that moment, without anyone deciding it.
6. A change made offline in center A and sent after a transfer to center B is recorded in B. The server takes the center at send time (`centers.current()`), not at the time of the change. This exists today and gets worse with approvals, because a stock issue would land in the wrong store.
7. `give_out` moves stock immediately; nothing waits for anyone.

## 2. What Frappe, ERPNext and Frappe Health offer

The source code on the bench was checked for each of these.

| Feature | Where | Can we use it? |
|---|---|---|
| Roles with `desk_access` | Frappe `Role` | Yes, as today. New roles get `desk_access = 0` and no DocPerm |
| Role Profile, User Role Profile | Frappe core | Not needed. Roles are ticked one by one, and profiles add a second place where roles come from |
| Field masking (`mask` on DocField and DocPerm) | Frappe v16 | Not for the app. It acts in Frappe's own read paths (desk, REST, `get_doc` with permissions), not in our `frappe.db` reads under Administrator. Masking must be done in our serializers |
| Workflow (`allowed` role, `allow_self_approval`, conditions) | `frappe/model/workflow.py` | No, see Phase 6. `get_transitions` reads `frappe.get_roles()`, and `has_approval_access` always lets Administrator through, so both checks pass for anyone inside `_as_system` |
| Material Request type `Material Issue` | ERPNext | Yes. It exists, and `make_stock_entry` turns it into a Material Issue Stock Entry. Stock Entry Detail has `material_request` and `material_request_item`, so ERPNext marks the request `Issued` |
| Stock Reservation Entry | ERPNext | No. Its `voucher_type` is Sales Order, Work Order, Subcontracting Inward Order, Production Plan or Subcontracting Order, not Material Request |
| Healthcare roles `Physician`, `Nursing User` | Frappe Health `setup.py`, `patient.json` | Do not reuse them, see Phase 1 |
| ERPNext role `Stock Manager` | ERPNext | Do not reuse the name, see Phase 1 |
| Healthcare Practitioner `status` (Active, Disabled) | Frappe Health | Yes, to retire profiles of non-clinical staff |
| Change history of User (`track_changes = 1`) | Frappe core | Yes. A change to the `roles` table is kept in `Version`, and `record_real_user` names the real person |

## 3. Roles and capabilities

This is the target of Phases 1 to 3. A capability is one thing a person may do. Roles add up: a person with Nurse and Stock Manager has both columns.

| Capability | Doctor | Nurse | Stock Manager | Clinic Admin | Network Admin |
|---|:-:|:-:|:-:|:-:|:-:|
| `patient.read`: list, file, consultations, treatments, vitals, stays, names in stock history | ✓ | ✓ | | | |
| `patient.create` | ✓ | ✓ | | | |
| `patient.edit`: identity, phone, allergies, medical history, assigned doctor only (D11) | ✓ | | | | |
| `patient.assign`: change the assigned doctor (a doctor only for their own patients). Shows patient names and doctors, nothing else (D16) | ✓ | | | ✓ | |
| `consultation.write`: diagnosis, prescription, treatments asked | ✓ | | | | |
| `vitals.write` | ✓ | ✓ | | | |
| `treatment.record`: record, finish (moves stock), cancel a planned one (D18) | ✓ | ✓ | | | |
| `stay.manage`: admit, discharge | ✓ | ✓ | | | |
| `care.counts`: totals without names on the dashboard | ✓ | ✓ | | ✓ | |
| `stock.read`: medicines, batches, quantities, movements without patient names | ✓ | ✓ | ✓ | ✓ | |
| `stock.receive` (D10) | | | ✓ | | |
| `catalogue.edit`: add and edit medicines and categories (all centers) | | | ✓ | ✓ | |
| `catalogue.delete` | | | | ✓ | |
| `treatment_type.edit` (all centers) | ✓ | | | ✓ | |
| `lab_test.edit`: add, rename, price, delete laboratory tests, read their prices (all centers, D19) | | | | ✓ | |
| `issue.request`: ask to give out stock (D10) | | | ✓ | | |
| `issue.approve`: approve or reject, never one's own (D3) | | | | ✓ | |
| `purchase.request`: ask for medicines to be ordered | ✓ | ✓ | ✓ | ✓ | |
| `purchase.decide`: never one's own, including another Clinic Admin's request (D10, D17) | | | | ✓ | |
| `purchase.decide_admin_request`: a request made by a Clinic Admin | ✓ | | ✓ | | |
| `network.*`: centers, wards, beds, staff and their roles (D4), and the list of patients by center without their data (D15) | | | | | ✓ |

The table is written in code in `sky_healthcare/rbac.py`, and `tests/test_rbac.py` checks it against the decisions above.

## Phase 0. Preconditions

Goal: start from code that will not move under us.

- Merge `feat/multi-center` into `develop`. RBAC changes the same functions (`_require_staff`, `save_staff`, `boot`), and two branches changing them in parallel would conflict.
- Answer the open questions at the end of this document, or accept the defaults written there.
- Agree on role names (Phase 1) before any migration runs, since a role name is stored in every `Has Role` row.

Done when `develop` contains the multi-center work and the open questions have answers.

## Phase 1. Role model and capability map

Goal: the new roles exist, each capability is written in one place, existing users keep working. Behaviour does not change yet.

### Analysis

The roles must not give access to the Desk or to `/api/resource`, because both bypass center isolation (`default_install_configuration.md`: "Desk users with ERPNext or Healthcare roles are not restricted by center"). Frappe Health's `Physician` and `Nursing User` have read and write DocPerm on `Patient` (checked in `patient.json`). ERPNext's `Stock Manager` has DocPerm on `Stock Entry` and the other stock documents.

### Options

| Option | For | Against |
|---|---|---|
| A. Reuse `Physician`, `Nursing User`, `Stock Manager` | Desk screens of Frappe Health and ERPNext work for those people. No new roles | Opens the Desk and REST to patient and stock data of every center. Breaks the "no data mixing" rule. A Frappe Health or ERPNext update can change what these roles allow |
| B. Own roles `Clinic Doctor`, `Clinic Nurse`, `Clinic Stock Manager`, no DocPerm, no desk | Same safety as today's roles. We control what each one means | The Desk stays closed to them (already the case today) |

Chosen: B. The names carry the `Clinic` prefix so they never collide with ERPNext or Frappe Health roles.

| Role name | Label in the app |
|---|---|
| `Clinic Doctor` | Doctor |
| `Clinic Nurse` | Nurse |
| `Clinic Stock Manager` | Stock manager |
| `Clinic Admin` | Clinic administrator (unchanged) |
| `Health Network Admin` | Network administrator (unchanged) |

### Capability map

A new module `sky_healthcare/rbac.py` holds the table of section 3 as data:

```python
CAPABILITIES = {
	"patient.read": frozenset({DOCTOR, NURSE}),
	"patient.edit": frozenset({DOCTOR}),
	...
}
```

with `can(cap)` (reads `api._roles()`) and `require(cap)` (raises `frappe.PermissionError`). Keeping the table as data, not as `if` statements spread through the code, gives one place to read during a review and one place to test.

`System Manager` holds no center capability in the app (D12). It keeps the admin space (`network.manage`) and the Desk.

### Migration (D6)

A patch, run once:

1. Create the three roles (in `create_roles`, which already runs at each migration).
2. Give every user with `Clinic Staff` the roles `Clinic Nurse` and `Clinic Stock Manager`. `Clinic Staff` is kept for now; Phase 2 removes it.
3. Log the list of users changed, so the network admin can review it.

`Clinic Admin` users get nothing new. Under D1 they lose patient access in Phase 2. A clinic manager who treats patients must be given Doctor or Nurse before Phase 2 ships, so the review list includes every `Clinic Admin`.

Done when the roles exist after migrate, every `Clinic Staff` user also holds Nurse and Stock Manager, and no screen behaves differently.

## Phase 2. Enforcing capabilities on the server

Goal: every API call checks a capability. A refused call returns `PermissionError` (HTTP 403).

### Analysis

There are about 60 whitelisted functions across `api.py`, `health.py`, `inpatient.py` and `network.py`. Each one calls `_require_staff()` or `_require_admin()` or goes through `_writes`. Forgetting one function in the change would leave a hole that no screen shows.

### Options

| Option | For | Against |
|---|---|---|
| A. Replace each `_require_staff()` with `rbac.require("...")` by hand | Small change per function | Nothing stops a new function from skipping the check |
| B. A decorator `@needs("patient.read")`, and `_writes(cap="...")` for writes, plus a test that lists every whitelisted function of the app and fails if one has no capability | A missing check fails CI. The capability is visible at the top of each function | One more decorator per function |

Chosen: B. `boot` (guest allowed) and `ping` are listed in the test as the only exceptions.

Rules for the change:

- `@needs` runs the center check too (`centers.current()`), so a capability never applies outside the person's own center.
- Inside an elevated call, checks use `_roles()`, never `frappe.get_roles()`.
- A function that serves several roles filters its answer rather than refusing. `dashboard()` returns stock figures to everyone with `stock.read`, care counts to `care.counts`, and the "recent consultations" list only to `patient.read`.
- `save_patient` splits: a call without `name` needs `patient.create`, a call with `name` needs `patient.edit` (D5).
- `request_stock` and `_can_edit_request` keep the owner rule (the person who asked may change a pending request) on top of the capability.
- At the end of this phase the patch removes `Clinic Staff` from every user and from `APP_ROLES`. Every check now uses the new roles.

Done when the matrix test passes: for each role alone, each endpoint is called once and answers either data or 403 exactly as in section 3.

## Phase 3. Patient data outside the patient screens

Goal: a person without `patient.read` never sees a patient's name or details, including in stock screens, notifications and the device copy.

### Places where patient data leaks today

| Place | What leaks | Change |
|---|---|---|
| `api._movements` (movements report, medicine history, dashboard "recent") | `custom_recipient` = patient name for treatments | Emptied when the caller lacks `patient.read`, also on old rows with the reason "Dispensed to a patient". The reason "Used in a procedure" already says what the stock was for |
| `api.dashboard` | Recent consultations and treatments | Only with `patient.read`. Others get counts if they hold `care.counts` |
| `health.care_summary` and notifications | Names in titles | Filter by capability when listing, the same way |
| Excel export and print of reports | Same rows as the report | Built from the same filtered rows, so nothing to add if the report is filtered |
| Healthcare Practitioner for every user | A practitioner profile for stock-only staff | `sync_practitioner` creates or keeps one only for Doctor or Nurse. Others are set to `Disabled`, not deleted, because past records link to them. A practitioner whose user never worked in a center (Desk only) is left alone |

Masking is done in `_movements` when rows are built, the one place stock rows carry a patient. Frappe's own field masking does not help here, as section 2 explains.

The give-out "Note" is free text typed by the Stock Manager. It is not masked, so the screen should keep asking for a note, not a patient.

### Vital signs taken by nurses

Nurses hold `vitals.write`, but vital signs were saved only inside a consultation, which only doctors write. `health.save_vitals` records a reading outside a consultation. It is submitted at once, carries the center and a `custom_client_id` so a resent offline change is saved once, and accepts only numbers above 0. `health.cancel_vitals` takes back a reading entered by mistake. Only the person who recorded it or a doctor can do that, and a reading taken in a consultation changes only with its consultation.

Done when a test user holding only Stock Manager reads every stock endpoint and no patient name or id appears in any answer.

## Phase 4. Assigning roles from the admin space

Goal: the network admin ticks Doctor, Nurse, Stock Manager or Clinic Admin for each person (D4), and the change is traced.

### Analysis

The checkbox screen exists (`StaffSheet.vue`). `network.ASSIGNABLE_ROLES` is the list it shows and the list `save_staff` accepts. Most of this phase is data, not new code.

Changes:

- `ASSIGNABLE_ROLES = (Clinic Doctor, Clinic Nurse, Clinic Stock Manager, Clinic Admin)`. `admin.js` gets a label and a one-line explanation for each, in English and French.
- At least one role is required (already enforced by `_role_list`). `Health Network Admin` still cannot be combined with a center role (already enforced).
- A user who has roles outside the app can only be changed by a System Manager (already enforced).
- Trace: `User` has `track_changes = 1`, so every role change is kept in `Version`, with the network admin as the real author through `record_real_user`. The staff history screen (`staff_history`) adds these changes next to the center moves. `save_staff` writes only the roles that change, so the trace shows those alone. No new DocType is needed.

### Transfers (D8)

Roles are global, so they follow a person to another center (gap 5). Options:

| Option | For | Against |
|---|---|---|
| A. Keep roles on transfer | No extra step | A Clinic Admin moved to another center becomes its administrator without anyone deciding it |
| B. Clear all roles on transfer, admin ticks again | Nothing carries over by accident | Extra work for every move, and a person can be left without roles |
| C. Transfer and roles in one form (already the case in `save_staff`). The form shows the current roles ticked, and moving a `Clinic Admin` requires confirming that role again | A deliberate choice for the one role that grants authority. Clinical roles, which follow the person's profession, carry over | A small change in the form and in `save_staff` |

Chosen: C. `save_staff` refuses the move of a `Clinic Admin` who keeps that role unless `confirm_admin` is sent. `Health Center Assignment` also stores the roles held when the person arrived (one Small Text field), so the history shows "Nurse, Stock manager at Center B from 3 March".

Done when the network admin can tick each role, a transfer of a Clinic Admin without confirming the role is refused, and the history lists role changes and moves.

## Phase 5. Screens and the offline copy

Goal: each person sees only the pages and buttons they can use, and the device keeps only what they may read.

### Screens

`boot()` returns `capabilities: [...]` for the caller. The front end uses it in three places:

- `permissions.js` holds one table, `PAGES`: the capabilities that open each page. `router.js` sends the person home from a page they cannot open. Patient pages need `patient.read`.
- `nav.js` builds the sidebar, the phone tab bar and the account menu from the same table. A Stock Manager sees Medicines, Give out, Requests and Reports.
- Buttons: "Edit patient" only with `patient.edit`, "Approve" only with `issue.approve` and not on one's own request.

The server stays the authority. Hiding a button only spares the person a 403.

### Offline copy

| Situation | Today | Change |
|---|---|---|
| Prefetch after sign-in | Patient list and 40 patient files for everyone | Only with `patient.read` |
| Roles removed since the last visit | The copy stays on the device | At each `boot`, the app compares the person, the center and the capabilities with the stored ones (`offline/scope.js`). Any difference deletes the whole copy, because a patient's name can be in any answer (dashboard, movements). The answer of `boot` itself stays, so the app still opens offline |
| Transfer (gap 6) | The copy of center A stays; queued changes go to center B | `boot` returns the center. A different center clears the data copy. Each queued change carries the center it was made in (header `X-Sky-Healthcare-Center`), and the server refuses it with a clear message when it differs from the person's current center, in the same way as `_check_expected_user` |
| Queued change the person may no longer make | Sent, refused with 403 | Unchanged. It appears in the failed list with the reason |

Done when a Stock Manager's device holds no patient data after sign-in, and a change queued before a transfer is refused instead of recorded in the new center.

## Phase 6. Stock issue approval: model and server

Goal (D2, D3): "Give out stock" creates a request. The stock changes only when a Clinic Admin other than the requester approves it.

### Options

| Option | For | Against |
|---|---|---|
| A. Frappe Workflow on Stock Entry (Draft, Waiting, Approved, Rejected) | Built into Frappe, with workflow actions and emails | A Workflow applies to every Stock Entry of the site: receipts, treatment consumption, ERPNext's own entries and the Desk, so each would need conditions. Under `_as_system`, `get_transitions` sees Administrator's roles and `has_approval_access` lets Administrator through, so the role and self-approval checks never refuse anyone. Running it as the real user instead needs DocPerm on Stock Entry for app roles, which opens REST access to every center's stock. A draft entry also fixes batches at request time, and a batch can expire or run out before approval |
| B. ERPNext Material Request of type `Material Issue`. Pending = draft, approval = submit and create the Stock Entry, rejection = `custom_rejected` | The same pattern as purchase requests, which the team and the code already know. ERPNext links the Stock Entry to the request and marks it `Issued`. Center stamping and numbering hooks already run on Material Request | Purchase and issue requests share one DocType, so every list must filter by type (`requests()` already filters `Purchase`) |
| C. New DocType `Stock Issue Request` | Full control of fields and statuses | A second copy of what Material Request does. Its own permissions, stamping, numbering and reports to write and maintain |

Chosen: B.

### Flow

1. Request. `give_out` (capability `issue.request`) checks the reason, the quantity against stock available now, and creates a draft Material Request: type `Material Issue`, the center's warehouse, `custom_reason`, `custom_recipient`, `custom_client_id`. Nothing moves. The function name stays, so devices with queued `give_out` calls keep working; the answer changes from `{stock_entry}` to `{request, state: "pending"}`.
2. Held quantity. Pending issues are not reserved in ERPNext (Stock Reservation Entry does not support Material Request). The app shows "available" and "waiting to go out" side by side, and refuses a new request larger than available minus pending. This is advice for the person; the real check happens at approval.
3. Approval (`decide_issue`, capability `issue.approve`).
   - Read the request with `select ... for update`, so two admins approving at the same moment cannot issue it twice. Refuse it if it is no longer pending.
   - Refuse when the approver is the requester (`owner == _owner()`), whatever their roles (D3).
   - Pick batches now with `_allocate` (earliest expiry first; expired batches only for "Expired stock"). If stock is short now, refuse with the quantity available. The admin can reject or ask for a smaller quantity.
   - Submit the request and the Stock Entry in the same transaction, with `material_request` and `material_request_item` on each row. ERPNext then sets the request to `Issued`.
4. Rejection: `custom_rejected` and a note, as for purchases.
5. Change or withdraw while pending: the requester or a Clinic Admin, like purchase requests (`_can_edit_request`).
6. Cancelling an issued entry stays possible for a Clinic Admin and returns the stock, as today. The request shows "cancelled".

Numbering: `number_request` numbers `Purchase` only. Issues get their own yearly series (`SKY-MI-2026-001`) so the two lists never share numbers.

Where it touches the existing code:

- `centers.stamp` and `_split_by_center` already handle every Material Request; an issue request has one warehouse, so it is never split.
- ERPNext's automatic reorder creates `Purchase` requests only, so it is not affected.
- Treatment consumption (`health._complete`) is not changed (D2). It stays immediate, linked to a patient, and limited to Doctor and Nurse by Phase 2.

### Who approves in a center with one administrator

A Clinic Admin never asks for an issue (D10), so the question of approving one's own issue does not arise for a center with one administrator.

### As built

In `api.py`, section "stock issues". The endpoints:

| Endpoint | Capability | What it does |
|---|---|---|
| `give_out` | `issue.request` | Creates the request. A `client_id` already recorded as a Stock Entry by the former version is recognised, so a device that retries does not ask again |
| `issues` | `issue.request` or `issue.approve` | The list: waiting first, then newest. Says who asked, decided and cancelled, and what the caller may do |
| `change_issue` | `issue.request` or `issue.approve` | While waiting. The requester changes quantity, reason and note |
| `withdraw_issue` | `issue.request` or `issue.approve` | While waiting. The request is kept as cancelled |
| `decide_issue` | `issue.approve` | Approve or reject |
| `cancel_issue` | `issue.approve` | After approval, with a reason. Cancels the Stock Entry and the request |

Points that go further than the plan above:

- A Clinic Admin may only lower the quantity of someone else's request. Raising it, or changing its reason, and then approving would let one person give out stock alone, against D3 and D10.
- `decide_issue` takes an optional `seen`, the `modified` time of the request on the administrator's screen. A request changed since then is refused, so nobody approves a quantity they did not read. The Requests page sends it.
- The stock leaves on the day of the approval. The day of the request is kept as the request's own date.
- Expired and valid stock are counted apart, both for what is available and for what already waits. `medicines` and `medicine` return `waiting_out` and `waiting_out_expired`.
- Purchase and issue requests are refused by each other's endpoints.
- `decide_request` read the request again after locking it. On a MariaDB without `innodb_snapshot_isolation` that second read could return the old row, so two decisions could both pass. Both kinds now read the row under the lock (`_locked_request`), and an approval also locks the stock of its products (`_lock_stock`), so two requests never count on the same units.

Done when: an issue request changes no stock; an approval by another Clinic Admin moves exactly the approved quantity from batches chosen at approval; a self-approval, a second approval and an approval beyond the stock are all refused; two simultaneous approvals produce one Stock Entry.

## Phase 7. Stock issue approval: screens, notifications, offline, reports

Goal: people see what waits, administrators are told, and the numbers on screen stay true.

- Give out page: the button reads "Ask to give out". After sending, the page shows the request as "waiting for approval" instead of a lower stock.
- Requests page: a second tab "Stock out", with the same states as purchases (waiting, approved, rejected). Approve and Reject only for a Clinic Admin who is not the requester.
- Medicine page: "Waiting to go out: N", next to the stock.
- Dashboard: a count of issues waiting, for Clinic Admins.
- Notifications: a new issue request reaches the Clinic Admins of its center, through `notify.py`, as new purchase requests do today.
- Offline: asking works offline (queued with its `client_id`). Approving needs a connection, like approving purchases today. The offline overlay (`frontend/src/offline/pending.js`) no longer lowers the stock for a queued `give_out`. It shows the request as waiting instead.
- Reports: the movements report lists the Stock Entry once approved, with the requester and the approver. A new filter shows requests by state.

As built: the "Stock out" tab (`components/IssueList.vue`) and its report are shown to those who ask and those who approve, so not to doctors and nurses. Deciding, changing, withdrawing and cancelling all need a connection. In the movements, `by` is the approver and `requested_by` the person who asked. The requester gets no notification of the decision, as for purchases.

Done when the browser tests show the whole journey: a Stock Manager asks offline, it syncs, a Clinic Admin approves, the stock changes, the history names both people.

## Phase 8. Tests, documents and rollout

Tests:

| Test | What it proves |
|---|---|
| `test_rbac_matrix.py` (server) | For each role alone, each endpoint answers as in section 3 |
| `test_rbac_coverage.py` (server) | Every whitelisted function of the app declares a capability |
| `test_rbac_patient_data.py` (server) | No patient name in any stock answer for a stock-only user |
| `test_stock_issue.py` (server) | Request, approval, self-approval refused, double approval, shortage at approval, expired-only batches, cancel |
| `test_transfer_roles.py` (server) | Clinic Admin role must be confirmed on transfer |
| `test_center_header.py` (server) | A queued change from the old center is refused |
| `tests/*_smoke.py`, `tests/*_e2e.mjs`, `tests/e2e.mjs` | The same rules over HTTP and in the browser, with one account per role read from a file (`tests/accounts.example.json`) instead of "staff" and "admin" |

Documents: update the README (roles, Give out), `default_install_configuration.md` (roles table, migration), `offline.md` (what needs a connection, the issue overlay) and `HCIM-Requirements.md` section 4 (the two old roles).

Rollout on each site:

1. Before deploy, the network admin lists the Clinic Admins who also treat patients (D1) and the people who write consultations. They get Doctor or Nurse right after deploy: the migration makes no one a doctor.
2. Deploy and migrate, then build the front end (`bench build --app sky_healthcare`). Phase 1 and Phase 2 patches run in order. `Clinic Staff` users become Nurse and Stock Manager. A front end built before Phase 1 still ticks `Clinic Staff` for a new person, which the server refuses with "Invalid role", so the build is part of the deploy.
3. The network admin reviews each person's roles on the staff screen.
4. Devices: each person opens the app online once, so `boot` clears data they may no longer keep.

Phases 1 to 5 can ship as one release (RBAC). Phases 6 and 7 can ship as a second release. They only depend on the `issue.*` capabilities from Phase 1.

## Risks

| Risk | Effect | How we reduce it |
|---|---|---|
| A new endpoint without a capability | Data open to every center user | Coverage test in CI (Phase 2) |
| A check written with `frappe.get_roles()` inside an elevated call | Passes for everyone | Only `rbac.can` is used; a code review rule and a grep in CI for `get_roles` outside `api._roles` |
| A Clinic Admin who treats patients loses access on deploy | Care stops for that person | Review list before deploy (rollout step 1) |
| A center with one Clinic Admin | Their own issue requests can never be approved | Open question Q2 |
| A stock issue approved days later | The batch chosen at request time may have expired | Batches are chosen at approval, not at request |
| A queued change sent after a transfer | Stock or care recorded in the wrong center | Center header refused by the server (Phase 5) |
| Patient data already on devices | Old copy readable after a role change, until the next online visit | Cleared at the next `boot`. A lost device stays covered by the limits in `offline.md` |

## Open questions

All six were answered on 2026-12-18: see D9 to D14. The table below keeps the questions as asked.

| # | Question | Default |
|---|---|---|
| Q1 | Do nurses record treatments, admit and discharge, or only doctors? | Nurses can (section 3) |
| Q2 | A center with a single Clinic Admin: who approves their own stock issues? | The request waits for a second Clinic Admin. Alternative: the network admin may approve, which means a network admin sees stock requests, against the multi-center rule that they never see center data |
| Q3 | Should a doctor see only the patients they treat, or every patient of the center? | Every patient of the center, as decided when records were opened between practitioners |
| Q4 | Does `System Manager` keep access to patient files in the app? | Yes for support, with each read logged. Alternative: no, it gets the same checks as everyone |
| Q5 | Is there a quantity or a reason below which an issue needs no approval (for example "Expired stock")? | No. Every issue waits for approval |
| Q6 | What counts as "personal information"? | Name, date of birth, phone, address, allergies, medical history, and every clinical record. Medicine counts per patient are clinical too |
