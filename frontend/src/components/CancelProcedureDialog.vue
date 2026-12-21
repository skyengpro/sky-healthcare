<template>
  <Sheet v-model:open="ui.cancelProc.open" :title="t('Cancel this planned treatment?')"
    :message="t('Nothing leaves the stock. It stays in the patient’s file as cancelled.')"
    icon="lucide-undo-2" theme="red" size="lg">
    <div v-if="p" class="space-y-4">
      <div class="rounded-[14px] bg-paper-deep px-4 py-3">
        <p class="text-[14px] font-semibold text-ink">{{ p.procedure_template }}</p>
        <p class="mt-0.5 text-[12.5px] text-ink-mute">{{ p.patient_name }} · {{ date(p.start_date) }}</p>
      </div>
      <ErrorMessage :message="error" />
    </div>
    <template #actions>
      <Btn variant="ghost" :label="t('Keep it')" @click="ui.cancelProc.open = false" />
      <Btn variant="danger" icon="lucide-undo-2" :label="t('Cancel treatment')" :loading="saving" @click="save" />
    </template>
  </Sheet>
</template>

<script setup>
import Sheet from './Sheet.vue'
import { computed, ref, watch } from 'vue'
import { ErrorMessage } from 'frappe-ui'
import Btn from './Btn.vue'
import { write } from '@/api'
import { saved } from '@/offline/notify'
import { t } from '@/i18n'
import { date } from '@/format'
import { ui, changed, H } from '@/ui'

const p = computed(() => ui.cancelProc.procedure)
const error = ref('')
const saving = ref(false)

watch(() => ui.cancelProc.open, (open) => {
  if (open) error.value = ''
})

async function save() {
  error.value = ''
  saving.value = true
  try {
    const res = await write(H('cancel_procedure'), { name: p.value.name }, t('Cancel treatment'), { summary: p.value.procedure_template })
    ui.cancelProc.open = false
    saved(res, t('Treatment cancelled'))
    changed()
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}
</script>
