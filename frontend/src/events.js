// The care of a patient as dated lines, newest first: the timeline of the file and the history of a hospital stay.
import { t } from './i18n'
import { num } from './format'
import { dosageLabel, durationLabel, usedLine } from './care'
import { hhmm, procedureTime } from './stay'

const join = (...parts) => parts.filter(Boolean).join(' · ')
const newestFirst = (a, b) => `${b.date} ${b.time || ''}`.localeCompare(`${a.date} ${a.time || ''}`)

export const placeOf = (s) => join(s.ward, s.bed)

export function careEvents({ consultations = [], procedures = [], prescriptions = [], lab_tests = [], vitals = [] }) {
  const times = Object.fromEntries(consultations.map((c) => [c.name, hhmm(c.time)]))
  return [
    ...consultations.map((c) => ({ key: `c${c.name}`, date: c.encounter_date, time: hhmm(c.time), icon: 'lucide-notebook-pen', tone: 'bg-info-soft text-info',
      to: { name: 'consultation', params: { name: c.name } }, title: join(t('Consultation'), c.state === 'draft' ? t('Draft') : c.diagnoses[0] || c.symptoms[0]),
      sub: c.practitioner_name, note: c.encounter_comment })),
    ...procedures.map((r) => {
      const off = r.state === 'cancelled'
      return { key: `p${r.name}`, date: r.start_date, time: procedureTime(r), icon: off ? 'lucide-undo-2' : 'lucide-stethoscope', struck: off,
        tone: off ? 'bg-paper-deep text-ink-mute' : 'bg-apo-soft text-apo', title: join(t('Treatment'), r.procedure_template),
        sub: off ? t('Cancelled') : join(r.state === 'planned' && t('Planned'), usedLine(r.items) || r.by), note: off ? '' : r.notes }
    }),
    ...prescriptions.map((r) => ({ key: `m${r.name}`, date: r.order_date, time: times[r.order_group], icon: 'lucide-pill', tone: 'bg-apo-soft text-apo',
      title: join(t('Prescription'), r.medicine_name), sub: join(dosageLabel(r.dosage), durationLabel(r.period), num(r.quantity)) })),
    ...lab_tests.map((r) => ({ key: `l${r.name}`, date: r.order_date, time: times[r.order_group], icon: 'lucide-flask-conical', tone: 'bg-info-soft text-info',
      title: join(t('Laboratory test'), t(r.test)), sub: r.note || r.practitioner_name })),
    ...vitals.map((v) => ({ key: `v${v.name}`, date: v.signs_date, time: hhmm(v.signs_time), icon: 'lucide-activity', tone: 'bg-warn-soft text-warn', title: t('Vital signs'),
      sub: join(v.temperature && `${v.temperature} °C`, v.pulse && `${v.pulse}/min`, v.bp && `${v.bp} mmHg`, v.weight && `${v.weight} kg`) })),
  ].sort(newestFirst)
}

/** Admission, change of bed and discharge. */
export function stayEvents(s) {
  if (!s.admitted_datetime) return []
  const at = (v) => ({ date: v.slice(0, 10), time: hhmm(v.slice(10)) })
  const beds = s.beds || []
  return [
    ...(s.discharge_datetime ? [{ key: `d${s.name}`, ...at(s.discharge_datetime), icon: 'lucide-door-open', tone: 'bg-paper-deep text-ink-soft',
      title: t('Left hospital'), sub: t('{0} day(s)', s.days) }] : []),
    ...beds.slice(1).filter((b) => b.check_in).map((b, i) => ({ key: `b${s.name}${i}`, ...at(b.check_in), icon: 'lucide-bed-single', tone: 'bg-info-soft text-info',
      title: t('Moved to another bed'), sub: placeOf(b) })),
    { key: `a${s.name}`, ...at(s.admitted_datetime), icon: 'lucide-bed-single', tone: 'bg-info-soft text-info',
      title: t('Admitted to hospital'), sub: join(placeOf(beds[0] || s), s.practitioner_name) },
  ]
}

export const sorted = (events) => [...events].sort(newestFirst)
