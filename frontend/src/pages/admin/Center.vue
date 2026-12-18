<template>
  <div>
    <PageHeader :back="{ name: 'admin' }" :back-label="t('Health centers')" :title="center?.center_name || name"
      :subtitle="center ? [center.town, center.region, center.phone, center.address].filter(Boolean).join(' · ') || center.company : ''">
      <template #meta>
        <p v-if="center?.responsible" class="mt-1.5 text-[14px] text-ink-soft">{{ t('Responsible: {0}', center.responsible) }}</p>
        <span v-if="center && !center.enabled" class="mt-3 inline-block rounded-full bg-alert-soft px-2.5 py-1 text-[11.5px] font-semibold text-alert">{{ t('Closed') }}</span>
      </template>
      <template #actions>
        <Btn v-if="center" icon="lucide-pencil" :label="t('Edit')" @click="centerSheet = true" />
        <Btn v-if="center?.enabled" variant="primary" icon="lucide-user-plus" :label="t('Add a person')" @click="editPerson(null)" />
      </template>
    </PageHeader>

    <div class="space-y-6">
      <section>
        <h2 class="mb-3 flex items-baseline gap-2 text-[15px] font-semibold text-ink">
          {{ t('Staff') }} <span v-if="staff" class="font-label text-[12px] text-ink-mute tabular">{{ staff.length }}</span>
        </h2>
        <StaffList :rows="staff" :centers="centers" @edit="editPerson" />
      </section>

      <Panel :title="t('Wards and beds')" :count="wards ? bedCount : null" padded>
        <template #actions>
          <Btn size="sm" icon="lucide-plus" :label="t('Add a ward')" @click="editUnit('ward')" />
        </template>
        <div v-if="!wards" class="h-32 animate-pulse rounded-[12px] bg-paper" />
        <EmptyState v-else-if="!wards.length" icon="lucide-bed-single" :title="t('No ward yet')"
          :text="t('Add the wards of the center, then their beds. Doctors admit patients to a free bed.')" />
        <ul v-else class="space-y-3">
          <li v-for="w in wards" :key="w.name" class="rounded-[14px] border border-line p-3.5">
            <div class="flex items-center justify-between gap-2">
              <button class="flex items-center gap-2 text-left text-[14px] font-semibold text-ink hover:underline" @click="editUnit('ward', w)">
                <span class="lucide-door-open size-4 text-ink-mute" />{{ w.label }}
              </button>
              <div class="flex items-center gap-1">
                <span class="text-[12px] text-ink-mute tabular">{{ t('{0} free of {1}', w.beds.filter((b) => !b.occupied).length, w.beds.length) }}</span>
                <button v-if="!w.beds.length" class="flex size-8 items-center justify-center rounded-full text-ink-mute transition hover:bg-paper hover:text-alert"
                  :title="t('Remove')" :aria-label="t('Remove {0}', w.label)" @click="remove(w)"><span class="lucide-trash-2 size-4" /></button>
              </div>
            </div>
            <div class="mt-3 flex flex-wrap gap-1.5">
              <span v-for="b in w.beds" :key="b.name" class="group inline-flex items-center gap-1 rounded-full border py-1 pl-2.5 pr-1 text-[12.5px]"
                :class="b.occupied ? 'border-warn/30 bg-warn-soft text-warn' : 'border-line bg-card text-ink-soft'">
                <span class="lucide-bed-single size-3.5" />
                <button class="hover:underline disabled:no-underline" :disabled="b.occupied" @click="editUnit('bed', b, w)">{{ b.label }}</button>
                <span v-if="b.occupied" class="pr-1.5 text-[11px] font-semibold">{{ t('occupied') }}</span>
                <button v-else class="flex size-5 items-center justify-center rounded-full text-ink-faint hover:bg-paper hover:text-alert"
                  :aria-label="t('Remove {0}', b.label)" @click="remove(b)"><span class="lucide-x size-3" /></button>
              </span>
              <button class="inline-flex items-center gap-1 rounded-full border border-dashed border-line-strong px-2.5 py-1 text-[12.5px] font-medium text-ink-mute transition hover:text-ink"
                @click="editUnit('bed', null, w)"><span class="lucide-plus size-3.5" />{{ t('Bed') }}</button>
            </div>
          </li>
        </ul>
      </Panel>
    </div>

    <CenterSheet v-model:open="centerSheet" :center="center" @saved="load" />
    <StaffSheet v-model:open="personSheet" :person="person" :centers="centers" :center="name" @saved="load" />

    <Sheet v-model:open="unit.open" :title="unitTitle" :icon="unit.kind === 'ward' ? 'lucide-door-open' : 'lucide-bed-single'" size="sm">
      <form @submit.prevent="saveUnit">
        <FormControl v-model="unit.label" :label="unit.kind === 'ward' ? t('Name of the ward') : t('Name or number of the bed')" required size="lg" variant="outline" />
        <p v-if="unit.error" class="mt-3 flex items-center gap-2 rounded-[12px] bg-alert-soft px-3.5 py-2.5 text-[13px] text-alert">
          <span class="lucide-circle-alert size-4 shrink-0" />{{ unit.error }}
        </p>
      </form>
      <template #actions>
        <Btn variant="ghost" :label="t('Cancel')" @click="unit.open = false" />
        <Btn variant="primary" :label="t('Save')" :loading="unit.saving" @click="saveUnit" />
      </template>
    </Sheet>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { FormControl, dialog, toast } from 'frappe-ui'
import PageHeader from '@/components/PageHeader.vue'
import Panel from '@/components/Panel.vue'
import Btn from '@/components/Btn.vue'
import Sheet from '@/components/Sheet.vue'
import EmptyState from '@/components/EmptyState.vue'
import CenterSheet from '@/components/admin/CenterSheet.vue'
import StaffList from '@/components/admin/StaffList.vue'
import StaffSheet from '@/components/admin/StaffSheet.vue'
import { get, post } from '@/api'
import { N } from '@/admin'
import { t } from '@/i18n'

const props = defineProps({ name: String })
const centers = ref([])
const staff = ref(null)
const wards = ref(null)
const centerSheet = ref(false)
const personSheet = ref(false)
const person = ref(null)
const unit = reactive({ open: false, kind: 'ward', name: null, ward: null, label: '', error: '', saving: false })

const center = computed(() => centers.value.find((c) => c.name === props.name))
const bedCount = computed(() => wards.value.reduce((n, w) => n + w.beds.length, 0))
const unitTitle = computed(() => unit.kind === 'ward'
  ? (unit.name ? t('Rename the ward') : t('Add a ward'))
  : (unit.name ? t('Rename the bed') : t('Add a bed to {0}', unit.ward?.label)))

function editPerson(u) {
  person.value = u
  personSheet.value = true
}

function editUnit(kind, row = null, ward = null) {
  Object.assign(unit, { open: true, kind, name: row?.name || null, ward, label: row?.label || '', error: '', saving: false })
}

async function saveUnit() {
  unit.error = ''
  if (!unit.label.trim()) return (unit.error = t('Please enter a name'))
  unit.saving = true
  try {
    if (unit.kind === 'ward') await post(N('save_ward'), { label: unit.label, center: props.name, name: unit.name || undefined })
    else await post(N('save_bed'), { label: unit.label, ward: unit.ward?.name, name: unit.name || undefined })
    unit.open = false
    toast.success(t('Saved'))
    loadWards()
  } catch (e) {
    unit.error = e.message
  } finally {
    unit.saving = false
  }
}

function remove(row) {
  dialog.danger({
    title: t('Remove {0}?', row.label),
    confirmLabel: t('Remove'),
    onConfirm: async () => {
      try {
        await post(N('remove_unit'), { name: row.name })
        toast.success(t('Removed'))
        loadWards()
      } catch (e) {
        toast.error(e.message)
      }
    },
  })
}

async function loadWards() {
  wards.value = await get(N('center_wards'), { center: props.name }).catch((e) => (toast.error(e.message), []))
}

async function load() {
  try {
    ;[centers.value, staff.value] = await Promise.all([get(N('health_centers')), get(N('staff'), { center: props.name })])
  } catch (e) {
    toast.error(e.message)
    staff.value = []
  }
  loadWards()
}
onMounted(load)
</script>
