// Which buttons a record shows. The server decides (can_edit, can_decide) and checks again on every call.

/** The server says who may decide each request: never its author, and a doctor or a stock manager for an admin's. */
export const decidable = (request) => request.state === 'pending' && !!request.can_decide

/**
 * Whether the patient's file can be edited. A patient registered on this device and not sent yet has no
 * answer from the server: the doctor who registers them becomes their doctor, so a doctor may edit them.
 */
export const patientEditable = (patient, isDoctor) =>
  patient.can_edit ?? (String(patient.name).startsWith('local:') && isDoctor)
