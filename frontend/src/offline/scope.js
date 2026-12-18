// Whose data the copy on this device is: which person, working in which center, with which rights.
// The copy is only good for that. The app compares it with the server's answer each time it starts.

export const scopeOf = (boot) =>
  boot?.user
    ? { user: boot.user.email || boot.user.name, center: boot.center?.name || null, capabilities: [...(boot.capabilities || [])].sort() }
    : null

/** Whether the copy kept under `before` may stay when the person now has `now`. Any difference refuses it. */
export const sameScope = (before, now) =>
  !!before && !!now && before.user === now.user && before.center === now.center && before.capabilities.join() === now.capabilities.join()
