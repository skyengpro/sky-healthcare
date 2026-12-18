// Unit tests for what each role can open, and for when the copy on the device is deleted.   npm run test:offline
import test from 'node:test'
import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { opens, PAGES } from '../src/permissions.js'
import { morePages, sections, tabs } from '../src/nav.js'
import { sameScope, scopeOf } from '../src/offline/scope.js'
import fr from '../src/fr.js'

const url = (path) => new URL(path, import.meta.url)
const read = (path) => readFileSync(url(path), 'utf8')

// the server's own table (rbac.CAPABILITIES): { capability: [role constants] }
const rbac = read('../../sky_healthcare/rbac.py')
const CENTER_ROLES = ['DOCTOR', 'NURSE', 'STOCK_MANAGER', 'CLINIC_ADMIN']
const TABLE = Object.fromEntries(
  [...rbac.matchAll(/^\t"([a-z_.]+)": frozenset\((.+?)\),/gm)].map(([, cap, roles]) => [cap, roles === 'CENTER_ROLES' ? CENTER_ROLES : roles.match(/[A-Z_]+/g)]),
)
const person = (...roles) => ({ health: true, capabilities: Object.keys(TABLE).filter((c) => TABLE[c].some((r) => roles.includes(r))) })
const names = (items) => items.map((i) => i.name)
const menu = (s) => names(sections(s).flatMap((g) => g.items))

test('the capabilities of the server are read', () => {
  assert.ok(Object.keys(TABLE).length > 20)
  assert.deepEqual(TABLE['patient.read'], ['DOCTOR', 'NURSE'])
})

test('every capability named in the front end exists on the server', () => {
  const files = readdirSync(url('../src'), { recursive: true }).filter((f) => /\.(vue|js)$/.test(f))
  const used = files.flatMap((f) => [...read(`../src/${f}`).matchAll(/(?:\bcan|capabilities\.includes)\('([^']+)'\)/g)].map((m) => [f, m[1]]))
  assert.ok(used.length > 30)
  for (const [file, cap] of used) assert.ok(TABLE[cap], `${file}: ${cap}`)
  for (const [page, caps] of Object.entries(PAGES)) for (const cap of caps) assert.ok(TABLE[cap], `${page}: ${cap}`)
})

test('every page of a center is in the table, or open on purpose', () => {
  const routes = [...read('../src/router.js').matchAll(/name: '([a-z-]+)', component.*$/gm)].filter((m) => !/network: true|public: true/.test(m[0])).map((m) => m[1])
  assert.deepEqual(routes.filter((r) => !PAGES[r]).sort(), ['account', 'dashboard', 'notifications'])
})

test('each role sees the pages it can use', () => {
  assert.deepEqual(menu(person('STOCK_MANAGER')), ['dashboard', 'medicines', 'give-out', 'requests', 'reports'])
  assert.deepEqual(menu(person('NURSE')), ['dashboard', 'medicines', 'requests', 'reports', 'patients', 'procedures', 'lab-tests'])
  assert.deepEqual(menu(person('DOCTOR')), ['dashboard', 'medicines', 'requests', 'reports', 'patients', 'patient-doctors', 'procedures', 'lab-tests'])
  assert.deepEqual(menu(person('CLINIC_ADMIN')), ['dashboard', 'medicines', 'requests', 'reports', 'patient-doctors', 'procedures', 'lab-tests'])
})

test('only doctors and nurses open patient pages, and only a doctor starts a consultation', () => {
  for (const role of CENTER_ROLES) {
    const clinical = ['DOCTOR', 'NURSE'].includes(role)
    for (const page of ['patients', 'patient', 'consultation']) assert.equal(opens(person(role), page, { name: 'X' }), clinical, `${role} ${page}`)
    assert.equal(opens(person(role), 'consultation', { name: 'new' }), role === 'DOCTOR', role)
  }
})

test('without Frappe Health there is no care page', () => {
  const s = { ...person(...CENTER_ROLES), health: false }
  assert.deepEqual(menu(s), ['dashboard', 'medicines', 'give-out', 'requests', 'reports'])
  assert.deepEqual(names(tabs(s)), ['dashboard', 'medicines', 'give-out', 'requests', 'reports'])
})

test('on a phone every page of the menu is in the tab bar or in the account menu, once', () => {
  for (const roles of [...CENTER_ROLES.map((r) => [r]), ['NURSE', 'STOCK_MANAGER'], ['NURSE', 'CLINIC_ADMIN'], CENTER_ROLES]) {
    const s = person(...roles)
    assert.ok(tabs(s).length <= 5, roles.join())
    const pages = names([...tabs(s), ...morePages(s)]).filter((n) => n !== 'new-patient')
    assert.deepEqual([...pages].sort(), [...menu(s)].sort(), roles.join())
  }
  assert.ok(!names(tabs(person('CLINIC_ADMIN'))).includes('new-patient'))
  assert.ok(!names(tabs(person('STOCK_MANAGER'))).includes('new-patient'))
})

test('the menus are translated', () => {
  const s = person(...CENTER_ROLES)
  const words = [...sections(s).flatMap((g) => [g.label, ...g.items.map((i) => i.label)]), ...CENTER_ROLES.flatMap((r) => tabs(person(r)).map((i) => i.short))]
  for (const w of words) assert.ok(fr[w], w)
})

test('the screens about stock going out are translated', () => {
  for (const f of ['components/IssueList.vue', 'pages/GiveOut.vue', 'pages/Requests.vue', 'pages/Reports.vue'])
    for (const [, w] of read(`../src/${f}`).matchAll(/(?:\bt\(|label: )'([^']+)'/g)) assert.ok(fr[w], `${f}: ${w}`)
})

test('the copy on the device stays only for the same person, center and rights', () => {
  const boot = (over = {}) => ({ user: { name: 'a', email: 'a@x.org' }, center: { name: 'A' }, capabilities: ['stock.read', 'patient.read'], ...over })
  const before = scopeOf(boot())
  assert.equal(sameScope(before, scopeOf(boot({ capabilities: ['patient.read', 'stock.read'] }))), true) // only the order differs
  assert.equal(sameScope(before, scopeOf(boot({ capabilities: ['stock.read'] }))), false) // a right lost
  assert.equal(sameScope(before, scopeOf(boot({ center: { name: 'B' } }))), false) // a transfer
  assert.equal(sameScope(before, scopeOf(boot({ user: { email: 'b@x.org' } }))), false) // someone else
  assert.equal(sameScope(before, scopeOf({ user: boot().user, space: 'blocked' })), false) // no center any more
  assert.equal(sameScope(null, before), false) // nothing noted: not known whose it is
  assert.equal(scopeOf({ user: null }), null)
})
