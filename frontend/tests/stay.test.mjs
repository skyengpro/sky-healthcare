// Unit tests for the history of a hospital stay.   npm run test:offline
import test from 'node:test'
import assert from 'node:assert/strict'
import { admissible, hhmm, procedureTime, stayCare, stayDay } from '../src/stay.js'

const stay = { name: 'S1', consultation: 'C1', admitted_datetime: '2026-12-10 11:00:00', discharge_datetime: '2026-12-12 09:30:00' }
const con = (name, encounter_date, time, extra = {}) => ({ name, encounter_date, time, state: 'done', ...extra })
const pro = (name, start_date, creation, extra = {}) => ({ name, start_date, creation, state: 'done', ...extra })
const names = (rows) => rows.map((r) => r.name)

test('times compare as text, with or without a leading zero', () => {
  assert.equal(hhmm('9:05:00'), '09:05')
  assert.equal(hhmm('9:05:'), '09:05')
  assert.equal(hhmm(null), '')
})

test('only the care given between admission and discharge, plus the consultation that led to it', () => {
  const file = {
    consultations: [con('C5', '2026-12-12', '10:00'), con('C4', '2026-12-12', '9:30:'), con('C3', '2026-12-11', '08:00'), con('C2', '2026-12-10', '9:05:'), con('C1', '2026-12-09', '15:00')],
    procedures: [pro('P4', '2026-12-12', '2026-12-12 10:15:00.1'), pro('P3', '2026-12-11', '2026-12-14 08:00:00'), pro('P2', '2026-12-10', '2026-12-10 12:00:00'), pro('P1', '2026-12-10', '2026-12-10 10:00:00')],
    prescriptions: [{ name: 'M1', order_group: 'C1', order_date: '2026-12-09' }, { name: 'M5', order_group: 'C5', order_date: '2026-12-12' }, { name: 'M0', order_date: '2026-12-11' }],
    vitals: [{ name: 'V3', encounter: 'C3', signs_date: '2026-12-11' }, { name: 'V2', encounter: 'C2', signs_date: '2026-12-10' }, { name: 'V1', signs_date: '2026-12-10', signs_time: '9:00:00' }],
  }
  const care = stayCare(stay, file)
  assert.deepEqual(names(care.consultations), ['C4', 'C3', 'C1'])
  assert.deepEqual(names(care.procedures), ['P3', 'P2']) // P3 was recorded late, for a day of the stay
  assert.deepEqual(names(care.prescriptions), ['M1', 'M0'])
  assert.deepEqual(names(care.vitals), ['V3'])
  assert.equal(care.partial, false)
})

test('a stay going on has no end; two stays do not share care', () => {
  const later = { name: 'S2', consultation: 'C9', admitted_datetime: '2026-12-20 08:00:00' }
  const file = { consultations: [con('C9', '2026-12-20', '07:00'), con('C3', '2026-12-11', '08:00')], procedures: [pro('P9', '2026-12-25')] }
  assert.deepEqual(names(stayCare(later, file).consultations), ['C9'])
  assert.deepEqual(names(stayCare(later, file).procedures), ['P9'])
  assert.deepEqual(names(stayCare(stay, file).consultations), ['C3'])
})

test('says when the file does not reach back to the admission', () => {
  const many = (d) => ({ consultations: Array.from({ length: 100 }, (_, i) => con(`C${i}`, d, '10:00')) })
  assert.equal(stayCare(stay, many('2026-12-11')).partial, true)
  assert.equal(stayCare(stay, many('2026-12-01')).partial, false)
})

test('a planned treatment finished later takes the time it was done', () => {
  const r = pro('P', '2026-12-11', '2026-12-10 08:00:00', { actual_end_datetime: '2026-12-11 16:20:00' })
  assert.equal(procedureTime(r), '16:20')
  assert.equal(procedureTime({ ...r, state: 'planned' }), '')
})

test('day 1 is the admission day, and nothing is numbered before it', () => {
  assert.equal(stayDay(stay, '2026-12-10'), 1)
  assert.equal(stayDay(stay, '2026-12-12'), 3)
  assert.equal(stayDay(stay, '2026-12-09'), null)
})

test('an admission starts from a finished consultation that is sent and not used yet', () => {
  const file = { stays: [stay], consultations: [con('A', '2026-12-18', '10:00'), con('B', '2026-12-18', '09:00', { state: 'draft' }), con('C', '2026-12-18', '08:00', { pending: true }), con('C1', '2026-12-09', '15:00')] }
  assert.deepEqual(names(admissible(file)), ['A'])
  assert.deepEqual(admissible({}), [])
})
