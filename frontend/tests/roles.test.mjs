// Unit tests for the roles shown in the admin space and for the buttons a role sees.   npm run test:offline
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { needsManagerConfirm, roleLabel, roleText } from '../src/admin.js'
import { decidable, patientEditable } from '../src/permissions.js'
import fr from '../src/fr.js'

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8')

// the roles the server accepts for a person of a center
function centerRoles() {
  const source = read('../../sky_healthcare/rbac.py')
  const names = source.match(/^CENTER_ROLES = \((.+)\)$/m)[1].split(',').map((n) => n.trim())
  return names.map((n) => source.match(new RegExp(`^${n} = "(.+)"$`, 'm'))[1])
}

test('every role the server lets the admin give has a label and a text, in both languages', () => {
  const roles = centerRoles()
  assert.equal(roles.length, 4)
  for (const role of roles) {
    assert.notEqual(roleLabel(role), role, role)
    assert.ok(fr[roleLabel(role)], `${role}: label in French`)
    assert.ok(fr[roleText(role)], `${role}: text in French`)
  }
})

test('the staff form names no role itself, so it never sends one the server refuses', () => {
  assert.doesNotMatch(read('../src/components/admin/StaffSheet.vue'), /['"]Clinic /)
})

test('a request shows Approve and Reject to whoever the server says may decide it', () => {
  assert.equal(decidable({ state: 'pending', can_decide: true }), true)
  assert.equal(decidable({ state: 'pending', can_decide: false }), false) // the author, or a nurse
  assert.equal(decidable({ state: 'pending' }), false) // still on this device
  assert.equal(decidable({ state: 'approved', can_decide: true }), false)
})

test('a patient is edited by the doctor the server names', () => {
  assert.equal(patientEditable({ name: 'P1', can_edit: true }, true), true)
  assert.equal(patientEditable({ name: 'P1', can_edit: false }, true), false)
  assert.equal(patientEditable({ name: 'P1' }, true), false) // a copy from an older version of the app
})

test('a patient registered offline is edited by the doctor who registered them, not by a nurse', () => {
  assert.equal(patientEditable({ name: 'local:1' }, true), true)
  assert.equal(patientEditable({ name: 'local:1' }, false), false)
})

test('a center manager who moves keeps the role only when the admin confirms it', () => {
  const manager = { center: 'A', roles: ['Clinic Nurse', 'Clinic Admin'] }
  const nurse = { center: 'A', roles: ['Clinic Nurse'] }
  const asks = (person, center, roles) => needsManagerConfirm(person, { center, roles })
  assert.equal(asks(manager, 'B', manager.roles), true)
  assert.equal(asks(manager, 'A', manager.roles), false) // stays
  assert.equal(asks(manager, 'B', ['Clinic Nurse']), false) // role dropped
  assert.equal(asks(nurse, 'B', ['Clinic Admin']), false) // just ticked: already a choice
  assert.equal(asks(undefined, 'B', ['Clinic Admin']), false) // a new person
})
