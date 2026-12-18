<template>
  <!-- the hospital space of a patient file: admit, the stay going on, and what happened during each stay -->
  <div class="surface overflow-hidden">
    <div class="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line/70 px-4 py-3">
      <span class="size-2 shrink-0 rounded-full" :class="now ? 'bg-info' : 'bg-line-strong'" />
      <p class="min-w-0 flex-1 text-[13.5px] text-ink-mute">
        <b class="font-semibold text-ink">{{ now ? t('In hospital') : t('Not in hospital') }}</b>
        <template v-if="now"> · {{ placeOf(now) }}</template>
        <template v-else-if="!choices.length"> · {{ t('An admission starts from a finished consultation.') }}</template>
      </p>
      <Btn v-if="now && can('stay.manage')" size="sm" variant="primary" icon="lucide-door-open" :label="t('Discharge')" @click="discharging = true" />
      <Btn v-else-if="!now && choices.length && can('stay.manage')" size="sm" variant="primary" icon="lucide-bed-single" :label="t('Admit to hospital')" @click="admitting = true" />
      <Btn v-else-if="!now && can('consultation.write')" size="sm" icon="lucide-notebook-pen" :label="t('New consultation')" :to="newConsultation" />
    </div>

    <p v-if="!stays.length" class="px-4 py-6 text-center text-[13px] text-ink-mute">{{ t('No hospital stay yet') }}</p>
    <ul v-else>
      <li v-for="s in stays" :key="s.name" class="border-b border-line/70 last:border-0">
        <button type="button" class="flex w-full items-center gap-3 px-4 py-2.5 text-left transition hover:bg-paper/60" :aria-expanded="open === s.name" @click="open = open === s.name ? null : s.name">
          <span class="lucide-chevron-right size-4 shrink-0 text-ink-mute transition" :class="open === s.name && 'rotate-90'" />
          <span class="min-w-0 flex-1">
            <span class="block text-[13.5px] font-semibold text-ink">{{ date(s.admitted_datetime) }} → {{ s.discharge_datetime ? date(s.discharge_datetime) : t('still in hospital') }}</span>
            <span class="block text-[12px] text-ink-mute">{{ summary(s) }}</span>
          </span>
          <span class="shrink-0 text-[12.5px] font-medium tabular" :class="s.in_hospital ? 'text-info' : 'text-ink-soft'">{{ t('{0} day(s)', s.days) }}</span>
        </button>

        <div v-if="open === s.name" class="border-t border-line/50 bg-paper/40 px-4 pb-3 pt-2.5 sm:pl-11">
          <dl class="grid gap-x-6 gap-y-1 text-[12.5px] sm:grid-cols-2">
            <div v-for="f in facts(s)" :key="f.label" class="min-w-0" :class="f.wide && 'sm:col-span-2'">
              <dt class="inline text-ink-mute">{{ t(f.label) }}: </dt><dd class="inline break-words text-ink">{{ f.value }}</dd>
            </div>
          </dl>
          <div v-if="s.in_hospital" class="mt-2.5 flex flex-wrap gap-1.5">
            <Btn v-if="can('consultation.write')" size="sm" icon="lucide-notebook-pen" :label="t('New consultation')" :to="newConsultation" />
            <Btn size="sm" icon="lucide-stethoscope" :label="t('Record a treatment')" @click="openProcedure(p.name)" />
          </div>
          <section v-for="g in days(s)" :key="g.date" class="mt-3">
            <h4 class="text-[11.5px] font-semibold text-ink-mute">{{ date(g.date) }}<template v-if="g.day"> · {{ t('Day {0}', g.day) }}</template></h4>
            <ol class="mt-1">
              <li v-for="e in g.events" :key="e.key">
                <component :is="e.to ? 'RouterLink' : 'div'" :to="e.to" class="-mx-2 flex items-start gap-2.5 rounded-[8px] px-2 py-1 text-[12.5px]" :class="e.to && 'transition hover:bg-paper-deep'">
                  <span class="w-9 shrink-0 text-ink-mute tabular">{{ e.time || '—' }}</span>
                  <span :class="e.icon" class="mt-0.5 size-3.5 shrink-0 text-ink-mute" />
                  <span class="min-w-0 flex-1 break-words">
                    <span class="font-medium text-ink" :class="e.struck && 'line-through'">{{ e.title }}</span>
                    <span v-if="e.sub" class="text-ink-mute"> · {{ e.sub }}</span>
                    <span v-if="e.note" class="line-clamp-2 text-ink-soft">{{ e.note }}</span>
                  </span>
                </component>
              </li>
            </ol>
          </section>
          <p v-if="care[s.name].partial" class="mt-3 text-[12px] text-warn">{{ t('This file holds the latest records only. Older care of this stay may be missing here.') }}</p>
        </div>
      </li>
    </ul>

    <AdmitDialog v-model:open="admitting" :consultations="choices" :selected="asked" :patient-name="p.patient_name" />
    <DischargeDialog v-model:open="discharging" :stay="now" :pending="p.treatments_requested" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AdmitDialog from './AdmitDialog.vue'
import Btn from './Btn.vue'
import DischargeDialog from './DischargeDialog.vue'
import { careEvents, placeOf, sorted, stayEvents } from '@/events'
import { date, dateTime } from '@/format'
import { t } from '@/i18n'
import { can } from '@/session'
import { admissible, stayCare, stayDay } from '@/stay'
import { openProcedure } from '@/ui'

const props = defineProps({ p: { type: Object, required: true } })
const route = useRoute()
const router = useRouter()
const admitting = ref(false)
const discharging = ref(false)
const asked = ref(null) // the consultation that sent the person here

// a patient made on this device has no stays yet (they come from the server only)
const stays = computed(() => props.p.stays || [])
const now = computed(() => props.p.in_hospital || null)
const choices = computed(() => admissible(props.p))
const care = computed(() => Object.fromEntries(stays.value.map((s) => [s.name, stayCare(s, props.p)])))
const newConsultation = computed(() => ({ name: 'consultation', params: { name: 'new' }, query: { patient: props.p.name } }))

// the latest stay is open; a new admission opens itself
const open = ref(null)
watch(() => stays.value[0]?.name, (name) => (open.value = name || null), { immediate: true })

const treatmentsDone = (s) => care.value[s.name].procedures.filter((x) => x.state === 'done').length
const summary = (s) => [placeOf(s), t('{0} consultation(s)', care.value[s.name].consultations.length), t('{0} treatment(s) done', treatmentsDone(s))].filter(Boolean).join(' · ')

const facts = (s) => [
  { label: 'Admitted on', value: s.admitted_datetime && dateTime(s.admitted_datetime) },
  s.discharge_datetime ? { label: 'Left on', value: dateTime(s.discharge_datetime) } : { label: 'Expected to leave', value: s.expected_discharge && date(s.expected_discharge) },
  { label: 'Ward and bed', value: ((s.beds || []).length ? s.beds : [s]).map(placeOf).filter(Boolean).join(' → ') },
  { label: 'Doctor', value: s.practitioner_name },
  { label: 'Instructions for the team', value: s.note, wide: true },
  { label: 'Discharge note', value: s.discharge_note, wide: true },
].filter((f) => f.value)

function days(s) {
  const groups = []
  for (const e of sorted([...stayEvents(s), ...careEvents(care.value[s.name])])) {
    if (groups.at(-1)?.date !== e.date) groups.push({ date: e.date, day: stayDay(s, e.date), events: [] })
    groups.at(-1).events.push(e)
  }
  return groups
}

// "Keep in hospital" in a consultation leads here, with that consultation already chosen
onMounted(() => {
  if (!route.query.admit) return
  asked.value = route.query.admit
  admitting.value = !now.value && choices.value.some((c) => c.name === asked.value)
  router.replace({ query: { tab: 'hospital' } })
})
</script>
