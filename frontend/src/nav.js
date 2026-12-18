// Pages that are not in the phone tab bar. The phone's account menu and the Account page list them.
export const morePages = (s) => [
  ...(s.health ? [{ name: 'reports', label: 'Reports', icon: 'lucide-chart-no-axes-column' }] : []),
  { name: 'give-out', label: 'Give out stock', icon: 'lucide-hand-heart' },
  ...(s.health && s.capabilities.includes('patient.assign') ? [{ name: 'patient-doctors', label: 'Patient doctors', icon: 'lucide-user-round-check' }] : []),
  ...(s.health ? [{ name: 'procedures', label: 'Treatment types', icon: 'lucide-list-checks' }, { name: 'lab-tests', label: 'Laboratory tests', icon: 'lucide-flask-conical' }] : []),
]
