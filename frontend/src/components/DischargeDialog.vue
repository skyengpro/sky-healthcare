<template>
  <Sheet :open="open" :title="t('Discharge {0}', stay?.patient_name)" icon="lucide-door-open" @update:open="emit('update:open', $event)">
    <div class="space-y-4">
      <p v-if="!net.online" class="flex items-center gap-2 rounded-[12px] bg-warn-soft px-3.5 py-2.5 text-[13px] text-warn">
        <span class="lucide-wifi-off size-4 shrink-0" />{{ t('A discharge needs the internet. Connect, then try again.') }}
      </p>
      <p class="text-[13.5px] text-ink-soft">
        {{ t('The patient leaves now, after {0} day(s). The bed becomes free.', stay?.days) }}
      </p>
      <div v-if="pending.length" class="rounded-[14px] border border-warn/20 bg-warn-soft p-3.5 text-warn">
        <p class="flex items-center gap-2 text-[13px] font-semibold"><span class="lucide-triangle-alert size-4" />{{ t('Treatments still to record') }}</p>
        <ul class="mt-1.5 list-disc pl-6 text-[13px]"><li v-for="r in pending" :key="r.name">{{ r.template }} · {{ date(r.order_date) }}</li></ul>
        <p class="mt-1.5 text-[12.5px]">{{ t('You can still discharge. They stay in the file as not done.') }}</p>
      </div>
      <FormControl v-model="note" type="textarea" :label="t('Discharge note')" size="lg" variant="outline" />
      <p v-if="error" class="flex items-center gap-2 rounded-[12px] bg-alert-soft px-3.5 py-2.5 text-[13px] text-alert">
        <span class="lucide-circle-alert size-4 shrink-0" />{{ error }}
      </p>
    </div>
    <template #actions>
      <Btn variant="ghost" :label="t('Cancel')" @click="emit('update:open', false)" />
      <Btn variant="primary" icon="lucide-door-open" :label="t('Discharge')" :loading="saving" :disabled="!net.online" @click="save" />
    </template>
  </Sheet>
</template>

<script setup>
import { ref, watch } from 'vue'
import { FormControl, toast } from 'frappe-ui'
import Sheet from './Sheet.vue'
import Btn from './Btn.vue'
import { net, post } from '@/api'
import { t } from '@/i18n'
import { date } from '@/format'
import { changed, I } from '@/ui'

const props = defineProps({ open: Boolean, stay: Object, pending: { type: Array, default: () => [] } })
const emit = defineEmits(['update:open'])
const note = ref('')
const saving = ref(false)
const error = ref('')

watch(() => props.open, (open) => open && ((note.value = ''), (error.value = '')))

async function save() {
  error.value = ''
  saving.value = true
  try {
    const res = await post(I('discharge'), { name: props.stay.name, note: note.value || undefined })
    toast.success(t('{0} left hospital after {1} day(s)', props.stay.patient_name, res.days))
    emit('update:open', false)
    changed()
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}
</script>
