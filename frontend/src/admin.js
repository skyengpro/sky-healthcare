// The network admin space: health centers, their wards and beds, and the people who work there.
export const N = (m) => `sky_healthcare.network.${m}`

// Labels for the roles the server lets the admin give (boot.roles). An unknown role shows its own name.
const ROLE_INFO = {
  'Clinic Doctor': { label: 'Doctor', text: 'Sees every patient of the center, writes consultations, edits the patients assigned to them.' },
  'Clinic Nurse': { label: 'Nurse', text: 'Registers patients, records vital signs, treatments and hospital stays.' },
  'Clinic Stock Manager': { label: 'Stock manager', text: 'Adds and gives out stock, keeps the medicine list. Sees no patient.' },
  'Clinic Admin': { label: 'Center manager', text: 'Approves medical requests and chooses the doctor of each patient. Sees no patient file.' },
}
export const roleLabel = (role) => ROLE_INFO[role]?.label || role
export const roleText = (role) => ROLE_INFO[role]?.text || ''

/** A center manager who moves manages the new center only if the admin confirms it. The server checks it too. */
export const needsManagerConfirm = (person, form) =>
  !!person?.center && !!form.center && form.center !== person.center &&
  person.roles.includes('Clinic Admin') && form.roles.includes('Clinic Admin')
