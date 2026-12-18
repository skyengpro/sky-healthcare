// Which buttons a record shows. The server decides (can_edit, can_decide) and checks again on every call.

/** The server says who may decide each request: never its author, and a doctor or a stock manager for an admin's. */
export const decidable = (request) => request.state === 'pending' && !!request.can_decide

/**
 * Whether the patient's file can be edited. A patient registered on this device and not sent yet has no
 * answer from the server: the doctor who registers them becomes their doctor, so a doctor may edit them.
 */
export const patientEditable = (patient, isDoctor) =>
  patient.can_edit ?? (String(patient.name).startsWith('local:') && isDoctor)

/**
 * The capabilities (sky_healthcare.rbac) that open each page: holding one of them is enough. A page that is
 * not listed is open to everyone in the center. The router and every menu read this table.
 */
const CARE_LISTS = ['patient.read', 'treatment_type.edit']
export const PAGES = {
  medicines: ['stock.read'],
  medicine: ['stock.read'],
  'give-out': ['issue.request'],
  requests: ['purchase.request'],
  reports: ['stock.read'],
  patients: ['patient.read'],
  patient: ['patient.read'],
  consultation: ['patient.read'],
  'patient-doctors': ['patient.assign'],
  procedures: CARE_LISTS,
  'lab-tests': CARE_LISTS,
}
// pages that exist only with Frappe Health on the site
export const CARE_PAGES = ['patients', 'patient', 'consultation', 'patient-doctors', 'procedures', 'lab-tests']

/** Whether the person can open a page. `s` is the session: its capabilities, and `health`. */
export function opens(s, page, params = {}) {
  if (CARE_PAGES.includes(page) && !s.health) return false
  const needed = page === 'consultation' && params.name === 'new' ? ['consultation.write'] : PAGES[page]
  return !needed || needed.some((cap) => s.capabilities.includes(cap))
}
