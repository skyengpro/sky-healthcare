<template>
  <Sheet v-model:open="ui.addStock.open" :title="t('Add stock')" :message="t('Record medicines or consumables that have arrived at the clinic.')"
    icon="lucide-package-plus" theme="green" size="lg">
    <form class="grid grid-cols-2 gap-4" @submit.prevent="save">
      <div class="col-span-2 grid items-start gap-4 sm:grid-cols-[170px_minmax(0,1fr)]">
        <FormControl variant="outline" :model-value="kind" type="select" :label="t('Entry')" required size="lg"
          :options="KINDS.map((k) => ({ label: t(k.label), value: k.value }))" @update:model-value="chooseKind" />
        <MedicinePicker :key="kind" v-model="form.medicine" :kind="kind" :label="t('Name')" required @select="(m) => (picked = m)" />
        <p v-if="picked" class="-mt-2 text-sm text-ink-gray-5 sm:col-start-2">
          {{ t('Currently in stock: {0} {1}', num(picked.stock), t(picked.unit)) }}
        </p>
      </div>
      <FormControl variant="outline" v-model="form.qty" type="number" min="1" :label="t('Quantity received')" required size="lg" />
      <FormControl variant="outline" v-model="form.price" type="number" min="0" :label="t('Price per unit ({0})', session.currency)" size="lg" />
      <FormControl variant="outline" v-model="form.date" type="date" format="D MMM YYYY" :placeholder="t('Select a date')" :label="t('Date received')" required size="lg" :max="today()" />
      <FormControl variant="outline" v-model="form.expiry" type="date" format="D MMM YYYY" :placeholder="t('Select a date')" :label="expiryNeeded ? t('Expiry date') : t('Expiry date (if any)')" :required="expiryNeeded" size="lg" :min="form.date" />
      <FormControl variant="outline" v-model="form.lot" class="col-span-2" :label="t('Lot / batch number (optional)')"
        :description="t('As printed on the box. Leave empty to number it automatically.')" size="lg" />
      <ErrorMessage class="col-span-2" :message="error" />
    </form>
    <template #actions>
        <Btn variant="ghost" :label="t('Cancel')" @click="ui.addStock.open = false" />
        <Btn variant="primary" :label="t('Add stock')" :loading="saving" icon="lucide-check" @click="save" />
    </template>
  </Sheet>
</template>

<script setup>
import Sheet from './Sheet.vue'
import { computed, reactive, ref, watch } from 'vue'
import { ErrorMessage, FormControl, toast } from 'frappe-ui'
import Btn from './Btn.vue'
import MedicinePicker from './MedicinePicker.vue'
import { write } from '@/api'
import { t } from '@/i18n'
import { saved } from '@/offline/notify'
import { num, today } from '@/format'
import { session } from '@/session'
import { KINDS, needsExpiry, WORDS } from '@/kinds'
import { ui, changed } from '@/ui'

const blank = () => ({ medicine: ui.addStock.medicine, qty: '', price: '', date: today(), expiry: '', lot: '' })
const form = reactive(blank())
const kind = ref('medicine')
const picked = ref(null)
const expiryNeeded = computed(() => needsExpiry(picked.value, kind.value))
const saving = ref(false)
const error = ref('')

watch(() => ui.addStock.open, (open) => {
  if (open) {
    kind.value = ui.addStock.kind
    picked.value = null
    Object.assign(form, blank())
    error.value = ''
  }
})

// the names proposed beside belong to the chosen kind, so a name of the other kind is cleared
function chooseKind(value) {
  if (!value || value === kind.value) return
  kind.value = value
  form.medicine = null
  picked.value = null
  error.value = ''
}

async function save() {
  error.value = ''
  if (!form.medicine) return (error.value = t(WORDS[kind.value].choose))
  if (!(Number(form.qty) > 0)) return (error.value = t('Please enter a quantity above 0.'))
  if (expiryNeeded.value && !form.expiry) return (error.value = t('Please enter the expiry date.'))
  if (form.expiry && form.expiry <= form.date) return (error.value = t('The expiry date must be after the date received.'))
  saving.value = true
  try {
    const name = picked.value?.name || form.medicine
    const res = await write('add_stock', { ...form, expiry: form.expiry || undefined }, t('Add stock'), { summary: `${name} × ${num(form.qty)}`, meta: { medicine_name: name } })
    ui.addStock.open = false
    saved(res, t('Stock added'), `${num(form.qty)} × ${name}`)
    changed()
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}
</script>
