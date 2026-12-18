// What happened to a patient during one hospital stay, worked out from their file. No imports: tested with Node.
// A record belongs to a stay by when the care was given, so an entry sent late (recorded offline) or corrected
// after the discharge is still shown in the right stay.

// how many rows of each list the server sends with a patient file (see health.py)
const LIMITS = { consultations: 100, procedures: 100, prescriptions: 100, lab_tests: 100, vitals: 50 }
const DATES = { consultations: 'encounter_date', procedures: 'start_date', prescriptions: 'order_date', lab_tests: 'order_date', vitals: 'signs_date' }

/** "9:05:00" or "09:05" -> "09:05", so times compare and sort as text. */
export function hhmm(v) {
  const m = /(\d{1,2}):(\d{2})/.exec(String(v || ''))
  return m ? `${m[1].padStart(2, '0')}:${m[2]}` : ''
}
const day = (v) => String(v || '').slice(0, 10)

/** A treatment has a day but no hour: use when it was recorded, if that was the same day. */
export function procedureTime(r) {
  const at = [r.state === 'done' && r.actual_end_datetime, r.creation].find((x) => x && day(x) === day(r.start_date))
  return at ? hhmm(String(at).slice(10)) : ''
}

/** The care given from the admission to the discharge (or until now), with the consultation that led to the stay. */
export function stayCare(stay, file) {
  const from = stay.admitted_datetime
  const to = stay.discharge_datetime
  const stamp = (v) => `${day(v)} ${hhmm(String(v).slice(10))}`
  const during = (date, time) => {
    if (!from || !date) return false
    if (!time) return day(date) >= day(from) && (!to || day(date) <= day(to))
    const at = `${day(date)} ${time}`
    return at >= stamp(from) && (!to || at <= stamp(to))
  }
  const consultations = (file.consultations || []).filter((c) => c.name === stay.consultation || during(c.encounter_date, hhmm(c.time)))
  const names = new Set(consultations.map((c) => c.name))
  return {
    consultations,
    procedures: (file.procedures || []).filter((r) => during(r.start_date, procedureTime(r))),
    // ordered or measured in a consultation: they go where the consultation goes
    prescriptions: (file.prescriptions || []).filter((r) => (r.order_group ? names.has(r.order_group) : during(r.order_date))),
    lab_tests: (file.lab_tests || []).filter((r) => (r.order_group ? names.has(r.order_group) : during(r.order_date))),
    vitals: (file.vitals || []).filter((v) => (v.encounter ? names.has(v.encounter) : during(v.signs_date, hhmm(v.signs_time)))),
    // the file holds the latest records only: say so when this stay is older than the oldest of them
    partial: Object.keys(LIMITS).some((k) => {
      const rows = file[k] || []
      return rows.length >= LIMITS[k] && day(rows[rows.length - 1][DATES[k]]) >= day(from)
    }),
  }
}

/** Day 1 is the day of the admission. Null before it (the consultation may be older). */
export function stayDay(stay, date) {
  const n = Math.round((Date.parse(day(date)) - Date.parse(day(stay.admitted_datetime))) / 86400000) + 1
  return n > 0 ? n : null
}

/** Finished consultations an admission can start from, newest first: sent to the server, and not used by a stay yet. */
export function admissible(file) {
  const used = new Set((file.stays || []).map((s) => s.consultation))
  return (file.consultations || []).filter((c) => c.state === 'done' && !c.pending && !used.has(c.name)).slice(0, 10)
}
