// End-to-end test of the care flow (patients, procedure types, procedures) in headless Chrome.
//
// Usage: node tests/care_e2e.mjs <site-url> <accounts.json> [screenshot-dir]
// Uses the stock, doctor and nurse accounts (see accounts.example.json).
// Needs `puppeteer-core` and Chrome (CHROME=/path to override). Creates a medicine "Care Paracetamol <random>", a patient, a procedure type and procedures.
import puppeteer from 'puppeteer-core'
import fs from 'fs'

const [SITE, ACCOUNTS, SHOTS = 'screenshots'] = process.argv.slice(2)
const accounts = JSON.parse(fs.readFileSync(ACCOUNTS, 'utf8'))
fs.mkdirSync(SHOTS, { recursive: true })
const MED = `Care Paracetamol ${Math.random().toString(36).slice(2, 6)}`
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
let passed = 0
const errors = []

async function check(label, ok, extra = '') {
  console.log(`${ok ? 'PASS' : 'FAIL'} ${label}${extra ? ' — ' + extra : ''}`)
  if (!ok) {
    try {
      await current.screenshot({ path: `${SHOTS}/FAILED.png` })
      console.log((await current.evaluate(() => document.body.innerText)).slice(0, 1200))
    } catch {}
    throw new Error(`failed: ${label}`)
  }
  passed++
}

const browser = await puppeteer.launch({
  executablePath: process.env.CHROME || '/usr/bin/google-chrome',
  headless: true,
  args: ['--no-sandbox', '--lang=en-GB'],
})

async function newPage(width = 1366, height = 860) {
  const ctx = await browser.createBrowserContext()
  const page = await ctx.newPage()
  await page.setViewport({ width, height, deviceScaleFactor: 1 })
  page.on('console', (m) => m.type() === 'error' && !/socket\.io|favicon/i.test(m.text()) && errors.push(m.text()))
  page.on('pageerror', (e) => errors.push(String(e)))
  return page
}

// ---- helpers that drive the real UI ------------------------------------------------------
const byText = (page, text, tag = '*') =>
  page.waitForSelector(`::-p-xpath(//${tag}[normalize-space(.)=${JSON.stringify(text)} or .//text()[normalize-space(.)=${JSON.stringify(text)}]][not(ancestor::*[@aria-hidden="true"])])`, { visible: true, timeout: 10000 })
async function click(page, text, tag = 'button') {
  const el = await byText(page, text, tag)
  await el.click()
  await sleep(350)
}
async function field(page, label, scope = 'body') {
  return page.evaluateHandle((label, scope) => {
    const root = document.querySelector(scope === 'dialog' ? '[role="dialog"]' : 'body')
    const labels = [...root.querySelectorAll('label, .text-xs, div, span')].filter((l) => !l.closest('aside, nav') && l.childElementCount <= 2 && l.textContent.replace('*', '').trim().startsWith(label) && l.textContent.length < label.length + 40)
    for (const l of labels) {
      let el = l
      for (let i = 0; i < 5 && el; i++, el = el.parentElement) {
        const input = el.querySelector('input:not([type="hidden"]), textarea, button[role="combobox"]')
        if (input) return input
      }
    }
    return null
  }, label, scope)
}
async function fill(page, label, value, scope = 'body') {
  const h = await field(page, label, scope)
  const ok = await page.evaluate((el, value) => {
    if (!el) return false
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype
    el.focus()
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value)
    el.dispatchEvent(new Event('input', { bubbles: true }))
    el.dispatchEvent(new Event('change', { bubbles: true }))
    el.blur() // date pickers commit typed text on blur
    return true
  }, h, String(value))
  if (!ok) throw new Error(`field not found: ${label}`)
}
async function choose(page, label, option, scope = 'body') {
  const h = await field(page, label, scope)
  await h.click()
  await sleep(300)
  const opt = await page.waitForSelector(`::-p-xpath(//*[@role="option"][.//text()[normalize-space(.)=${JSON.stringify(option)}]])`, { visible: true, timeout: 5000 })
  await opt.click()
  await sleep(300)
}
async function pickMedicine(page, name, scope = 'body') {
  const h = await field(page, 'Medicine', scope)
  await h.click()
  await sleep(200)
  await page.keyboard.type(name.slice(0, 12))
  const opt = await page.waitForSelector(`::-p-xpath(//*[@role="option"][.//text()[normalize-space(.)=${JSON.stringify(name)}]])`, { visible: true, timeout: 8000 })
  await opt.click()
  await sleep(400)
}
const text = (page) => page.evaluate(() => document.querySelector('main')?.innerText || document.body.innerText)
async function waitText(page, needle, timeout = 10000) {
  try {
    await page.waitForFunction((n) => (document.querySelector('main')?.innerText || document.body.innerText).includes(n), { timeout }, needle)
  } catch (e) {
    await page.screenshot({ path: `${SHOTS}/FAILED.png` })
    console.log(`Did not find "${needle}" on ${page.url()}. Page text:\n` + (await page.evaluate(() => document.body.innerText)).slice(0, 1200))
    console.log('Console errors:', [...new Set(errors)].join(' | '))
    throw e
  }
}
const api = (page, method, args = {}) =>
  page.evaluate(async (method, args) => {
    const r = await fetch(`/api/method/sky_healthcare.api.${method}?${new URLSearchParams(args)}`)
    return (await r.json()).message
  }, method, args)
async function login(page, role) {
  await page.goto(`${SITE}/sky-healthcare/login`, { waitUntil: 'networkidle0' })
  await fill(page, 'Email', accounts[role].email)
  await fill(page, 'Password', accounts[role].password)
  await sleep(400)
  await click(page, 'Log in')
  await page.waitForFunction(() => !location.pathname.endsWith('/login'), { timeout: 30000 })
  await waitText(page, 'Good')
}
const shot = (page, name) => page.screenshot({ path: `${SHOTS}/${name}.png` })

let current
process.on('unhandledRejection', async (e) => {
  console.log('ERROR', e.message)
  try {
    await current.screenshot({ path: `${SHOTS}/FAILED.png` })
    console.log('PAGE TEXT:', (await current.evaluate(() => document.body.innerText)).slice(0, 1500))
  } catch {}
  console.log('Console errors:', [...new Set(errors)].join(' | '))
  process.exit(1)
})


const tag = MED.slice(-4)
const PAT = `Awa Ndong${tag}`
const TPL = `Wound dressing ${tag}`
const stock = await newPage()
current = stock
await login(stock, 'stock')

// 1. the stock manager adds a medicine (Item + batch + stock entry, and a Medication in Frappe Health)
await click(stock, 'Medicines / consumables', 'a')
await waitText(stock, 'products on your list')
await click(stock, 'New medicine')
await fill(stock, 'Medicine name', MED, 'dialog')
await choose(stock, 'Category', 'Analgesic', 'dialog')
await choose(stock, 'Dosage form', 'Tablet', 'dialog')
await fill(stock, 'Strength', '500mg', 'dialog')
await choose(stock, 'Counted in', 'Tablet', 'dialog')
await fill(stock, 'Minimum stock', '10', 'dialog')
await fill(stock, 'Quantity received', '100', 'dialog')
await fill(stock, 'Expiry date', '2029-05-31', 'dialog')
await click(stock, 'Add medicine')
await waitText(stock, 'Batches on the shelf')
let med = await api(stock, 'medicine', { code: MED })
await check('1. medicine added with 100 in stock', med.stock === 100)
await shot(stock, 'care-1-medicine')

const doctor = await newPage()
current = doctor
await login(doctor, 'doctor')

// 2. register a patient
await click(doctor, 'Patients', 'a')
await waitText(doctor, 'patients registered')
await click(doctor, 'New patient', 'button')
await fill(doctor, 'First name', 'Awa', 'dialog')
await fill(doctor, 'Last name', `Ndong${tag}`, 'dialog')
await click(doctor, 'Female', '*[@role="dialog"]//button')
await fill(doctor, 'Date of birth', '1991-03-14', 'dialog')
await fill(doctor, 'Phone', '+237 677 00 11 22', 'dialog')
await choose(doctor, 'Blood group', 'O+', 'dialog')
await fill(doctor, 'Allergies', 'Penicillin', 'dialog')
await shot(doctor, 'care-2-new-patient')
await click(doctor, 'Register patient')
await waitText(doctor, 'Allergies')
await waitText(doctor, 'Penicillin')
await waitText(doctor, PAT)
await check('2. patient registered and opened', (await text(doctor)).includes(PAT) && (await text(doctor)).includes('Penicillin'))
await shot(doctor, 'care-3-patient')

// 3. procedure type: a wound dressing that uses 2 tablets
await click(doctor, 'Treatment types', 'a')
await waitText(doctor, 'Record a treatment from the patient')
await click(doctor, 'New treatment type')
await fill(doctor, 'Name', TPL, 'dialog')
await fill(doctor, 'Description', 'Clean the wound and cover it', 'dialog')
const combo = await doctor.waitForSelector('[role="dialog"] input[role="combobox"], [role="dialog"] button[role="combobox"]', { visible: true })
await combo.click()
await sleep(200)
await doctor.keyboard.type(MED.slice(0, 12))
const opt = await doctor.waitForSelector(`::-p-xpath(//*[@role="option"][.//text()[normalize-space(.)=${JSON.stringify(MED)}]])`, { visible: true, timeout: 8000 })
await opt.click()
await sleep(300)
const qty = await doctor.waitForSelector('[role="dialog"] input[type="number"]', { visible: true })
await qty.click()
await qty.evaluate((el) => el.select())
await doctor.keyboard.type('2')
await shot(doctor, 'care-4-procedure-type')
await click(doctor, 'Create')
await waitText(doctor, TPL)
await check('3. treatment type saved with its medicine', (await text(doctor)).includes(MED) && (await text(doctor)).includes('× 2'))
await shot(doctor, 'care-5-types')

// 4. record the treatment from the patient's file: done now, takes 2 tablets out of the stock
await click(doctor, 'Patients', 'a')
await (await doctor.waitForSelector(`::-p-xpath(//main//*[normalize-space(.)=${JSON.stringify(PAT)}])`, { visible: true })).click()
await waitText(doctor, 'Allergies')
await click(doctor, 'Record a treatment', 'button')
await sleep(800)
await click(doctor, TPL, '*[@role="dialog"]//button')
await sleep(300)
await fill(doctor, 'Notes', 'Left leg, healing well', 'dialog')
await shot(doctor, 'care-6-record')
await click(doctor, 'Record and take from stock')
await sleep(2000)
med = await api(doctor, 'medicine', { code: MED })
await check('4. treatment done: stock 100 - 2 = 98', med.stock === 98)
await check('4. stock movement says "Used in a procedure" for the patient',
  med.movements.some((m) => m.reason === 'Used in a procedure' && m.recipient === PAT && m.qty === 2))

// 5. a planned treatment: nothing leaves the stock until it is marked done
await click(doctor, 'Record a treatment', 'button')
await sleep(800)
await click(doctor, TPL, '*[@role="dialog"]//button')
await click(doctor, 'Planned', '*[@role="dialog"]//button')
await click(doctor, 'Save as planned')
await sleep(1800)
med = await api(doctor, 'medicine', { code: MED })
await check('5. planned treatment does not touch the stock (still 98)', med.stock === 98)
await click(doctor, 'Treatments', 'button')
const done = await doctor.waitForSelector('::-p-xpath(//main//button[normalize-space(.)="Mark as done"])', { visible: true })
await done.click()
await sleep(500)
await click(doctor, 'Mark as done', '*[@role="dialog"]//button')
await sleep(2000)
med = await api(doctor, 'medicine', { code: MED })
await check('5. marking it done takes 2 more out (96)', med.stock === 96)

// 6. the patient file and the dashboard
await click(doctor, 'Patients', 'a')
await waitText(doctor, PAT)
await (await doctor.waitForSelector(`::-p-xpath(//main//*[normalize-space(.)=${JSON.stringify(PAT)}])`, { visible: true })).click()
await waitText(doctor, 'Allergies')
await click(doctor, 'Treatments', 'button')
await check('6. patient file shows both treatments', ((await text(doctor)).match(new RegExp(TPL, 'g')) || []).length === 2)
await shot(doctor, 'care-7-patient-file')
await click(doctor, 'Dashboard', 'a')
await waitText(doctor, 'Recent treatments')
await check('6. dashboard shows the care section', (await text(doctor)).includes('Recent treatments') && (await text(doctor)).includes(PAT))
await shot(doctor, 'care-8-dashboard')

// 6b. cancel a completed procedure from the patient file: reason required, stock comes back
await click(doctor, 'Patients', 'a')
await (await doctor.waitForSelector(`::-p-xpath(//main//*[normalize-space(.)=${JSON.stringify(PAT)}])`, { visible: true })).click()
await waitText(doctor, 'Allergies')
await click(doctor, 'Treatments', 'button')
await (await doctor.waitForSelector('::-p-xpath(//main//button[normalize-space(.)="Cancel treatment"])', { visible: true })).click()
await sleep(500)
await click(doctor, 'Cancel treatment', '*[@role="dialog"]//button')
await sleep(600)
await check('6b. cancelling a completed treatment asks for a reason', (await text(doctor)).includes('Please give the reason') || (await doctor.evaluate(() => document.body.innerText)).includes('Please give the reason'))
await click(doctor, 'Recorded for the wrong patient', '*[@role="dialog"]//button')
await shot(doctor, 'care-11-cancel')
await click(doctor, 'Cancel treatment', '*[@role="dialog"]//button')
await sleep(2000)
med = await api(doctor, 'medicine', { code: MED })
await check('6b. stock came back (96 + 2 = 98)', med.stock === 98)
await check('6b. patient file shows it as cancelled with the reason', (await text(doctor)).includes('Cancelled') && (await text(doctor)).includes('Recorded for the wrong patient'))
await check('6b. original movement stays, marked cancelled', med.movements.some((m) => m.cancelled && m.recipient === PAT))
await shot(doctor, 'care-12-cancelled')

// 8. a consultation, from the patient file, with symptoms, vitals, a prescription and a treatment asked
await click(doctor, 'Patients', 'a')
await (await doctor.waitForSelector(`::-p-xpath(//main//*[normalize-space(.)=${JSON.stringify(PAT)}])`, { visible: true })).click()
await waitText(doctor, 'Allergies')
await click(doctor, 'New consultation', 'a')
await waitText(doctor, 'What the doctor observed')
const typeTag = async (label, text) => {
  const el = await field(doctor, label)
  await el.click()
  await doctor.keyboard.type(text)
  await doctor.keyboard.press('Enter')
}
await typeTag('Why did the patient come', 'Fever')
await typeTag('Why did the patient come', 'Headache')
await fill(doctor, 'Temperature', '38.6')
await fill(doctor, 'Pulse', '92')
await fill(doctor, 'Blood pressure', '120/80')
await fill(doctor, 'What the doctor observed', 'Fever for 3 days, no vomiting')
await typeTag('Diagnosis', 'Malaria')
await click(doctor, 'Add a medicine', 'button')
const rx = await doctor.waitForSelector('input[placeholder="Search a medicine…"]', { visible: true })
await rx.click()
await sleep(200)
await doctor.keyboard.type(MED.slice(0, 12))
await (await doctor.waitForSelector(`::-p-xpath(//*[@role="option"][.//text()[normalize-space(.)=${JSON.stringify(MED)}]])`, { visible: true, timeout: 8000 })).click()
await sleep(300)
await click(doctor, 'Add a laboratory test', 'button')
await (await doctor.waitForSelector(`::-p-xpath(//*[@role="option"][.//text()[normalize-space(.)="Urinalysis"]])`, { visible: true, timeout: 8000 })).click()
await sleep(300)
await click(doctor, TPL, 'button')
await shot(doctor, 'care-14-consultation-form')
await click(doctor, 'Finish consultation', 'button')
await waitText(doctor, 'What the doctor found')
const consult = await text(doctor)
await check('8. consultation finished with symptoms, diagnosis, prescription, a laboratory test and a treatment asked',
  consult.includes('Fever') && consult.includes('Headache') && consult.includes('Malaria') && consult.includes(MED) && consult.includes(TPL) && consult.includes('Urinalysis') && consult.includes('38.6'))
med = await api(doctor, 'medicine', { code: MED })
await check('8. a prescription does not move stock (still 98)', med.stock === 98)
await shot(doctor, 'care-15-consultation-done')
await click(doctor, 'Record it', 'button')
await sleep(900)
await click(doctor, 'Record and take from stock')
await sleep(2000)
med = await api(doctor, 'medicine', { code: MED })
await check('8. recording the asked treatment takes its medicines out (98 - 2 = 96)', med.stock === 96)
await doctor.goto(`${SITE}/sky-healthcare/patients/${encodeURIComponent(PAT)}`, { waitUntil: 'networkidle0' })
await waitText(doctor, 'Allergies')
const file = await text(doctor)
await check('8. the patient file shows the consultation, prescription and vital signs',
  file.includes('Consultation') && file.includes('Prescription') && file.includes('Vital signs') && file.includes('Malaria'))
await shot(doctor, 'care-16-patient-file')


// 7. phone
const phone = await newPage(390, 844)
current = phone
await login(phone, 'nurse')
await phone.goto(`${SITE}/sky-healthcare/patients/${encodeURIComponent(PAT)}`, { waitUntil: 'networkidle0' })
await waitText(phone, 'Allergies')
await shot(phone, 'care-9-phone-patient')
await phone.goto(`${SITE}/sky-healthcare/`, { waitUntil: 'networkidle0' })
await waitText(phone, 'Recent treatments')
await shot(phone, 'care-10-phone-dashboard')
await check('7. care screens render on a phone', true)

console.log(`\n${passed} checks passed`)
console.log(errors.length ? `Console errors:\n- ${[...new Set(errors)].join('\n- ')}` : 'No console errors')
await browser.close()
