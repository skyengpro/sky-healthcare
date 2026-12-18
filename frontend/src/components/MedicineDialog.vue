<template>
  <Sheet v-model:open="ui.medicine.open" :title="t(editing ? words.edit : words.title)"
    :message="editing ? '' : t(words.intro)"
    :icon="consumable ? 'lucide-package' : 'lucide-pill'" theme="green" size="2xl">
    <form class="grid grid-cols-2 items-start gap-x-3 gap-y-4 sm:gap-x-4" @submit.prevent="save">
      <FormControl variant="outline" v-model="form.name" class="col-span-2" :label="t(words.name)" required size="lg"
        :placeholder="t(words.example)" />
      <div>
        <FormControl variant="outline" v-model="form.category" type="select" :options="opt(categories)" :label="t('Category')"
          required size="lg" :placeholder="t('Choose…')" />
        <div v-if="!newCat.open && !delCat.confirm" class="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1">
          <button type="button" class="inline-flex items-center gap-1 text-[12.5px] font-medium text-apo hover:underline" @click="newCat.open = true">
            <span class="lucide-plus size-3.5" />{{ t('New category') }}
          </button>
          <button v-if="can('catalogue.delete') && form.category" type="button"
            class="inline-flex items-center gap-1 text-[12.5px] font-medium text-alert hover:underline" @click="delCat.confirm = true">
            <span class="lucide-trash-2 size-3.5" />{{ t('Delete this category') }}
          </button>
        </div>
        <div v-else-if="delCat.confirm" class="mt-2 rounded-[10px] border border-alert/20 bg-card p-3 text-[13px] text-ink">
          <p>{{ t('Delete the category {0}? This only works if nothing uses it.', form.category) }}</p>
          <div class="mt-2 flex gap-2">
            <Btn size="sm" variant="danger" :label="t('Delete')" :loading="delCat.saving" @click="deleteCategory" />
            <Btn size="sm" variant="ghost" :label="t('Cancel')" @click="delCat.confirm = false" />
          </div>
        </div>
        <div v-else ref="catBox" class="mt-2 flex items-start gap-2">
          <FormControl variant="outline" v-model="newCat.name" class="min-w-0 flex-1" :placeholder="t('Category name')"
            @keydown.enter.prevent="addCategory" />
          <Btn size="sm" variant="primary" :label="t('Add')" :loading="newCat.saving" @click="addCategory" />
          <Btn size="sm" variant="ghost" :label="t('Cancel')" @click="newCat.open = false" />
        </div>
      </div>
      <FormControl v-if="!consumable" variant="outline" v-model="form.form" type="select" :options="opt(session.options.forms)" :label="t('Dosage form')"
        size="lg" :placeholder="t('Choose…')" />
      <FormControl variant="outline" v-model="form.strength" :label="consumable ? t('Size or reference') : t('Strength')" size="lg" :placeholder="consumable ? t('e.g. Size M, 5 ml') : t('e.g. 500mg')" />
      <FormControl variant="outline" v-model="form.unit" type="select" :options="opt(units)" :label="t('Counted in')" required
        size="lg" :disabled="editing" :description="editing ? '' : t('The unit you count when giving out.')" />
      <FormControl variant="outline" v-model="form.minimum" type="number" min="0" :label="t('Minimum stock (alert level)')" size="lg"
        :description="t('You are alerted when stock falls to this level.')" />
      <FormControl variant="outline" v-model="form.location" :label="t('Storage location')" size="lg" :placeholder="t('e.g. Shelf A2')" />

      <template v-if="!editing && can('stock.receive')">
        <div class="col-span-2 mt-1 flex items-center gap-3">
          <div class="h-px flex-1 bg-outline-gray-1" />
          <span class="text-xs font-medium uppercase tracking-wide text-ink-gray-5">{{ t('Starting stock (optional)') }}</span>
          <div class="h-px flex-1 bg-outline-gray-1" />
        </div>
        <FormControl variant="outline" v-model="form.qty" type="number" min="0" :label="t('Quantity received')" size="lg" />
        <FormControl variant="outline" v-model="form.price" type="number" min="0" :label="t('Price per unit ({0})', session.currency)" size="lg" />
        <FormControl variant="outline" v-model="form.date" type="date" format="D MMM YYYY" :placeholder="t('Select a date')" :label="t('Date received')" size="lg" :max="today()"
          class="col-span-2 sm:col-span-1" />
        <FormControl variant="outline" v-model="form.expiry" type="date" format="D MMM YYYY" :placeholder="t('Select a date')" :label="consumable ? t('Expiry date (if any)') : t('Expiry date')" size="lg" :min="form.date"
          :required="!consumable && Number(form.qty) > 0" class="col-span-2 sm:col-span-1" />
      </template>
      <ErrorMessage class="col-span-2" :message="error" />
    </form>
    <template #actions>
        <Btn variant="ghost" :label="t('Cancel')" @click="ui.medicine.open = false" />
        <Btn variant="primary" :label="editing ? t('Save changes') : t(words.add)" :loading="saving" icon="lucide-check" @click="save" />
    </template>
  </Sheet>
</template>

<script setup>
import Sheet from './Sheet.vue'
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ErrorMessage, FormControl, toast, dialog } from 'frappe-ui'
import Btn from './Btn.vue'
import { get, post, write, ApiError } from '@/api'
import { saved } from '@/offline/notify'
import { t } from '@/i18n'
import { num, today } from '@/format'
import { can, session } from '@/session'
import { kindOf, OPTIONS, WORDS } from '@/kinds'
import { ui, changed, openAddStock } from '@/ui'

const router = useRouter()
const editing = computed(() => !!ui.medicine.code)
const consumable = computed(() => ui.medicine.kind === 'consumable')
const words = computed(() => WORDS[ui.medicine.kind])
const categories = computed(() => session.options[OPTIONS[ui.medicine.kind].categories] || [])
const units = computed(() => session.options[OPTIONS[ui.medicine.kind].units] || [])
const blank = () => ({ name: '', category: null, form: consumable.value ? '' : 'Tablet', strength: '', unit: consumable.value ? 'Nos' : 'Tablet', minimum: 20, location: '',
  qty: '', price: '', date: today(), expiry: '' })
const form = reactive(blank())
const saving = ref(false)
const error = ref('')
const newCat = reactive({ open: false, name: '', saving: false })
const delCat = reactive({ confirm: false, saving: false })
const catBox = ref(null)
watch(() => newCat.open, async (open) => {
  if (!open) return
  await nextTick()
  // the sheet restores focus to itself when its content changes, so focus after that
  setTimeout(() => catBox.value?.querySelector('input')?.focus(), 80)
})
const opt = (list) => (list || []).map((v) => ({ label: t(v), value: v }))

watch(() => ui.medicine.open, async (open) => {
  if (!open) return
  Object.assign(form, blank())
  error.value = ''
  Object.assign(newCat, { open: false, name: '', saving: false })
  Object.assign(delCat, { confirm: false, saving: false })
  if (ui.medicine.code) {
    const m = await get('medicine', { code: ui.medicine.code })
    ui.medicine.kind = kindOf(m)
    Object.assign(form, { name: m.name, category: m.category, form: m.form, strength: m.strength, unit: m.unit,
      minimum: m.minimum, location: m.location })
  }
})

async function addCategory() {
  const name = newCat.name.trim()
  if (!name) return
  newCat.saving = true
  try {
    const r = await write('add_category', { name, kind: ui.medicine.kind }, t('New category'), { summary: name, stub: () => ({ name, created: true }) })
    session.options[OPTIONS[ui.medicine.kind].categories] = [...new Set([...categories.value, r.name])].sort((a, b) => a.localeCompare(b))
    form.category = r.name
    Object.assign(newCat, { open: false, name: '' })
    if (r.queued) saved(r)
    else toast.success(r.created ? t('Category added') : t('This category already exists'), { description: r.name })
  } catch (e) {
    toast.error(e.message)
  } finally {
    newCat.saving = false
  }
}

async function deleteCategory() {
  const name = form.category
  delCat.saving = true
  try {
    await post('delete_category', { name })
    session.options[OPTIONS[ui.medicine.kind].categories] = categories.value.filter((c) => c !== name)
    form.category = null
    delCat.confirm = false
    toast.success(t('Category deleted'), { description: name })
  } catch (e) {
    toast.error(e.message)
    delCat.confirm = false
  } finally {
    delCat.saving = false
  }
}

async function save() {
  error.value = ''
  if (!form.name.trim()) return (error.value = t(words.value.nameMissing))
  if (!form.category) return (error.value = t('Please choose a category.'))
  if (!editing.value && Number(form.qty) > 0) {
    if (!consumable.value && !form.expiry) return (error.value = t('Please enter the expiry date.'))
    if (form.expiry && form.expiry <= form.date) return (error.value = t('The expiry date must be after the date received.'))
  }
  saving.value = true
  let known
  try {
    if (!editing.value) {
      // the same name as a medicine already on the list (also checked offline, against the copy on this device)
      known = ((await get('medicines').catch(() => [])) || []).find((m) => m.name.trim().toLowerCase() === form.name.trim().toLowerCase())
      if (known) throw new ApiError('', 417, 'DuplicateEntryError')
    }
    const res = await write('save_medicine', { ...form, expiry: form.expiry || undefined, kind: ui.medicine.kind, code: ui.medicine.code || undefined }, t(editing.value ? words.value.edit : words.value.new),
      { creates: editing.value ? undefined : 'medicine', idField: 'code', summary: form.name })
    ui.medicine.open = false
    if (editing.value) saved(res, t(words.value.updated))
    else saved(res, t(words.value.added), Number(form.qty) > 0 ? t('{0} {1} in stock', num(form.qty), t(form.unit)) : '')
    changed()
    if (!editing.value) router.push({ name: 'medicine', params: { code: res.code } })
  } catch (e) {
    if (e instanceof ApiError && e.type === 'DuplicateEntryError' && can('stock.receive')) {
      ui.medicine.open = false
      dialog.confirm({
        title: t(WORDS[known ? kindOf(known) : ui.medicine.kind].exists),
        message: t('{0} is already in your list. Do you want to add stock to it instead?', form.name),
        confirmLabel: t('Add stock'),
        onConfirm: () => openAddStock(known?.code || form.name.trim(), known ? kindOf(known) : ui.medicine.kind),
      })
    } else error.value = e.message || t(WORDS[ui.medicine.kind].exists)
  } finally {
    saving.value = false
  }
}
</script>
