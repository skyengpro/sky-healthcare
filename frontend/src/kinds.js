// The store holds medicines and consumables (gloves, syringes, gauze). Both are stocked the same way; a consumable
// may have no expiry date and is never prescribed. A row saved on the device before consumables existed has no kind.
export const kindOf = (m) => m?.kind || 'medicine'
export const needsExpiry = (m, kind = kindOf(m)) => kind === 'medicine' || !!m?.needs_expiry

export const KINDS = [
  { value: 'medicine', label: 'Medicine', plural: 'Medicines', icon: 'lucide-pill' },
  { value: 'consumable', label: 'Consumable', plural: 'Consumables', icon: 'lucide-package' },
]

// where the boot answer keeps the choices of each kind
export const OPTIONS = {
  medicine: { categories: 'categories', units: 'units' },
  consumable: { categories: 'consumable_categories', units: 'consumable_units' },
}

// the words of each kind, in English: t() translates them
export const WORDS = {
  medicine: {
    new: 'New medicine', edit: 'Edit medicine', add: 'Add medicine', title: 'Add a new medicine', name: 'Medicine name', example: 'e.g. Paracetamol 500mg',
    intro: 'Add the medicine to your list and, if you have it, its first stock.', nameMissing: 'Please enter the medicine name.', choose: 'Please choose a medicine.',
    added: 'Medicine added', updated: 'Medicine updated', exists: 'This medicine already exists', search: 'Search a medicine…', none: 'No medicine found',
  },
  consumable: {
    new: 'New consumable', edit: 'Edit consumable', add: 'Add consumable', title: 'Add a new consumable', name: 'Consumable name', example: 'e.g. Examination gloves',
    intro: 'Add the consumable to your list and, if you have it, its first stock.', nameMissing: 'Please enter the consumable name.', choose: 'Please choose a consumable.',
    added: 'Consumable added', updated: 'Consumable updated', exists: 'This consumable already exists', search: 'Search a consumable…', none: 'No consumable found',
  },
  any: { choose: 'Please choose a product.', search: 'Search a medicine or consumable…', none: 'Nothing found' },
}
