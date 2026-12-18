<template>
  <Sheet :open="open" :title="t('Keep {0} in hospital', patientName)" icon="lucide-bed-single" @update:open="emit('update:open', $event)">
    <p v-if="!net.online" class="flex items-center gap-2 rounded-[12px] bg-warn-soft px-3.5 py-2.5 text-[13px] text-warn">
      <span class="lucide-wifi-off size-4 shrink-0" />{{ t('An admission needs the internet. Connect, then try again.') }}
    </p>
    <form v-else class="space-y-5" @submit.prevent="save">
      <FormControl v-model="form.consultation" type="select" :label="t('After the consultation of')" size="lg" variant="outline" :options="options" />
      <div>
        <div class="mb-2 text-[13px] font-semibold text-ink">{{ t('Free bed') }}</div>
        <div v-if="!wards" class="h-20 animate-pulse rounded-[12px] bg-paper" />
        <p v-else-if="!wards.length" class="rounded-[12px] bg-paper px-3.5 py-3 text-[13px] text-ink-mute">
          {{ t('No free bed in this center. The network administrator adds wards and beds.') }}
        </p>
        <div v-else class="max-h-64 space-y-3 overflow-y-auto">
          <div v-for="w in wards" :key="w.name">
            <p class="eyebrow mb-1.5">{{ w.label }}</p>
            <div class="flex flex-wrap gap-1.5">
              <button v-for="b in w.beds" :key="b.name" type="button" class="inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-[13px] font-medium transition"
                :class="form.bed === b.name ? 'border-apo bg-apo text-on-apo' : 'border-line bg-card text-ink-soft hover:border-line-strong'"
                :aria-pressed="form.bed === b.name" @click="form.bed = b.name">
                <span class="lucide-bed-single size-3.5" />{{ b.label }}
              </button>
            </div>
          </div>
        </div>
      </div>
      <div class="grid gap-4 sm:grid-cols-2">
        <FormControl v-model="form.admitted_at" type="datetime-local" :label="t('Admitted on')" size="lg" variant="outline" :max="nowLocal()" />
        <FormControl v-model="form.expected_days" type="number" :label="t('Expected stay (days)')" size="lg" variant="outline" min="1" max="365" />
      </div>
      <FormControl v-model="form.note" type="textarea" :label="t('Instructions for the team')" size="lg" variant="outline" />
      <p v-if="error" class="flex items-center gap-2 rounded-[12px] bg-alert-soft px-3.5 py-2.5 text-[13px] text-alert">
        <span class="lucide-circle-alert size-4 shrink-0" />{{ error }}
      </p>
    </form>
    <template #actions>
      <Btn variant="ghost" :label="t('Cancel')" @click="emit('update:open', false)" />
      <Btn variant="primary" icon="lucide-bed-single" :label="t('Admit')" :loading="saving" :disabled="!net.online || !form.bed || !form.consultation" @click="save" />
    </template>
  </Sheet>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { FormControl, toast } from 'frappe-ui'
import Sheet from './Sheet.vue'
import Btn from './Btn.vue'
import { get, net, post } from '@/api'
import { t } from '@/i18n'
import { changed, I } from '@/ui'
import { date, nowLocal } from '@/format'

const props = defineProps({ open: Boolean, consultations: { type: Array, default: () => [] }, selected: String, patientName: String })
const emit = defineEmits(['update:open'])
const form = reactive({})
const options = computed(() => props.consultations.map((c) => ({
  value: c.name, label: [date(c.encounter_date), c.time, c.diagnoses[0] || c.symptoms[0], c.practitioner_name].filter(Boolean).join(' · '),
})))
const wards = ref(null)
const saving = ref(false)
const error = ref('')

watch(() => props.open, async (open) => {
  if (!open) return
  const choice = props.consultations.find((c) => c.name === props.selected) || props.consultations[0]
  Object.assign(form, { consultation: choice?.name, bed: null, admitted_at: nowLocal(), expected_days: '', note: '' })
  error.value = ''
  wards.value = null
  if (!net.online) return
  try {
    wards.value = await get(I('free_beds'))
  } catch (e) {
    error.value = e.message
    wards.value = []
  }
})

async function save() {
  error.value = ''
  if (!form.bed) return (error.value = t('Please choose a free bed'))
  saving.value = true
  try {
    await post(I('admit'), {
      consultation: form.consultation, bed: form.bed, admitted_at: form.admitted_at ? form.admitted_at.replace('T', ' ') : undefined,
      expected_days: form.expected_days || undefined, note: form.note || undefined,
    })
    toast.success(t('{0} is admitted', props.patientName))
    emit('update:open', false)
    changed()
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}
</script>
