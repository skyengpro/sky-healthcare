// The network admin space: health centers, their wards and beds, and the people who work there.
export const N = (m) => `sky_healthcare.network.${m}`

// Labels for the roles the server lets the admin give (boot.roles). An unknown role shows its own name.
const ROLE_INFO = {
  'Clinic Staff': { label: 'Staff', text: 'Adds and gives out stock, sends requests, cares for patients.' },
  'Clinic Admin': { label: 'Center manager', text: "Also approves the center's medical requests." },
}
export const roleLabel = (role) => ROLE_INFO[role]?.label || role
export const roleText = (role) => ROLE_INFO[role]?.text || ''
