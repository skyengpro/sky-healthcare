import { reactive } from 'vue'
import { dialog } from 'frappe-ui'
import { ApiError, get, net, clearCache, clearOutbox, flush, keepCopyFor, knownScope, loadOutbox, ready } from './api'
import { prefetch } from './offline/prefetch'
import { idb } from './offline/store'
import { setLanguage, t } from './i18n'
import { opens } from './permissions'

export const session = reactive({
  ready: false,
  user: null,
  // "clinic" (a center's work), "network" (the admin space) or "blocked" (no open center)
  space: 'clinic',
  center: null,
  blocked: '',
  roles: [], // the roles a network administrator can give
  myRoles: [],
  // what this person may do here (sky_healthcare.rbac); the server checks again on every call
  capabilities: [],
  isAdmin: false,
  company: null,
  currency: 'XAF',
  siteName: '',
  health: false,
  practitioner: null,
  options: { categories: [], forms: [], units: [], reasons: [], urgencies: [], genders: [], blood_groups: [], dosages: [], durations: [] },
})

// Logging out needs the server. When it could not be reached, the log out is remembered and finished
// the next time the app can reach the server, before anyone is shown a signed-in screen.
const LOGOUT_PENDING = 'sky_healthcare.logout'
const flag = {
  get: () => {
    try {
      return !!localStorage.getItem(LOGOUT_PENDING)
    } catch {
      return false
    }
  },
  set: (on) => {
    try {
      on ? localStorage.setItem(LOGOUT_PENDING, '1') : localStorage.removeItem(LOGOUT_PENDING)
    } catch {}
  },
}

async function endSession(csrf) {
  try {
    const r = await fetch('/api/method/logout', { method: 'POST', headers: { 'X-Frappe-CSRF-Token': csrf || '' } })
    return r.ok
  } catch {
    return false
  }
}

/** A log out that was cut short by a lost connection: finish it now. True when the person is signed out. */
async function finishLogout() {
  try {
    const r = await fetch('/api/method/sky_healthcare.api.boot', { cache: 'no-store', credentials: 'same-origin', headers: { Accept: 'application/json' } })
    const json = await r.json().catch(() => ({}))
    if (!r.ok || !json.message?.user || (await endSession(json.message.csrf_token))) return flag.set(false) || true
  } catch {}
  return false // the server cannot be reached: the person stays signed out on this device until it can
}

export async function loadSession() {
  await ready
  if (flag.get()) {
    await finishLogout()
    session.user = null
    session.ready = true
    return null
  }
  try {
    const before = await knownScope()
    const boot = await get('boot')
    if (boot?.user) {
      await keepCopyFor(boot, before)
      Object.assign(session, {
        user: boot.user,
        space: boot.space || 'clinic',
        center: boot.center || null,
        blocked: boot.message || '',
        roles: boot.roles || [],
        myRoles: boot.my_roles || [],
        capabilities: boot.capabilities || [],
        isAdmin: !!boot.is_admin,
        company: boot.company,
        currency: boot.currency || 'XAF',
        siteName: boot.site_name,
        options: boot.options,
        health: !!boot.health,
        practitioner: boot.practitioner || null,
      })
      net.csrf = boot.csrf_token
      net.user = boot.user.email || boot.user.name
      net.center = boot.center?.name || null
      net.authNeeded = false
      if (!localStorage.getItem('sky_healthcare.lang') && boot.user.language) setLanguage(boot.user.language)
      // the offline copy and the outbox are for a center's work only
      if (session.space === 'clinic') {
        await loadOutbox(before)
        flush()
        prefetch(session)
      }
    } else {
      session.user = null
    }
  } catch (e) {
    // signed in, but with no access to the app any more: nothing of it stays readable on this device
    if (e instanceof ApiError && e.status === 403) await clearCache()
    session.user = null
  }
  session.ready = true
  return session.user
}

export async function login(usr, pwd) {
  const res = await fetch('/api/method/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({ usr, pwd }),
  })
  if (!res.ok) {
    const json = await res.json().catch(() => ({}))
    throw new Error(res.status === 401 ? 'Wrong email or password.' : json.message || 'Could not log in.')
  }
  flag.set(false)
  await clearCache()
  // the page is reloaded so the session cookie and a fresh CSRF token are used everywhere
  window.location.href = '/sky-healthcare/'
}

export async function logout() {
  flag.set(true)
  await clearOutbox()
  await clearCache()
  await idb.del('meta', 'ids')
  await idb.del('meta', 'scope')
  if (await endSession(net.csrf)) flag.set(false)
  window.location.href = '/sky-healthcare/login'
}

/** Log out, after warning when changes on this device have not been sent (they are lost). */
export function confirmLogout() {
  if (!net.outbox.length) return logout()
  dialog.danger({
    title: t('Log out?'),
    message: t('{0} change(s) on this device are not sent yet. If you log out now, they are lost.', net.outbox.length),
    confirmLabel: t('Log out'),
    onConfirm: logout,
  })
}

export const can = (cap) => session.capabilities.includes(cap)
/** Whether the person follows the requests to give stock out: those who ask, and those who approve. */
export const seesIssues = () => can('issue.request') || can('issue.approve')
export const canOpen = (page, params) => opens(session, page, params)
