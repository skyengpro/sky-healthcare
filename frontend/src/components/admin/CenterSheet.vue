<template>
  <Sheet :open="open" :title="center ? t('Edit {0}', center.center_name) : t('Add a health center')" icon="lucide-hospital"
    @update:open="emit('update:open', $event)">
    <form class="space-y-5" @submit.prevent="save">
      <FormControl v-model="form.center_name" :label="t('Name of the center')" required size="lg" variant="outline" />
      <FormControl v-if="!center && companies.length > 1" v-model="form.company" type="select" :label="t('Company')" size="lg" variant="outline"
        :options="companies.map((c) => ({ label: c.name, value: c.name }))" />
      <div class="grid gap-5 sm:grid-cols-2">
        <FormControl v-model="form.region" :label="t('Region')" required size="lg" variant="outline" />
        <FormControl v-model="form.town" :label="t('Town')" required size="lg" variant="outline" />
      </div>
      <FormControl v-model="form.responsible" :label="t('Responsible for the center')" :description="t('Full name of the person in charge.')" required size="lg" variant="outline" />
      <FormControl v-model="form.phone" type="tel" :label="t('Phone')" size="lg" variant="outline" />
      <FormControl v-model="form.address" type="textarea" :label="t('Address')" size="lg" variant="outline" />
      <div v-if="center">
        <FormControl v-model="form.enabled" type="checkbox" :label="t('In service')" />
        <p class="mt-1.5 text-[12.5px] text-ink-mute">{{ t('Staff of a closed center cannot use the app. Its records are kept.') }}</p>
      </div>
      <p v-else class="text-[12.5px] text-ink-mute">{{ t('The center gets its own medical store. Its stock, patient files and requests are seen only by its staff.') }}</p>
      <p v-if="error" class="flex items-center gap-2 rounded-[12px] bg-alert-soft px-3.5 py-2.5 text-[13px] text-alert">
        <span class="lucide-circle-alert size-4 shrink-0" />{{ error }}
      </p>
    </form>
    <template #actions>
      <Btn variant="ghost" :label="t('Cancel')" @click="emit('update:open', false)" />
      <Btn variant="primary" :label="t('Save')" :loading="saving" @click="save" />
    </template>
  </Sheet>
</template>

<script setup>
import { reactive, ref, watch } from 'vue'
import { FormControl, toast } from 'frappe-ui'
import Sheet from '@/components/Sheet.vue'
import Btn from '@/components/Btn.vue'
import { get, post } from '@/api'
import { N } from '@/admin'
import { t } from '@/i18n'

const props = defineProps({ open: Boolean, center: Object })
const emit = defineEmits(['update:open', 'saved'])
const form = reactive({})
const companies = ref([])
const saving = ref(false)
const error = ref('')

watch(() => props.open, async (open) => {
  if (!open) return
  const c = props.center
  Object.assign(form, { center_name: c?.center_name || '', company: c?.company || '', region: c?.region || '', town: c?.town || '', responsible: c?.responsible || '', phone: c?.phone || '', address: c?.address || '', enabled: c ? !!c.enabled : true })
  error.value = ''
  if (!c && !companies.value.length) {
    companies.value = (await get(N('companies')).catch(() => [])) || []
    form.company ||= companies.value[0]?.name || ''
  }
}, { immediate: true })

async function save() {
  error.value = ''
  if (!form.center_name.trim()) return (error.value = t('Please enter the name of the center'))
  if (!form.region.trim()) return (error.value = t('Please enter the region of the center'))
  if (!form.town.trim()) return (error.value = t('Please enter the town of the center'))
  if (!form.responsible.trim()) return (error.value = t('Please enter the person responsible for the center'))
  saving.value = true
  try {
    const res = await post(N('save_health_center'), {
      center_name: form.center_name, company: props.center ? undefined : form.company || undefined,
      region: form.region, town: form.town, responsible: form.responsible,
      phone: form.phone, address: form.address, enabled: form.enabled ? 1 : 0, name: props.center?.name,
    })
    toast.success(t('Saved'))
    emit('update:open', false)
    emit('saved', res.name)
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}
</script>
