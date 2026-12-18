import { createRouter, createWebHistory } from 'vue-router'
import { can, session, loadSession } from './session'

const routes = [
  { path: '/login', name: 'login', component: () => import('./pages/Login.vue'), meta: { public: true } },
  { path: '/', name: 'dashboard', component: () => import('./pages/Dashboard.vue') },
  { path: '/medicines', name: 'medicines', component: () => import('./pages/Medicines.vue') },
  { path: '/medicines/:code', name: 'medicine', component: () => import('./pages/Medicine.vue'), props: true },
  { path: '/give-out', name: 'give-out', component: () => import('./pages/GiveOut.vue') },
  { path: '/patients', name: 'patients', component: () => import('./pages/Patients.vue'), meta: { health: true } },
  { path: '/patients/:name', name: 'patient', component: () => import('./pages/Patient.vue'), props: true, meta: { health: true } },
  { path: '/patient-doctors', name: 'patient-doctors', component: () => import('./pages/PatientDoctors.vue'), meta: { health: true, can: 'patient.assign' } },
  { path: '/consultations', redirect: '/patients' },
  { path: '/consultations/:name', name: 'consultation', component: () => import('./pages/Consultation.vue'), props: true, meta: { health: true } },
  { path: '/procedures', name: 'procedures', component: () => import('./pages/Procedures.vue'), meta: { health: true } },
  { path: '/lab-tests', name: 'lab-tests', component: () => import('./pages/LabTests.vue'), meta: { health: true } },
  { path: '/requests', name: 'requests', component: () => import('./pages/Requests.vue') },
  { path: '/reports', name: 'reports', component: () => import('./pages/Reports.vue') },
  { path: '/admin', name: 'admin', component: () => import('./pages/admin/Centers.vue'), meta: { network: true } },
  { path: '/admin/centers/:name', name: 'admin-center', component: () => import('./pages/admin/Center.vue'), props: true, meta: { network: true } },
  { path: '/admin/staff', name: 'admin-staff', component: () => import('./pages/admin/Staff.vue'), meta: { network: true } },
  { path: '/admin/patients', name: 'admin-patients', component: () => import('./pages/admin/Patients.vue'), meta: { network: true } },
  { path: '/account', name: 'account', component: () => import('./pages/Account.vue') },
  { path: '/notifications', name: 'notifications', component: () => import('./pages/Notifications.vue') },
  { path: '/:pathMatch(.*)*', redirect: () => (session.space === 'network' ? '/admin' : '/') },
]

const router = createRouter({
  history: createWebHistory('/sky-healthcare/'),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

export const home = () => ({ name: session.space === 'network' ? 'admin' : 'dashboard' })

router.beforeEach(async (to) => {
  if (!session.ready) await loadSession()
  if (to.meta.public) return session.user ? home() : true
  if (!session.user) return { name: 'login' }
  // the admin space and a center's pages never mix
  if (!!to.meta.network !== (session.space === 'network')) return home()
  if (to.meta.health && !session.health) return { name: 'dashboard' }
  if (to.meta.can && !can(to.meta.can)) return { name: 'dashboard' }
  return true
})

export default router
