// End-to-end test of the Healthcare Management PWA in headless Chrome.
//
// Usage: node tests/e2e.mjs <site-url> <accounts.json> [screenshot-dir]
// Uses one person per role: stock, admin, nurse, doctor and, if its account is given, network (see accounts.example.json).
// Needs `puppeteer-core` and Chrome (CHROME=/path to override). Creates a medicine called "E2E Ceftriaxone <random>".
import puppeteer from 'puppeteer-core'
import fs from 'fs'

const [SITE, ACCOUNTS, SHOTS = 'screenshots'] = process.argv.slice(2)
const accounts = JSON.parse(fs.readFileSync(ACCOUNTS, 'utf8'))
fs.mkdirSync(SHOTS, { recursive: true })
const MED = `E2E Ceftriaxone ${Math.random().toString(36).slice(2, 6)}`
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
  await chooseMedicine(page, h, name)
}
async function chooseMedicine(page, control, name) {
  await control.click()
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
async function login(page, role, landing = 'Good') {
  await page.goto(`${SITE}/sky-healthcare/login`, { waitUntil: 'networkidle0' })
  await fill(page, 'Email', accounts[role].email)
  await fill(page, 'Password', accounts[role].password)
  await sleep(400)
  await click(page, 'Log in')
  await page.waitForFunction(() => !location.pathname.endsWith('/login'), { timeout: 30000 })
  await waitText(page, landing)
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

// ---- stock manager journey (desktop) ------------------------------------------------------------
const stock = await newPage()
current = stock
await login(stock, 'stock')
await check('the stock manager logs in and lands on the dashboard', (await text(stock)).includes('Good'))
await shot(stock, '01-dashboard')

const swScope = await stock.evaluate(() => Promise.race([
  navigator.serviceWorker.ready.then((r) => r.scope),
  new Promise((r) => setTimeout(() => r(null), 8000)),
]))
await check('service worker installed for /sky-healthcare/', swScope?.endsWith('/sky-healthcare/'), swScope)
const manifest = await stock.evaluate(async () => (await fetch(document.querySelector('link[rel=manifest]').href)).json())
await check('web app manifest is valid', manifest.start_url === '/sky-healthcare/' && manifest.icons.length === 3)

// add a medicine with starting stock
await click(stock, 'Medicines / consumables', 'a')
await waitText(stock, 'products on your list')
await shot(stock, '02-medicines')
await click(stock, 'New medicine')
await fill(stock, 'Medicine name', MED, 'dialog')
await choose(stock, 'Category', 'Antibiotic', 'dialog')
await choose(stock, 'Dosage form', 'Injection', 'dialog')
await fill(stock, 'Strength', '1g', 'dialog')
await choose(stock, 'Counted in', 'Vial', 'dialog')
await fill(stock, 'Minimum stock', '10', 'dialog')
await fill(stock, 'Storage location', 'Fridge 1', 'dialog')
await fill(stock, 'Quantity received', '50', 'dialog')
await fill(stock, 'Price per unit', '1500', 'dialog')
await fill(stock, 'Expiry date', '2029-05-31', 'dialog')
await shot(stock, '03-add-medicine')
await click(stock, 'Add medicine')
await waitText(stock, 'Batches on the shelf')
let med = await api(stock, 'medicine', { code: MED })
await check('new medicine created with 50 in stock', med.stock === 50 && med.batches.length === 1 && med.unit === 'Vial')

// add stock with an earlier expiry, from the medicine page (the medicine must come pre-selected)
await click(stock, 'Add stock', 'main//button')
await sleep(1200)
const preset = await stock.evaluate(() => [...document.querySelectorAll('[role="dialog"] [role="combobox"]')].map((e) => e.value || e.textContent).join(' | '))
await check('add stock from a medicine page pre-selects it', (preset || '').includes('E2E Ceftriaxone'), preset)
await fill(stock, 'Quantity received', '30', 'dialog')
await fill(stock, 'Expiry date', '2028-02-29', 'dialog')
await fill(stock, 'Lot / batch number', `LOT-${MED.slice(-4)}`, 'dialog')
const dialogs = await stock.$$('[role="dialog"] button')
await click(stock, 'Add stock', '*[@role="dialog"]//button')
await sleep(1500)
med = await api(stock, 'medicine', { code: MED })
await check('add stock: 80 in two batches, lot number kept', med.stock === 80 && med.batches.some((b) => b.batch === `LOT-${MED.slice(-4)}`))
await shot(stock, '04-medicine-detail')

// ask to give out 35: nothing leaves the shelf until a clinic administrator approves
await click(stock, 'Give out stock', 'a')
await waitText(stock, 'Ask to give out')
await pickMedicine(stock, MED)
await fill(stock, 'Quantity', '35')
await click(stock, 'Other authorized adjustment', 'button')
await fill(stock, 'Note', 'Jean Test')
await shot(stock, '05-give-out')
await click(stock, 'Ask to give out')
await waitText(stock, 'Waiting for approval')
med = await api(stock, 'medicine', { code: MED })
await check('asking to give out moves no stock (still 80)', med.stock === 80 && med.batches.length === 2)

// the clinic administrator approves: the 2028 lot (30) must be used first, then 5 from the 2029 lot
const admin = await newPage()
current = admin
await login(admin, 'admin')
async function approveStockOut(qty, left) {
  current = admin
  await admin.goto(`${SITE}/sky-healthcare/requests?type=out&status=pending`, { waitUntil: 'networkidle0' })
  await waitText(admin, MED)
  const asked = (await api(admin, 'issues')).find((r) => r.state === 'pending' && r.items.some((i) => i.medicine === MED && i.qty === qty))
  await (await admin.waitForSelector(`::-p-xpath(//li[@data-request=${JSON.stringify(asked.name)}]//button[normalize-space(.)="Approve"])`)).click()
  await click(admin, 'Approve', '*[@role="dialog"]//button')
  await admin.waitForFunction(() => document.body.innerText.includes('The stock has gone down'), { timeout: 10000 })
  med = await api(admin, 'medicine', { code: MED })
  await check(`the clinic admin approves ${qty}: ${left} left`, med.stock === left, `stock ${med.stock}`)
}
await approveStockOut(35, 45)
await shot(admin, '05-stock-out-approved')
await check('the approval used the earliest expiry first (2028 lot emptied)', med.batches.length === 1 && med.batches[0].expiry_date === '2029-05-31')
const names = { stock: (await api(stock, 'boot')).user.full_name, admin: (await api(admin, 'boot')).user.full_name }
await check('the history names who asked and who approved',
  med.movements.some((m) => m.direction === 'out' && m.recipient === 'Jean Test' && m.requested_by === names.stock && m.by === names.admin))
current = stock
await stock.goto(`${SITE}/sky-healthcare/give-out`, { waitUntil: 'networkidle0' })

// cannot give out more than valid stock
await pickMedicine(stock, MED)
await fill(stock, 'Quantity', '999')
await click(stock, 'Ask to give out')
await waitText(stock, 'Not enough valid stock')
await check('asking for more than available is refused', true)

// request stock
await click(stock, 'Medical requests', 'a')
await click(stock, 'New request')
await chooseMedicine(stock, await stock.waitForSelector('[role="dialog"] tbody td:nth-of-type(3) input:not([disabled])'), MED)
await stock.$eval('[role="dialog"] tbody input[type=number]', (el) => {
  el.value = '100'
  el.dispatchEvent(new Event('input', { bubbles: true }))
})
await click(stock, 'Urgent', '*[@role="dialog"]//button')
await fill(stock, 'Reason', 'Running low before the vaccination campaign', 'dialog')
await click(stock, 'Send request')
await waitText(stock, 'Waiting for approval')
await shot(stock, '06-requests')
await check('the request appears as waiting for approval', true)
await check('a center user has no Staff menu', !(await stock.evaluate(() => [...document.querySelectorAll('aside a')].some((a) => a.textContent.includes('Staff')))))
await stock.goto(`${SITE}/sky-healthcare/staff`, { waitUntil: 'networkidle0' })
await check('a center user is redirected away from /sky-healthcare/staff', !stock.url().endsWith('/staff'))
const desk = await stock.goto(`${SITE}/desk`, { waitUntil: 'networkidle0' })
await check('a center user cannot open the ERPNext desk', !(await stock.evaluate(() => !!document.querySelector('.desk-sidebar, #page-desktop, .layout-main-section'))), stock.url())

// reports
await stock.goto(`${SITE}/sky-healthcare/reports`, { waitUntil: 'networkidle0' })
await waitText(stock, 'rows')
await shot(stock, '07-reports')
await check('movements report lists the new medicine', (await text(stock)).includes(MED))

// ---- offline ----------------------------------------------------------------------------
// the changes waiting to be sent are kept in IndexedDB
const waitingCount = (page) =>
  page.evaluate(
    () =>
      new Promise((resolve) => {
        const open = indexedDB.open('sky_healthcare')
        open.onsuccess = () => {
          const get = open.result.transaction('outbox').objectStore('outbox').getAll()
          get.onsuccess = () => resolve((get.result || []).length)
        }
      }),
  )
await stock.goto(`${SITE}/sky-healthcare/give-out`, { waitUntil: 'networkidle0' })
await sleep(1500)
await stock.setOfflineMode(true)
await stock.reload({ waitUntil: 'domcontentloaded' })
await waitText(stock, 'Ask to give out', 15000)
await check('app opens with no connection (served by the service worker)', true)
await stock.waitForFunction(() => document.body.innerText.includes("You're offline"), { timeout: 10000 })
await check('offline banner is shown', true)
await sleep(1000) // the form is drawn again when the connection goes
await pickMedicine(stock, MED)
await fill(stock, 'Quantity', '5')
await click(stock, 'Ask to give out')
await sleep(800)
const queued = await waitingCount(stock)
await check('a stock out asked for offline is kept on the device', queued === 1)
await shot(stock, '08-offline')
await stock.setOfflineMode(false)
await stock.evaluate(() => window.dispatchEvent(new Event('online')))
for (let i = 0; i < 30 && (await waitingCount(stock)); i++) await sleep(500)
const sent = (await api(stock, 'issues')).filter((r) => r.state === 'pending' && r.items.some((i) => i.medicine === MED && i.qty === 5))
await check('it is sent when back online, exactly once, and waits for approval', sent.length === 1)
await approveStockOut(5, 40)

// ---- admin ------------------------------------------------------------------------------
current = admin
await admin.goto(`${SITE}/sky-healthcare/requests?status=pending`, { waitUntil: 'networkidle0' })
await waitText(admin, MED)
const card = await admin.waitForSelector(`::-p-xpath(//li[.//text()[normalize-space(.)=${JSON.stringify(MED)}]]//button[normalize-space(.)="Approve"])`)
await card.click()
await sleep(500)
await click(admin, 'Approve', '*[@role="dialog"]//button')
await sleep(1500)
const reqs = await api(admin, 'requests')
await check('admin approves the request', reqs.find((r) => r.medicine === MED)?.state === 'approved')
// people and centers are managed in the network admin space, never from a center
await admin.goto(`${SITE}/sky-healthcare/admin`, { waitUntil: 'networkidle0' })
await waitText(admin, 'Good')
await check('a center manager cannot open the admin space', !new URL(admin.url()).pathname.startsWith('/sky-healthcare/admin'))

// ---- doctor and nurse ---------------------------------------------------------------------
for (const role of ['doctor', 'nurse']) {
  const page = await newPage()
  current = page
  await login(page, role)
  const menu = await page.evaluate(() => [...document.querySelectorAll('aside a')].map((a) => a.textContent.trim()).join(' | '))
  await check(`the ${role} has the patients and no stock out in the menu`, menu.includes('Patients') && !menu.includes('Give out stock'), menu)
  await page.goto(`${SITE}/sky-healthcare/give-out`, { waitUntil: 'networkidle0' })
  await check(`the ${role} cannot open the stock out page by its address`, !page.url().endsWith('/give-out'), page.url())
}
await stock.goto(`${SITE}/sky-healthcare/patients`, { waitUntil: 'networkidle0' })
await check('the stock manager cannot open the patients', !new URL(stock.url()).pathname.endsWith('/patients'), stock.url())

// ---- network administrator ---------------------------------------------------------------
if (accounts.network) {
  const network = await newPage()
  current = network
  await login(network, 'network', 'Health centers')
  await shot(network, '09-network-centers')
  await check('the network admin lands on the health centers', new URL(network.url()).pathname === '/sky-healthcare/admin')
  await network.goto(`${SITE}/sky-healthcare/medicines`, { waitUntil: 'networkidle0' })
  await waitText(network, 'Health centers')
  await check('the network admin cannot open a center page', new URL(network.url()).pathname === '/sky-healthcare/admin')
  await network.goto(`${SITE}/sky-healthcare/admin/staff`, { waitUntil: 'networkidle0' })
  await waitText(network, names.stock)
  await shot(network, '09-network-staff')
  await check('the network admin sees the staff of the centers', true)
  await network.goto(`${SITE}/sky-healthcare/admin/patients`, { waitUntil: 'networkidle0' })
  await waitText(network, 'Registered')
  await shot(network, '09-network-patients')
  await check('the network admin sees the patients by center', true)
} else console.log('SKIP network admin (add its account to the accounts file)')

// ---- mobile + French --------------------------------------------------------------------
const mobile = await newPage(390, 844)
current = mobile
await login(mobile, 'stock')
await shot(mobile, '10-mobile-dashboard')
await mobile.evaluate(() => localStorage.setItem('sky_healthcare.lang', 'fr'))
await mobile.goto(`${SITE}/sky-healthcare/medicines`, { waitUntil: 'networkidle0' })
await waitText(mobile, 'Médicaments')
await shot(mobile, '11-mobile-medicines-fr')
await mobile.goto(`${SITE}/sky-healthcare/give-out`, { waitUntil: 'networkidle0' })
await waitText(mobile, 'Sortie de stock')
await shot(mobile, '12-mobile-give-out-fr')
await check('French translation and mobile layout render', true)

console.log(`\n${passed} checks passed`)
console.log(errors.length ? `Console errors:\n- ${[...new Set(errors)].join('\n- ')}` : 'No console errors')
await browser.close()
