# Sky Healthcare - User Guide

---

## Table of contents

1. [What is Sky Healthcare?](#1-what-is-sky-healthcare)
2. [Roles](#2-roles)
3. [Getting around the app](#3-getting-around-the-app)
4. [Dashboard](#4-dashboard)
5. [Patient management](#5-patient-management)
   - 5.1 [Search for a patient](#51-search-for-a-patient)
   - 5.2 [Register a new patient](#52-register-a-new-patient)
   - 5.3 [Record a treatment](#53-record-a-treatment)
6. [Stock management](#6-stock-management)
   - 6.1 [Medicines catalogue](#61-medicines-catalogue)
   - 6.2 [Medical requests](#62-medical-requests)
   - 6.3 [Give out stock](#63-give-out-stock)
   - 6.4 [Reports](#64-reports)
7. [Settings](#7-settings)
   - 7.1 [Treatment types](#71-treatment-types)
   - 7.2 [Staff](#72-staff)
8. [Common workflows](#8-common-workflows)
9. [Frequently asked questions](#9-frequently-asked-questions)
10. [Mobile and tablet views](#10-mobile-and-tablet-views)

---

## 1. What is Sky Healthcare?

Sky Healthcare is a management app built for clinics and small health centres. It brings together everything your team needs day to day: registering patients, recording consultations and treatments, and keeping track of medicines and consumables in stock.

A few things worth knowing before you start:

- Stock always goes out from the batch that expires first. The app will not let you dispense from an expired batch.
- When you save a treatment, the stock adjusts automatically. If there is not enough stock, the app will block the save and prompt you to create a medical request.

---

## 2. Roles

There are two roles in Sky Healthcare: **Staff** and **Administrator**.

### Staff

This role covers doctors, nurses, and reception staff. With a Staff account you can:

- Register patients and look them up
- Record treatments and hand out medicines
- Receive stock and log stock receipts
- Create and follow up on medical requests
- View reports

### Administrator

This role is for clinic managers. Administrators have everything a Staff member has, and can also:

- Approve or reject medical requests
- Remove stock for non-patient reasons (damaged items, expired batches, corrections)
- Set up and edit treatment types
- Create and manage staff accounts

---

## 3. Getting around the app

The left sidebar is your main navigation. It is split into three sections:

**Stock**
- Dashboard
- Medicines
- Give out stock
- Medical requests
- Reports

**Care**
- Patients
- Treatment types

**Team**
- Staff

---

## 4. Dashboard

The dashboard is your starting point each time you log in. At a glance it shows you where things stand.

![Dashboard showing summary cards and recent consultations](images/dashboard.png)

| Card | What it tells you |
|------|------------------|
| **Medicines** | How many medicine types you have and the total units in stock |
| **To restock** | Medicines that have dropped below their minimum threshold |
| **Expiring soon** | Batches that are close to their expiry date, flagged if any have already expired |
| **Patients** | Total patients registered, with how many joined this month |

Below the cards you will find **Recent consultations**, a running list of the latest treatments with the patient name, reason, date, and status.

The buttons at the top right are shortcuts: **Medical request**, **Give out**, **Record a treatment**, and **Add stock**.

---

## 5. Patient management

### 5.1 Search for a patient

1. Open **Care > Patients**.
2. Type the patient's name or phone number in the search bar.
3. Click their row to open the record.

![Patients list with search bar](images/patients.png)

The list shows each patient's name, sex, age, blood group, phone number, number of treatments, and last visit. You can also click **+ Treatment** directly from the list without opening the full record first.

> No results? The patient has not been registered yet. Click **New patient** to add them.

---

### 5.2 Register a new patient

1. Go to **Care > Patients** and click **New patient**.
2. Fill in the required fields: last name, first name, sex, date of birth, phone number.
3. If you have them, add: blood group, allergies, medical history, emergency contact.
4. Click **Save**.

The patient's record opens straight away.

---

### 5.3 Record a treatment

1. Find the patient in the list and click **+ Treatment**, or open their record and click **Record a treatment**.
2. Pick a treatment type. The medicines and consumables for that type fill in automatically.
3. Adjust the quantities if what was used differs from the default.
4. Add the date, time, and any notes.
5. Click **Save**.

If the stock is there, the treatment saves and the quantities come off the shelf automatically, oldest batch first.

If something is missing, the save is blocked. You will see which item is short. Add it to a medical request (see [section 6.2](#62-medical-requests)), then come back and save once the stock has arrived.

---

## 6. Stock management

### 6.1 Medicines catalogue

This is the full list of everything your facility stocks.

![Medicines catalogue with stock levels, expiry dates and status badges](images/medicines.png)

Use the filter tabs to narrow the view: All, Low stock, Out of stock, Expiring soon, Expired, In stock.

Each row shows the medicine name, category, units in stock, nearest expiry date, shelf location, and status.

**To add a new medicine to the catalogue:**
1. Click **New medicine**.
2. Fill in: name, category, unit of measure, alert threshold, generic name, therapeutic class, form, and strength.
3. Click **Save**.

**To add stock for a medicine that is already in the catalogue:**
Click **+ Stock** on the row, or use the **Add stock** button at the top. Enter the batch number, expiry date, quantity, and price paid, then submit.

---

### 6.2 Medical requests

A medical request is how you signal that something needs to be ordered or restocked.

![Medical requests list](images/medical-requests.png)

Requests can have four statuses: Waiting for approval, Approved, Rejected, or All. Urgent requests are flagged in orange. The app also creates requests automatically when a medicine drops below its threshold.

**To create a request:**
1. Click **+ New request**.
2. Choose the medicine, the quantity needed, and the date it is needed by.
3. Click **Save**.

The request sits in **Waiting for approval** until a manager acts on it. Keep in mind: approving a request does not add stock. Stock only goes up when the delivery arrives and someone logs it with **Add stock**.

---

### 6.3 Give out stock

Use this screen when medicines leave the store for a reason that is not a patient treatment: a damaged box, an expired batch, or a quantity correction.

![Give out stock screen](images/give-out-stock.png)

1. Go to **Stock > Give out stock**.
2. Search for the medicine.
3. Set the quantity with the quick buttons (1, 5, 10, 20, 30) or by typing it in.
4. Choose the reason: **Damaged stock**, **Expired stock**, or **Other authorised adjustment**.
5. Click **Submit**.

The right side of the screen shows the 12 most recent give-outs so you have a quick reference.

> If medicine was given to a patient, record it as a treatment instead. The **Open treatments** link takes you there.

---

### 6.4 Reports

Reports gives you a full picture of stock movements, expiry dates, and current levels. Everything can be exported to Excel.

![Reports screen showing the Movements tab](images/reports.png)

There are three tabs:

| Tab | What you will find |
|-----|--------------------|
| **Movements** | A full log of every stock change: received, used in a treatment, or given out. Each row shows the date, medicine, quantity, reason, batch, who made the change, and the running balance. |
| **Expiry** | All batches ordered by expiry date, so you can see at a glance what is coming up. |
| **Stock levels** | Current quantities broken down by medicine and batch. |

To filter the Movements tab, set a date range, pick a movement type, or search by medicine name. Use **Print** to get a printable version or **Download (Excel)** to export.

---

## 7. Settings

Settings is for administrators only.

### 7.1 Treatment types

Treatment types let you define what a given procedure typically uses, so staff do not have to fill in the same medicines and quantities every time.

![Treatment types showing procedure cards](images/treatment-types.png)

Each card shows the treatment name, a short description, the default items and quantities, and how many times it has been used.

**To create a new treatment type:**
1. Click **+ New treatment type**.
2. Give it a name and a description.
3. Add the medicines and consumables it uses, with their default quantities.
4. Click **Save**.

You can also click **Use** on any card to start a new treatment directly from this screen.

---

### 7.2 Staff

This is where you manage who has access to the app.

![Staff screen showing staff member cards](images/staff.png)

Each card shows the person's name, their role (Administrator or Staff), and when they last logged in.

**To add a new staff member:**
1. Click **+ Add a person**.
2. Enter their name, email address, and role.
3. Click **Save**.

They will receive their login credentials and can access the app straight away.

---

## 8. Common workflows

### A patient walks in

1. Reception searches for the patient. If they are not in the system, clicks **New patient**, fills in the details, and saves.
2. The doctor opens **+ Treatment** from the patient row, picks the treatment type, checks the quantities, and saves.
3. The stock adjusts automatically. The treatment shows up in the patient's history.

---

### Restocking a low medicine

1. The dashboard flags medicines to restock. The administrator opens **Medical requests**, reviews the automatic requests, and approves them.
2. When the delivery arrives, the administrator goes to **Medicines**, finds the medicine, clicks **+ Stock**, fills in the batch number, expiry date, quantity, and price, then submits.
3. The stock level updates and the alert clears.

---

### Removing damaged or expired stock

1. The administrator opens **Give out stock**.
2. Picks the medicine, sets the quantity, and selects the reason: **Damaged stock** or **Expired stock**.
3. Clicks **Submit**. The stock drops and the movement is logged in Reports.

---

## 9. Frequently asked questions

**Can I reverse a stock submission?**
Yes, but only an administrator can do it. Get in touch with your administrator.

**What happens when I try to save a treatment but the stock is not enough?**
The app blocks the save and tells you which medicine is short. Create a medical request for it, wait for the delivery, then try saving again.

**Why does the app choose the batch for me?**
It always takes from the batch that expires first to reduce waste and make sure expired stock is never given to a patient.

**The app shows a medicine as expired but the box looks fine. What do I do?**
The expiry date may have been entered incorrectly when the stock was received. Ask your administrator to check and fix it.

**I approved a medical request but the stock did not go up. Is that normal?**
Yes. Approving a request means the order is confirmed. The stock only increases when the delivery arrives and someone logs it with **Add stock**.

**What can an Administrator do that Staff cannot?**
Administrators can approve medical requests, remove stock for non-patient reasons, configure treatment types, and manage staff accounts.

---

## 10. Mobile and tablet views

Sky Healthcare works on phones and tablets too. The layout adjusts to the screen: the sidebar folds away on smaller devices and content stacks vertically so everything stays readable.

### Phone

![Sky Healthcare on a mobile phone](images/mobile-view.jpeg)

![Sky Healthcare on a mobile phone - second view](images/mobile-view-2.jpeg)

### Tablet / iPad

![Sky Healthcare on a tablet](images/tablet-view.jpeg)

![Sky Healthcare on an iPad](images/ipad-view.jpeg)

---

*Sky Healthcare is built and maintained by [SkyEngPro](https://skyengpro.com). For support, contact contact@skyengpro.com.*
