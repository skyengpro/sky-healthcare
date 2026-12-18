<template>
  <div>
    <PageHeader :eyebrow="t('Administration')" :title="t('Patients')"
      :subtitle="t('Every patient registered in the network, sorted by center. Their medical files stay with their center.')" />

    <div class="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center">
      <label class="relative block flex-1">
        <span class="lucide-search pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-ink-mute" />
        <input v-model="search" type="search" :placeholder="t('Search by name or phone…')" :aria-label="t('Search by name or phone…')"
          class="h-11 w-full rounded-full border border-line bg-card pl-11 pr-4 text-[14px] text-ink shadow-card outline-none transition placeholder:text-ink-faint focus:border-apo-mid focus:ring-4 focus:ring-apo/10" />
      </label>
      <div class="sm:w-64">
        <FormControl v-model="center" type="select" size="md" variant="outline" :aria-label="t('Health center')"
          :options="[{ label: t('All centers'), value: '' }, ...centers.map((c) => ({ label: c.center_name, value: c.name }))]" />
      </div>
    </div>

    <div v-if="error" class="surface">
      <EmptyState icon="lucide-circle-alert" :title="t('The list could not be loaded')" :text="error">
        <Btn :label="t('Try again')" @click="load" />
      </EmptyState>
    </div>
    <div v-else-if="!rows" class="surface divide-y divide-line"><div v-for="i in 5" :key="i" class="h-[68px] animate-pulse" /></div>
    <div v-else-if="!rows.length" class="surface">
      <EmptyState icon="lucide-users-round" :title="search ? t('No patient matches') : t('No patients yet')"
        :text="search ? t('Try another name or phone number.') : t('The patients registered by the centers appear here.')" />
    </div>
    <template v-else>
      <!-- desktop table -->
      <div class="surface hidden overflow-hidden lg:block">
        <table class="w-full text-left">
          <thead>
            <tr class="border-b border-line text-[12px] text-ink-mute">
              <th class="py-3.5 pl-6 pr-3 font-medium">{{ t('Patient') }}</th>
              <th class="px-3 py-3.5 font-medium">{{ t('Phone') }}</th>
              <th class="px-3 py-3.5 font-medium">{{ t('Registered') }}</th>
              <th class="py-3.5 pl-3 pr-6 font-medium">{{ t('Health center') }}</th>
            </tr>
          </thead>
          <tbody v-for="g in groups" :key="g.center || ''" class="border-b border-line/70 last:border-0">
            <tr class="bg-paper">
              <th colspan="4" scope="rowgroup" class="px-6 py-2.5 text-[13px] font-semibold text-ink">
                <span class="flex items-center gap-2"><span class="lucide-hospital size-4 text-ink-mute" />{{ g.label }}</span>
              </th>
            </tr>
            <tr v-for="p in g.rows" :key="p.name" class="border-t border-line/70">
              <td class="py-3.5 pl-6 pr-3">
                <div class="flex items-center gap-3">
                  <Initials :name="p.patient_name" />
                  <div class="min-w-0">
                    <div class="text-[14.5px] font-semibold text-ink">{{ p.patient_name }}</div>
                    <div class="mt-0.5 text-[12.5px] text-ink-mute">{{ patientMeta(p) }}</div>
                  </div>
                </div>
              </td>
              <td class="whitespace-nowrap px-3 py-3.5 text-[13.5px] text-ink-soft tabular">{{ p.mobile || '—' }}</td>
              <td class="whitespace-nowrap px-3 py-3.5 text-[13.5px] text-ink-soft">{{ date(p.creation) }}</td>
              <td class="py-3.5 pl-3 pr-6 text-[13.5px] text-ink-soft">{{ g.label }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- phone and tablet rows -->
      <div class="space-y-5 lg:hidden">
        <section v-for="g in groups" :key="g.center || ''">
          <h2 class="mb-2 flex items-center gap-2 text-[14px] font-semibold text-ink"><span class="lucide-hospital size-4 text-ink-mute" />{{ g.label }}</h2>
          <ul class="surface divide-y divide-line/70 overflow-hidden">
            <li v-for="p in g.rows" :key="p.name" class="flex items-center gap-3 p-4">
              <Initials :name="p.patient_name" />
              <div class="min-w-0 flex-1">
                <div class="truncate text-[15px] font-semibold text-ink">{{ p.patient_name }}</div>
                <div class="mt-0.5 truncate text-[12.5px] text-ink-mute">{{ [patientMeta(p), p.mobile].filter(Boolean).join(' · ') }}</div>
              </div>
            </li>
          </ul>
        </section>
      </div>
      <Pager v-model:page="page" :pages="pages" :total="total" :size="SIZE" />
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { FormControl } from 'frappe-ui'
import PageHeader from '@/components/PageHeader.vue'
import Btn from '@/components/Btn.vue'
import EmptyState from '@/components/EmptyState.vue'
import Initials from '@/components/Initials.vue'
import Pager from '@/components/Pager.vue'
import { get } from '@/api'
import { N } from '@/admin'
import { patientMeta } from '@/care'
import { date } from '@/format'
import { t } from '@/i18n'

const SIZE = 20
const rows = ref(null)
const total = ref(0)
const page = ref(1)
const search = ref('')
const center = ref('')
const centers = ref([])
const error = ref('')
const pages = computed(() => Math.max(1, Math.ceil(total.value / SIZE)))
// the server sorts by center, so the patients of a center follow each other
const groups = computed(() => {
  const out = []
  for (const p of rows.value || []) {
    if (!out.length || out.at(-1).center !== p.center) out.push({ center: p.center, label: p.center_name || t('No center'), rows: [] })
    out.at(-1).rows.push(p)
  }
  return out
})

let asked = 0
async function load() {
  const mine = ++asked
  error.value = ''
  try {
    // patients of the whole network: no copy stays on the device
    const res = await get(N('patients'), { center: center.value, search: search.value.trim(), start: (page.value - 1) * SIZE, limit: SIZE }, { keep: false })
    if (mine !== asked) return // a newer search was sent meanwhile
    rows.value = res.rows
    total.value = res.total
    if (page.value > pages.value) page.value = pages.value
  } catch (e) {
    if (mine === asked) error.value = t(e.message)
  }
}

// a new search or center starts again on the first page
const restart = () => (page.value === 1 ? load() : (page.value = 1))
let timer
watch(search, () => {
  clearTimeout(timer)
  timer = setTimeout(restart, 300)
})
watch(center, restart)
watch(page, load)
onBeforeUnmount(() => clearTimeout(timer))
onMounted(async () => {
  load()
  centers.value = await get(N('health_centers')).catch(() => [])
})
</script>
