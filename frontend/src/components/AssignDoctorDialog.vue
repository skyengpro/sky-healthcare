<template>
  <Sheet :open="open" :title="doctor ? t('Hand over to another doctor') : t('Assign a doctor')" :message="patientName" icon="lucide-user-round-check" theme="green" size="md"
    @update:open="emit('update:open', $event)">
    <div class="space-y-4">
      <div v-if="!doctors && !error" class="h-11 animate-pulse rounded-[12px] bg-paper-deep" />
      <p v-else-if="doctors && !doctors.length" class="text-[13.5px] text-ink-soft">
        {{ t('This center has no doctor yet. The network administrator gives the Doctor role.') }}
      </p>
      <FormControl v-else-if="doctors" v-model="chosen" type="select" size="lg" variant="outline" :label="t('Doctor')" :options="options" />
      <p class="text-[12.5px] text-ink-mute">{{ t('Only the assigned doctor can edit the patient. Every doctor of the center can still see the file and write a consultation.') }}</p>
      <ErrorMessage :message="error" />
    </div>
    <template #actions>
      <Btn variant="ghost" :label="t('Cancel')" @click="emit('update:open', false)" />
      <Btn variant="primary" icon="lucide-check" :label="t('Save')" :loading="saving" :disabled="!doctors || chosen === (doctor || '')" @click="save" />
    </template>
  </Sheet>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ErrorMessage, FormControl, toast } from 'frappe-ui'
import Sheet from './Sheet.vue'
import Btn from './Btn.vue'
import { get, post } from '@/api'
import { t } from '@/i18n'
import { session } from '@/session'
import { changed, H } from '@/ui'

// doctor: the user the patient is assigned to now, if any
const props = defineProps({ open: Boolean, patient: String, patientName: String, doctor: String })
const emit = defineEmits(['update:open'])
const doctors = ref(null)
const chosen = ref('')
const saving = ref(false)
const error = ref('')

// only the clinic administrator may leave a patient without a doctor
const options = computed(() => [
  ...(session.isAdmin || !props.doctor ? [{ label: t('No doctor yet'), value: '' }] : []),
  ...doctors.value.map((d) => ({ label: d.full_name, value: d.name })),
])

watch(() => props.open, async (open) => {
  if (!open) return
  doctors.value = null
  error.value = ''
  chosen.value = props.doctor || ''
  try {
    // not kept on the device: the answer is only good now, and assigning needs a connection anyway
    const found = (await get(H('patient_assignments'), { search: props.patient }, { keep: false })).doctors
    doctors.value = found
    // a doctor who opens this for a patient nobody has is most likely taking them
    if (!props.doctor && found.some((d) => d.name === session.user.name)) chosen.value = session.user.name
  } catch (e) {
    error.value = e.message
  }
}, { immediate: true })

async function save() {
  error.value = ''
  saving.value = true
  try {
    await post(H('assign_patient'), { patient: props.patient, doctor: chosen.value || null })
    emit('update:open', false)
    toast.success(chosen.value ? t('Doctor assigned') : t('The patient has no doctor now'))
    changed()
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}
</script>
