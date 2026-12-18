// The menus. Each shows only the pages the person can open (see permissions.js).
import { opens } from './permissions.js'

const MENU = [
  { label: 'Stock', items: [
    { name: 'dashboard', to: '/', label: 'Dashboard', short: 'Home', icon: 'lucide-layout-grid', exact: true },
    { name: 'medicines', to: '/medicines', label: 'Medicines / consumables', short: 'Stock', icon: 'lucide-pill' },
    { name: 'give-out', to: '/give-out', label: 'Give out stock', short: 'Give out', icon: 'lucide-hand-heart' },
    { name: 'requests', to: '/requests', label: 'Medical requests', short: 'Requests', icon: 'lucide-clipboard-list' },
    { name: 'reports', to: '/reports', label: 'Reports', short: 'Reports', icon: 'lucide-chart-no-axes-column' },
  ] },
  { label: 'Care', items: [
    { name: 'patients', to: '/patients', label: 'Patients', short: 'Patients', icon: 'lucide-users-round' },
    { name: 'patient-doctors', to: '/patient-doctors', label: 'Patient doctors', short: 'Doctors', icon: 'lucide-user-round-check' },
    { name: 'procedures', to: '/procedures', label: 'Treatment types', icon: 'lucide-list-checks' },
    { name: 'lab-tests', to: '/lab-tests', label: 'Laboratory tests', icon: 'lucide-flask-conical' },
  ] },
]
const ITEMS = Object.fromEntries(MENU.flatMap((s) => s.items).map((i) => [i.name, i]))

/** The desktop sidebar. */
export const sections = (s) =>
  MENU.map((g) => ({ ...g, items: g.items.filter((i) => opens(s, i.name)) })).filter((g) => g.items.length)

/**
 * The phone tab bar, five places at most. The big middle button is the person's most frequent task:
 * registering a patient, or recording stock that leaves the store. Someone who does neither has no big button.
 */
export function tabs(s) {
  const names =
    s.health && s.capabilities.includes('patient.create') ? ['dashboard', 'medicines', 'new-patient', 'patients', 'requests']
    : opens(s, 'give-out') ? ['dashboard', 'medicines', 'give-out', 'requests', 'reports']
    : ['dashboard', 'medicines', 'requests', 'patient-doctors', 'reports']
  return names
    .filter((n) => n === 'new-patient' || opens(s, n))
    .map((n) => (n === 'new-patient' ? { name: n, to: '#new-patient', short: 'New patient', icon: 'lucide-user-plus', primary: true } : { ...ITEMS[n], primary: n === 'give-out' }))
}

/** Pages the phone tab bar has no room for. The phone's account menu and the Account page list them. */
export function morePages(s) {
  const shown = tabs(s).map((i) => i.name)
  return sections(s).flatMap((g) => g.items).filter((i) => !shown.includes(i.name))
}
