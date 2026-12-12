// "Install the app" on the home screen. Chromium browsers offer it once, early (beforeinstallprompt), often
// before any page is shown, so the offer is caught here at start and kept for the banner and the Account page.
// The offer does not always come: Safari never sends it (iPhone, iPad, Mac), and Chrome holds it back when it
// judges the page not engaging enough yet, or when the app is already installed. Then "Install" opens a
// step-by-step guide to the browser's own menu instead (InstallGuide.vue), so the button never leads nowhere.
import { computed, reactive } from 'vue'

const ua = navigator.userAgent
const standalone = () => window.matchMedia?.('(display-mode: standalone)').matches || window.navigator.standalone === true
const ios = /iphone|ipad|ipod/i.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
// Safari on a Mac never sends the offer either: since Safari 17 it is File > Add to Dock.
const macSafari = !ios && /macintosh/i.test(ua) && /safari/i.test(ua) && !/chrome|chromium|crios|edg|firefox|fxios|opr/i.test(ua)
const android = /android/i.test(ua)
// Phones and tablets alike: the banner shows on touch screens, whatever their width, offer or not.
const touch = !!window.matchMedia?.('(pointer: coarse)').matches || ios || android

export const install = reactive({
  offer: null, // the browser's install prompt, when it gave one
  installed: standalone(),
  dismissed: false, // closed with X: hidden until the page is loaded again
  // Browsers install only from https (or localhost): the guide says so rather than steps that cannot work.
  secure: window.isSecureContext !== false,
  guideOpen: false,
})

window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault() // keep it for our own button instead of the browser's mini bar
  install.offer = e
})
window.addEventListener('appinstalled', () => Object.assign(install, { installed: true, offer: null }))

// Which guide fits this device when the browser sent no offer.
export const guideKind = ios ? 'ios' : macSafari ? 'mac' : android ? 'android' : 'browser'

/** Show the banner: not installed yet, on a phone or tablet (or the browser offered it), and not closed on this page. */
export const showInstall = computed(() => !install.installed && (install.offer || touch) && !install.dismissed)

// The "Install" button: the browser's own prompt when it sent one, else the guide for this device.
export function startInstall() {
  if (install.offer) return installApp()
  install.guideOpen = true
}

export async function installApp() {
  const offer = install.offer
  if (!offer) return false
  offer.prompt()
  const { outcome } = await offer.userChoice.catch(() => ({ outcome: 'dismissed' }))
  install.offer = null
  if (outcome === 'accepted') install.installed = true
  return outcome === 'accepted'
}

// the banner comes back on the next load: installing is what makes the app work offline, so it keeps asking
export function dismissInstall() {
  install.dismissed = true
}
