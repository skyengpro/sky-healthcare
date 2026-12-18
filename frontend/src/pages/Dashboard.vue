<template>
  <div>
    <div class="rise mb-8 flex flex-wrap items-end justify-between gap-5">
      <div>
        <p class="eyebrow mb-2">{{ date(new Date(), { weekday: 'long', day: 'numeric', month: 'long' }) }}</p>
        <h1 class="font-display text-[30px] leading-[1.08] text-ink md:text-[44px]">{{ greeting }}, <em class="italic text-apo">{{ firstName }}</em></h1>
        <p v-if="data" class="mt-2 text-[14px] text-ink-mute md:text-[15px]">{{ summary }}</p>
      </div>
      <div class="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto">
        <Btn v-if="can('purchase.request')" icon="lucide-clipboard-list" :label="t('Medical request')" @click="openRequest()" />
        <Btn v-if="canOpen('give-out')" class="hidden sm:inline-flex" icon="lucide-hand-heart" :label="t('Give out')" to="/give-out" />
        <Btn v-if="session.health && can('treatment.record')" class="hidden md:inline-flex" icon="lucide-stethoscope" :label="t('Record a treatment')" @click="openProcedure()" />
        <Btn v-if="can('stock.receive')" variant="primary" icon="lucide-plus" :label="t('Add stock')" @click="openAddStock()" />
      </div>
    </div>

    <div v-if="!data" class="grid grid-cols-3 gap-4">
      <div v-for="i in 3" :key="i" class="surface h-[130px] animate-pulse" />
    </div>
    <template v-else>
      <div class="grid gap-3 md:gap-4" :class="data.care ? 'grid-cols-2 lg:grid-cols-4' : 'grid-cols-3'">
        <StatCard :label="t('Medicines / consumables')" :value="num(c.medicines)" icon="lucide-pill" to="/medicines" :hint="t('{0} units in total', num(c.units))" />
        <StatCard :label="t('To restock')" :value="num(c.low)" icon="lucide-trending-down" to="/medicines?status=low"
          :tone="c.low ? 'red' : 'green'" :hint-tone="c.low ? 'red' : null" :hint="c.low ? t('need restocking') : t('All stocked')" />
        <StatCard :label="t('Expiring soon')" :value="num(c.expiring + c.expired)" icon="lucide-calendar-clock" to="/medicines?status=expiring"
          :tone="c.expired ? 'red' : c.expiring ? 'amber' : 'green'" :hint-tone="c.expired ? 'red' : c.expiring ? 'amber' : null"
          :hint="c.expired ? t('{0} with expired stock', c.expired) : c.expiring ? t('within 90 days') : t('Nothing to throw away')" />
        <StatCard v-if="data.care" :label="t('Patients')" :value="num(data.care.patients)" :to="canOpen('patients') ? '/patients' : undefined" icon="lucide-users-round" tone="blue"
          :hint="data.care.new_patients ? t('{0} new this month', data.care.new_patients) : t('None yet')" />
      </div>

      <div v-if="c.issues_to_decide" class="mt-4 flex flex-wrap items-center gap-3 rounded-[16px] border border-info/20 bg-info-soft px-4 py-3 text-info">
        <span class="lucide-hand-heart size-5 shrink-0" />
        <div class="min-w-0 flex-1 text-[13.5px]"><b>{{ t('{0} stock out(s) waiting for your approval', c.issues_to_decide) }}</b></div>
        <Btn size="sm" variant="brand" :label="t('Review')" to="/requests?type=out&status=pending" />
      </div>

      <!-- care: only with Frappe Health -->
      <template v-if="data.care">
        <template v-if="h">
          <p class="eyebrow mb-3 mt-8">{{ t('Hospital stays') }}</p>
          <div class="grid gap-4 lg:grid-cols-2">
            <Panel :title="t('In hospital')" :count="h.count">
              <template #actions>
                <span class="text-[12.5px] text-ink-mute tabular">{{ h.beds ? t('{0} free of {1}', h.free_beds, h.beds) : t('No bed yet') }}</span>
              </template>
              <EmptyState v-if="!h.count" icon="lucide-bed-single" :title="t('Nobody is in hospital')"
                :text="h.beds ? (can('stay.manage') ? t('To admit a patient, open their file, then the Hospital tab.') : '') : t('No free bed in this center. The network administrator adds wards and beds.')" />
              <ul v-else class="px-2 pb-2">
                <li v-for="s in h.now" :key="s.name">
                  <RouterLink :to="{ name: 'patient', params: { name: s.patient }, query: { tab: 'hospital' } }" class="flex items-center gap-3 rounded-[12px] px-3 py-2.5 transition hover:bg-paper">
                    <Initials :name="s.patient_name" size="sm" />
                    <div class="min-w-0 flex-1">
                      <div class="truncate text-[14px] font-semibold text-ink">{{ s.patient_name }}</div>
                      <div class="truncate text-[12.5px] text-ink-mute">{{ t('Since {0}', shortDate(s.admitted_datetime)) }} · {{ t('{0} day(s)', s.days) }}</div>
                    </div>
                    <span class="inline-flex max-w-[50%] items-center gap-1 rounded-full bg-info-soft px-2.5 py-1 text-[12px] font-semibold text-info">
                      <span class="lucide-bed-single size-3.5 shrink-0" /><span class="truncate">{{ place(s) }}</span>
                    </span>
                  </RouterLink>
                </li>
              </ul>
              <RouterLink v-if="can('patient.read') && h.count > h.now.length" to="/patients?stay=in" class="block px-5 pb-4 text-[13px] font-medium text-ink-soft hover:text-ink">{{ t('See all {0}', h.count) }} →</RouterLink>
            </Panel>
            <Panel v-if="can('patient.read')" :title="t('Left hospital')">
              <EmptyState v-if="!h.left.length" icon="lucide-door-open" :title="t('Nobody has left yet')" />
              <ul v-else class="px-2 pb-2">
                <li v-for="s in h.left" :key="s.name">
                  <RouterLink :to="{ name: 'patient', params: { name: s.patient }, query: { tab: 'hospital' } }" class="flex items-center gap-3 rounded-[12px] px-3 py-2.5 transition hover:bg-paper">
                    <Initials :name="s.patient_name" size="sm" />
                    <div class="min-w-0 flex-1">
                      <div class="truncate text-[14px] font-semibold text-ink">{{ s.patient_name }}</div>
                      <div class="truncate text-[12.5px] text-ink-mute">{{ [place(s), t('{0} day(s)', s.days)].filter(Boolean).join(' · ') }}</div>
                    </div>
                    <span class="shrink-0 text-[12.5px] text-ink-soft">{{ t('Left on {0}', shortDate(s.discharge_datetime)) }}</span>
                  </RouterLink>
                </li>
              </ul>
            </Panel>
          </div>
        </template>

        <p class="eyebrow mb-3 mt-8">{{ t('Care') }}</p>
        <!-- without the right to read patient files: the numbers only -->
        <StatCard v-if="!can('patient.read')" class="sm:max-w-xs" :label="t('Treatments this month')" :value="num(data.care.procedures_month)" icon="lucide-stethoscope" tone="blue"
          :hint="t('{0} treatment(s) planned', data.care.planned)" />
        <div v-else>
          <Panel :title="t('Recent consultations')">
                        <EmptyState v-if="!data.care.consultations.length" icon="lucide-notebook-pen" :title="t('No consultation yet')" :text="t('Open a patient and start a consultation.')">
              <Btn variant="primary" icon="lucide-users-round" :label="t('Patients')" to="/patients" />
            </EmptyState>
            <ul v-else class="px-2 pb-2">
              <li v-for="c in data.care.consultations" :key="c.name">
                <RouterLink :to="{ name: 'consultation', params: { name: c.name } }" class="flex items-center gap-3 rounded-[12px] px-3 py-2.5 transition hover:bg-paper">
                  <Initials :name="c.patient_name" size="sm" />
                  <div class="min-w-0 flex-1">
                    <div class="truncate text-[14px] font-semibold text-ink">{{ c.patient_name }}</div>
                    <div class="truncate text-[12.5px] text-ink-mute">{{ c.diagnoses[0] || c.symptoms[0] || t('Consultation') }} · {{ shortDate(c.encounter_date) }}<template v-if="c.time"> · {{ c.time }}</template></div>
                  </div>
                  <StatusBadge :status="c.state" />
                </RouterLink>
              </li>
            </ul>
          </Panel>
        </div>
        <div v-if="data.care.requested" class="mt-4 flex flex-wrap items-center gap-3 rounded-[16px] border border-warn/20 bg-warn-soft px-4 py-3 text-warn">
          <span class="lucide-stethoscope size-5 shrink-0" />
          <div class="min-w-0 flex-1 text-[13.5px]"><b>{{ t('{0} treatment(s) asked by a doctor, not recorded yet', data.care.requested) }}</b></div>
          <Btn v-if="canOpen('patients')" size="sm" variant="brand" :label="t('See them')" to="/patients" />
        </div>
        <div v-if="can('patient.read')" class="mt-4">
          <Panel :title="t('Recent treatments')">
            <EmptyState v-if="!data.care.recent.length" icon="lucide-stethoscope" :title="t('No treatment yet')" :text="t('Record the care you give, and the medicines used leave the stock.')">
              <Btn variant="primary" icon="lucide-plus" :label="t('Record a treatment')" @click="openProcedure()" />
            </EmptyState>
            <ul v-else class="px-2 pb-2">
              <li v-for="x in data.care.recent" :key="x.name">
                <RouterLink :to="{ name: 'patient', params: { name: x.patient } }" class="flex items-center gap-3 rounded-[12px] px-3 py-2.5 transition hover:bg-paper">
                  <Initials :name="x.patient_name" size="sm" />
                  <div class="min-w-0 flex-1">
                    <div class="truncate text-[14px] font-semibold text-ink">{{ x.patient_name }}</div>
                    <div class="truncate text-[12.5px] text-ink-mute">{{ x.procedure_template }} · {{ shortDate(x.start_date) }}</div>
                  </div>
                  <StatusBadge :status="x.state" />
                </RouterLink>
              </li>
            </ul>
          </Panel>
        </div>
      </template>

    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { toast } from 'frappe-ui'
import Btn from '@/components/Btn.vue'
import StatCard from '@/components/StatCard.vue'
import Panel from '@/components/Panel.vue'
import EmptyState from '@/components/EmptyState.vue'
import Initials from '@/components/Initials.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { get } from '@/api'
import { t } from '@/i18n'
import { date, num, shortDate } from '@/format'
import { can, canOpen, session } from '@/session'
import { ui, openAddStock, openProcedure, openRequest } from '@/ui'

const data = ref(null)
const c = computed(() => data.value?.counts || {})
const h = computed(() => data.value?.care?.hospital)
const place = (s) => [s.ward, s.bed].filter(Boolean).join(' · ')
const firstName = computed(() => (session.user.full_name || '').split(' ')[0])
const greeting = computed(() => {
  const h = new Date().getHours()
  return h < 12 ? t('Good morning') : h < 18 ? t('Good afternoon') : t('Good evening')
})
// one plain sentence about today, so the dashboard starts with what matters
const summary = computed(() => {
  const parts = []
  if (c.value.low) parts.push(t('{0} product(s) to restock', c.value.low))
  if (c.value.expired) parts.push(t('{0} with expired stock', c.value.expired))
  else if (c.value.expiring) parts.push(t('{0} expiring soon', c.value.expiring))
  if (can('purchase.decide') && c.value.pending) parts.push(t('{0} request(s) to approve', c.value.pending))
  if (c.value.issues_to_decide) parts.push(t('{0} stock out(s) to approve', c.value.issues_to_decide))
  if (data.value?.care?.planned) parts.push(t('{0} treatment(s) planned', data.value.care.planned))
  return parts.length ? parts.join(' · ') : t('Everything is in order today.')
})
async function load() {
  try {
    data.value = await get('dashboard')
  } catch (e) {
    toast.error(e.message)
  }
}
onMounted(load)
watch(() => ui.version, load)
</script>
