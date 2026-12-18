// Shared dialog state, so any page can open "Add stock", "New medicine" or "Medical request",
// and a counter pages watch to reload after a stock change.
import { reactive } from 'vue'

export const ui = reactive({
  version: 0,
  addStock: { open: false, medicine: null, kind: 'medicine' },
  medicine: { open: false, code: null, kind: 'medicine' },
  request: { open: false, medicine: null, qty: null, doc: null },
  sync: { open: false },
  patient: { open: false, name: null },
  template: { open: false, name: null },
  procedure: { open: false, patient: null, template: null, serviceRequest: null },
  cancelProc: { open: false, procedure: null },
})

export const changed = () => ui.version++
export const openAddStock = (medicine = null, kind = 'medicine') => Object.assign(ui.addStock, { open: true, medicine, kind })
export const openMedicine = (code = null, kind = 'medicine') => Object.assign(ui.medicine, { open: true, code, kind })
export const openRequest = (medicine = null, qty = null) => Object.assign(ui.request, { open: true, medicine, qty, doc: null })
export const viewRequest = (doc) => Object.assign(ui.request, { open: true, medicine: null, qty: null, doc })
export const openPatient = (name = null) => Object.assign(ui.patient, { open: true, name })
export const openTemplate = (name = null) => Object.assign(ui.template, { open: true, name })
export const openProcedure = (patient = null, template = null, serviceRequest = null) => Object.assign(ui.procedure, { open: true, patient, template, serviceRequest })
export const openCancelProcedure = (procedure) => Object.assign(ui.cancelProc, { open: true, procedure })
// Frappe Health methods
export const H = (m) => `sky_healthcare.health.${m}`
// laboratory tests
export const L = (m) => `sky_healthcare.lab.${m}`
// hospital stays (online only)
export const I = (m) => `sky_healthcare.inpatient.${m}`
