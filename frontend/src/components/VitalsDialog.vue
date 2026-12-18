<template>
  <Sheet :open="open" :title="t('Record vital signs')" :message="patientName" icon="lucide-activity" @update:open="emit('update:open', $event)">
    <div class="space-y-4">
      <FormControl v-model="day" type="date" format="D MMM YYYY" :label="t('Date')" size="lg" variant="outline" :max="today()" />
      <div class="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
        <label v-for="v in VITAL_FIELDS" :key="v.key" class="block">
          <span class="text-[12px] text-ink-mute">{{ t(v.label) }}</span>
          <span class="relative mt-1 block">
            <input v-model="vitals[v.key]" inputmode="decimal" :placeholder="v.hint"
              class="h-11 w-full rounded-[12px] border border-line bg-card px-3 pr-11 text-[14px] text-ink tabular outline-none transition placeholder:text-ink-faint focus:border-apo-mid focus:ring-4 focus:ring-apo/10" />
            <span class="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[11px] text-ink-mute">{{ v.unit }}</span>
          </span>
        </label>
      </div>
      <p v-if="error" class="flex items-center gap-2 rounded-[12px] bg-alert-soft px-3.5 py-2.5 text-[13px] text-alert">
        <span class="lucide-circle-alert size-4 shrink-0" />{{ error }}
      </p>
    </div>
    <template #actions>
      <Btn variant="ghost" :label="t('Cancel')" @click="emit('update:open', false)" />
      <Btn variant="primary" icon="lucide-check" :label="t('Save')" :loading="saving" @click="save" />
    </template>
  </Sheet>
</template>

<script setup>
import { reactive, ref, watch } from 'vue'
import { FormControl } from 'frappe-ui'
import Sheet from './Sheet.vue'
import Btn from './Btn.vue'
import { write } from '@/api'
import { saved } from '@/offline/notify'
import { t } from '@/i18n'
import { today } from '@/format'
import { blankVitals, VITAL_FIELDS } from '@/care'
import { changed, H } from '@/ui'

const props = defineProps({ open: Boolean, patient: String, patientName: String })
const emit = defineEmits(['update:open'])
const vitals = reactive(blankVitals())
const day = ref(today())
const saving = ref(false)
const error = ref('')

watch(() => props.open, (open) => {
  if (!open) return
  Object.assign(vitals, blankVitals())
  day.value = today()
  error.value = ''
})

async function save() {
  error.value = ''
  const typed = Object.entries(vitals).filter(([, v]) => String(v).trim() !== '')
  if (!typed.length) return (error.value = t('Please enter at least one vital sign'))
  const wrong = typed.find(([, v]) => !(Number(String(v).replace(',', '.')) > 0))
  if (wrong) return (error.value = t('{0} must be a number above 0', t(VITAL_FIELDS.find((f) => f.key === wrong[0]).label)))
  saving.value = true
  try {
    const res = await write(H('save_vitals'), { patient: props.patient, date: day.value, vitals: Object.fromEntries(typed) }, t('Record vital signs'),
      { summary: props.patientName, meta: { patient_name: props.patientName } })
    emit('update:open', false)
    saved(res, t('Vital signs recorded'))
    changed()
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}
</script>
