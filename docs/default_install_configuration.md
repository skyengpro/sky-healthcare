# Default install configuration

ERPNext and Healthcare are required apps. Frappe installs them first if they are missing from the site, and the install fails if they are not on the bench. They cannot be uninstalled while Sky Healthcare is on the site.

The app is tested with Frappe `v16.60.2`, ERPNext `v16.60.0` and Healthcare `v16.8.0` (see the README).

Each migration applies the roles, site settings, custom fields and record sharing below again and overwrites local changes to them. Stock accounts are only filled in when empty. The first health center is created once (see [Health centers](#health-centers)). The last section lists what is only created when missing.

Everything here is stored in the site's own database. Configuring, or later changing, one customer's site never affects another site.

## Roles

A person works in one center with one or more of the first four roles, and the roles add up.

| Role | Access in the app |
|---|---|
| `Clinic Doctor` | Patients and their care: registers patients, writes consultations, records vital signs and treatments, admits and discharges, adds treatment types, asks for laboratory tests of the list. Edits only the patients assigned to them, and may hand those over to another doctor |
| `Clinic Nurse` | Patients and their care: registers patients, records vital signs and treatments, admits and discharges. Does not write consultations or edit a patient |
| `Clinic Stock Manager` | Receives stock, edits the medicine list, asks to give stock out. No patient data |
| `Clinic Admin` | Approves or rejects the requests of their center, never their own; cancels an approved stock out; edits the medicine list and treatment types; the only one who adds, edits, prices and deletes laboratory tests, and who deletes medicines and categories; chooses the doctor of a patient, seeing only the patient's name for that. No patient files |
| `Health Network Admin` | The admin space only: health centers, their wards and beds, the people who work in them, and a read-only list of every center's patients (name, center, registration date). No patient details or files, stock or requests |

Everyone in a center sees its medicines, stock and reports and can ask for medicines to be ordered. Only doctors and nurses see in the stock history who was treated. The full table is in [rbac-and-stock-issue-approval-design.md](rbac-and-stock-issue-approval-design.md#3-roles-and-capabilities); the code is `sky_healthcare/rbac.py`.

### Updating from `Clinic Staff`

The old role `Clinic Staff` is removed by the migration. Each person who held it becomes `Clinic Nurse` and `Clinic Stock Manager`. `Clinic Admin` no longer opens patient files, records care or receives stock. On each site:

1. **Before the update**, list the Clinic Admins who also treat patients, and the people who write consultations.
2. Update the app and migrate the site. Until step 3 is done, nobody can write a consultation: the migration makes no one a doctor.
3. **Right after**, the network administrator gives `Clinic Doctor` to the doctors, and `Clinic Doctor` or `Clinic Nurse` to the administrators of step 1 who treat patients, then reviews the roles of everyone else on the staff screen. Each center needs a Clinic Admin to approve stock outs, and a second one if the first also holds `Clinic Stock Manager`, because nobody approves their own request.
4. Each person opens the app once with a connection on each of their devices. This deletes the data they may no longer keep on it.

### How access is checked

None of these roles has Desk access or permissions on documents. A network administrator cannot also hold a center role. Network administrators are created by a System Manager in the Desk (role `Health Network Admin`), or with `"role": "network"` in the site setup file. The app API checks the role and then writes as Administrator. The real user is recorded as owner, last editor and in the change history. Direct database updates made by ERPNext, such as batch quantities, stay under Administrator.

## Site settings

These apply to the whole site, including work done outside the app.

| Setting | Value | Effect |
|---|---|---|
| Stock Settings `enable_serial_and_batch_no_for_item` | 1 | Items can be tracked by batch |
| Stock Settings `use_serial_batch_fields` | 1 | Stock transactions take the batch number directly on the row |
| Stock Settings `pick_serial_and_batch_based_on` | Expiry | Automatic batch selection takes the batch that expires first, for every item |
| Stock Settings `auto_indent` | 1 | ERPNext raises a Material Request when an item falls below its reorder level |
| Appointment Type `Consultation` | Practitioner, 20 minutes | Default type, so a consultation can be saved without an appointment |
| Healthcare Settings `allow_discharge_despite_pending_healthcare_services` | 1 | A patient can leave hospital while a requested treatment is not recorded. The app warns first |
| Healthcare Settings `allow_discharge_despite_unbilled_services` | 1 | Billing is not part of the app, so unbilled services never block a discharge |

## Stock accounts

ERPNext creates companies with perpetual inventory on: every stock movement also posts accounting entries. Those postings need two Company accounts, and the first stock receipt fails without them ("Please set Account in Warehouse … or Default Inventory Account in Company …"). Some charts, such as SYSCOHADA (Cameroon and other OHADA countries), provide neither.

At install, after the setup wizard and at each migration, the app fills in these Company fields for the default company when they are empty:

| Company field | Standard chart | SYSCOHADA chart, when it has no stock account |
|---|---|---|
| Default Inventory Account | The chart's existing stock account (`Stock In Hand`) | Creates `336 - Médicaments et consommables médicaux` under `33 - Autres approvisionnements`, type Stock |
| Stock Adjustment Account | The chart's existing `Stock Adjustment` account | Uses `6033 - Variations des stocks d'autres approvisionnements` and gives it the type Stock Adjustment |

On another chart without a stock account, the account is created as `Medicines and Medical Supplies` under the chart's stock group. The number is the first free one under the parent.

The users never see these entries: receipts debit the stock account and credit the adjustment account, and issues do the reverse. A customer who later starts accounting already has the stock value in their books. An accountant can rename or move these accounts, or choose others in the Company. Only later entries follow the change.

The app never changes an account that is already set, and changes nothing when perpetual inventory is off. If the chart has no suitable account and no place to create one, the install prints a warning and stock receipts fail until the accounts are set by hand. To run this step again: `bench --site <site> execute sky_healthcare.setup.install.configure_stock_accounts`.

## Record sharing between practitioners

Healthcare adds a User Permission that limits a user linked to a practitioner to that practitioner's records. The app removes that permission when a practitioner is saved and at each migration. A permission scoped to specific doctypes is left in place.

This is enabled so that a doctor or nurse sees what colleagues prescribed. A user linked to a practitioner can read the consultations, prescriptions and procedures of every practitioner, in Desk and through the API, within what their roles allow.

Desk forms fill in the practitioner from the signed-in user, which the removed permission used to do.

## Health centers

A site holds one or more health centers (DocType `Health Center`). Each center has its own medical store (warehouse) and its own staff. The medicine catalogue and the treatment types are shared by every center; stock, batches, minimum levels, movements, requests, patients and their records belong to one center.

- **Where a record belongs.** Patients, consultations, vital signs, treatments, prescriptions, requested treatments, admissions, stock entries and medical requests have a `Health Center` field, set when they are created: from the user's center, from the patient, or from the warehouse. It never changes afterwards.
- **Isolation.** Every call of the app reads and writes the user's own center only. A record of another center answers "not found". The one exception is the patient list of the network administrator, which holds names, centers and registration dates only. Desk users with ERPNext or Healthcare roles are not restricted by center.
- **Batches.** ERPNext's `Batch.batch_qty` adds up every warehouse, so the app counts batch stock per store from the stock ledger, as ERPNext's own batch selection does.
- **Staff.** Each person works in one center at a time. Only a network administrator moves them. Every move is kept in `Health Center Assignment` (from, to, who moved them); what they recorded stays in the center where they recorded it.
- **Region, town and responsible.** Required when a center is created, in the app or in the Desk, and they cannot be emptied afterwards. The responsible is a name, not a user account. The first center, and centers given only by name in the setup file, are created without them: the admin space asks for them the next time the center is edited.
- **First center.** The first migration with centers creates one named after the default company, on the existing `Medical Store`, assigns every app user to it and sets the center of every existing record. It runs only while the site has no center.
- **Automatic reorder.** ERPNext makes one request per company. A request that holds the stores of several centers is split into one request per center.
- **Wards and beds.** The network administrator adds the wards of a center and their beds. They are Healthcare Service Units: one group per center under the company's `All Healthcare Service Units`, a group per ward, and one unit per bed of type `Inpatient Bed`. A unit is named after its label and its parent (for example `Bed 1 - Ward A - Main Center - MC`). An occupied bed cannot be renamed or removed, and a bed a patient has used stays in the records.
- **Notifications.** New requests, to order or to give stock out, reach the clinic administrators of their center, expiring batches the staff of their center (daily, 60 days ahead). The site-wide Notifications the app used to install are removed at migration.

A center is closed (disabled), never deleted. The staff of a closed center cannot sign in to the app until they are moved.

## Hospital stays

A patient is admitted and discharged in the **Hospital** tab of their file. An admission starts from a finished consultation (**Keep in hospital** in a consultation opens that tab with the consultation chosen). The app uses Frappe Health's Inpatient Record:

1. `create_inpatient_record` makes the stay from the consultation (the admission encounter), with its symptoms, diagnosis and orders.
2. `admit` puts the patient in a free bed of the user's center, at the admission time given (not in the future, not before the consultation). The bed becomes Occupied.
3. `discharge` ends the stay at the time it is recorded and frees the bed.

Under each stay the tab lists, day by day, the consultations, treatments, prescriptions and vital signs given between the admission and the discharge, and the consultation that led to it. This is worked out from the dates in the patient file (`frontend/src/stay.js`), so an entry sent late is still in the right stay. The file holds the latest 100 consultations, treatments and prescriptions and 50 vital signs; the tab says so when an old stay may be incomplete.

The dashboard of the center lists who is in hospital with their ward and bed, the free beds, and the last patients who left with the date. The patient list filters patients in hospital and outpatients (everyone else). The network administrator sees how many beds are taken in each center, never by whom.

The number of days is counted in calendar days from the admission date to the discharge date (or today), with one day at least. Admission and discharge need a connection.

## Medicines and consumables

Both are ERPNext Items in the medical store, and the category (item group) tells them apart: a group under `Medicine`, or a group under `Medical Consumable`. ERPNext's own `Consumable` group is not used, because it cannot hold categories.

| | Medicine | Consumable |
|---|---|---|
| Batch per delivery | Yes | Yes |
| Expiry date | Required | Optional. Batches with a date are given out first |
| Treatments, treatment types, medical requests, stock out, reports | Yes | Yes |
| Prescription, and Medication in Frappe Health | Yes | No |

An item keeps its kind: it can change category only within it.

## Laboratory tests

In a consultation a doctor can ask for laboratory tests, each with an instruction (for example "fasting"). They are separate from treatments and use nothing from the stock.

- **The list.** Each test is a Lab Test Template of Frappe Health, shared by every center. The install and each migration add the missing tests of a starting list (malaria, blood count, glucose, urinalysis and others). A doctor only picks from the list: a name that is not in it is refused.
- **Adding, editing and deleting.** The **Laboratory tests** page, under Care, lists them. Only a `Clinic Admin` adds, renames, prices or deletes a test. Renaming is Frappe's rename: the tests already asked follow the new name.
- **The price.** It is the `Rate` of the Lab Test Template: with a price, Frappe Health marks the test billable and keeps the rate in the default selling price list; with none, it is not billed. Only the `Clinic Admin` sees it, never the doctor who asks for the test. Deleting sets `Disabled` on the Lab Test Template: the test leaves the list of every center, stays in the files where it was asked, and does not come back at the next migration. Adding the same name again restores it.
- **The order.** Finishing the consultation creates one Service Request per test. They are listed in the **Laboratory tests** tab of the patient file. After that they cannot be changed in the app.
- **Results** are not recorded in the app.

## Custom fields

The app adds fields to User, Item, Stock Entry, Material Request, Patient, Patient Encounter, Vital Signs, Clinical Procedure, Clinical Procedure Template, Medication Request, Service Request, Inpatient Record and Healthcare Service Unit. They are defined in `sky_healthcare/setup/install.py`.

## Default administrator

The install creates one user with the `Clinic Admin` role, so someone can sign in to the app straight away.

- **Email:** `clinic.admin@gmail.com`
- **Password:** random, different on every site. The install prints it once in the terminal; note it then, because only its hash is stored.

If the password was not noted, set a new one: `bench --site <site> set-password clinic.admin@gmail.com`.

If a user with this email already exists, the install leaves it unchanged, including its roles and password. A migration never creates this user, so it does not come back after being deleted. A site where the app is already installed does not get it; to add it there, run `bench --site <site> execute sky_healthcare.setup.install.create_default_admin`.

**Sites installed before this change** got the same published password, `clinicadmin123`. An update does not change it. Run the `set-password` command above with `--logout-all-sessions` on each of them, or disable the user.

## Created when missing

Local changes to these are kept.

- Item groups under `Medicine` and `Medical Consumable`, the `Clinical Procedures` item group and the units of measure
- The `Medical Store` warehouse, on first install only, and the store of each new center
- The medical stock account, when the chart has no stock account (see [Stock accounts](#stock-accounts))
- A Medication for each medicine and a Healthcare Practitioner for each doctor and nurse. Someone who loses both roles keeps their practitioner, set to Disabled, because past records link to it
- The Healthcare Service Unit Type `Inpatient Bed` (inpatient occupancy, not billable)

`sky_healthcare.setup.site.setup` is a separate command. Only that command sets the date and number formats and disables public sign-up.
