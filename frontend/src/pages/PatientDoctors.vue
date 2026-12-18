<template>
  <div>
    <PageHeader :eyebrow="t('Care')" :title="t('Patient doctors')" :subtitle="t('Choose the doctor who looks after each patient. Patients without a doctor come first.')" />

    <label class="relative mb-5 block">
      <span class="lucide-search pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-ink-mute" />
      <input v-model="search" type="search" :placeholder="t('Search by name…')" :aria-label="t('Search by name…')"
        class="h-11 w-full rounded-full border border-line bg-card pl-11 pr-4 text-[14px] text-ink shadow-card outline-none transition placeholder:text-ink-faint focus:border-apo-mid focus:ring-4 focus:ring-apo/10" />
    </label>

    <div v-if="error" class="surface"><EmptyState icon="lucide-circle-alert" :title="t('Could not load the patients')" :text="error" /></div>
    <div v-else-if="!rows" class="surface divide-y divide-line"><div v-for="i in 6" :key="i" class="h-14 animate-pulse" /></div>
    <div v-else-if="!rows.length" class="surface"><EmptyState icon="lucide-users-round" :title="search ? t('No patient matches') : t('No patients yet')" /></div>
    <template v-else>
      <ul class="surface overflow-hidden">
        <li v-for="r in paged.items.value" :key="r.name" class="flex min-h-14 items-center gap-3 border-b border-line/70 px-5 py-2.5 last:border-0">
          <div class="min-w-0 flex-1">
            <div class="truncate text-[14.5px] font-semibold text-ink">{{ r.patient_name }}</div>
            <div class="mt-0.5 truncate text-[12.5px]" :class="r.assigned_doctor ? 'text-ink-mute' : 'text-warn'">{{ r.assigned_doctor_name || t('No doctor yet') }}</div>
          </div>
          <Btn v-if="r.can_assign" size="sm" :label="r.assigned_doctor ? t('Change') : t('Assign')" @click="edit(r)" />
        </li>
      </ul>
      <p v-if="rows.length >= LIMIT" class="mt-3 text-[12.5px] text-ink-mute">{{ t('Only the first {0} patients are shown. Search by name to find others.', LIMIT) }}</p>
      <Pager v-model:page="paged.page.value" :pages="paged.pages.value" :total="paged.total.value" :size="paged.size" />
    </template>
    <AssignDoctorDialog v-model:open="open" :patient="chosen?.name" :patient-name="chosen?.patient_name" :doctor="chosen?.assigned_doctor" />
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useDebounceFn } from '@vueuse/core'
import AssignDoctorDialog from '@/components/AssignDoctorDialog.vue'
import Btn from '@/components/Btn.vue'
import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import Pager from '@/components/Pager.vue'
import { get } from '@/api'
import { t } from '@/i18n'
import { usePaged } from '@/paging'
import { H, ui } from '@/ui'

const LIMIT = 500 // the server returns no more than this (health.patient_assignments)
const rows = ref(null)
const search = ref('')
const error = ref('')
const open = ref(false)
const chosen = ref(null)
const paged = usePaged(computed(() => rows.value || []), 12)

function edit(row) {
  chosen.value = row
  open.value = true
}

let last = 0
async function load() {
  const mine = ++last
  try {
    // names are not kept on the device of someone who may not read patient files
    const found = (await get(H('patient_assignments'), { search: search.value.trim() }, { keep: false })).patients
    if (mine !== last) return // a newer search is on its way
    rows.value = found
    error.value = ''
  } catch (e) {
    if (mine === last) error.value = e.message
  }
}
watch(search, useDebounceFn(load, 300))
watch(() => ui.version, load, { immediate: true })
</script>
