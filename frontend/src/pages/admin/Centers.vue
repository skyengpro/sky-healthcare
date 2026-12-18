<template>
  <div>
    <PageHeader :eyebrow="t('Administration')" :title="t('Health centers')"
      :subtitle="t('Each center has its own store, patients, beds and staff. Nothing is shared between centers except the list of medicines and treatments.')">
      <template #actions>
        <Btn variant="primary" icon="lucide-plus" :label="t('Add a center')" @click="sheet = true" />
      </template>
    </PageHeader>

    <div v-if="!rows" class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3"><div v-for="i in 3" :key="i" class="surface h-44 animate-pulse" /></div>
    <div v-else-if="!rows.length" class="surface"><EmptyState icon="lucide-hospital" :title="t('No health center yet')" /></div>
    <ul v-else class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      <li v-for="c in rows" :key="c.name">
        <RouterLink :to="{ name: 'admin-center', params: { name: c.name } }" class="surface flex h-full flex-col p-5 transition hover:shadow-lift"
          :class="!c.enabled && 'opacity-60'">
          <div class="flex items-start justify-between gap-3">
            <span class="flex size-11 items-center justify-center rounded-full bg-apo-soft text-apo"><span class="lucide-hospital size-5" /></span>
            <span class="rounded-full px-2.5 py-1 text-[11.5px] font-semibold" :class="c.enabled ? 'bg-apo-soft text-apo-deep' : 'bg-alert-soft text-alert'">
              {{ c.enabled ? t('In service') : t('Closed') }}
            </span>
          </div>
          <div class="mt-4 font-display text-[21px] leading-tight text-ink">{{ c.center_name }}</div>
          <div class="mt-1 truncate text-[13px] text-ink-mute">{{ [c.town, c.region].filter(Boolean).join(', ') || c.phone || c.company }}</div>
          <div v-if="c.responsible" class="mb-4 mt-1 truncate text-[13px] text-ink-mute">{{ t('Responsible: {0}', c.responsible) }}</div>
          <div class="mt-auto flex gap-5 border-t border-line pt-4 text-[13px] text-ink-soft">
            <span class="flex items-center gap-1.5"><span class="lucide-users-round size-3.5 text-ink-mute" />{{ t('{0} staff', c.staff) }}</span>
            <span class="flex items-center gap-1.5"><span class="lucide-bed-single size-3.5 text-ink-mute" />{{ c.beds_taken ? t('{0} of {1} beds taken', c.beds_taken, c.beds) : t('{0} beds', c.beds) }}</span>
          </div>
        </RouterLink>
      </li>
    </ul>

    <CenterSheet v-model:open="sheet" @saved="(name) => router.push({ name: 'admin-center', params: { name } })" />
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { toast } from 'frappe-ui'
import PageHeader from '@/components/PageHeader.vue'
import Btn from '@/components/Btn.vue'
import EmptyState from '@/components/EmptyState.vue'
import CenterSheet from '@/components/admin/CenterSheet.vue'
import { get } from '@/api'
import { N } from '@/admin'
import { t } from '@/i18n'

const router = useRouter()
const rows = ref(null)
const sheet = ref(false)

onMounted(async () => {
  try {
    rows.value = await get(N('health_centers'))
  } catch (e) {
    toast.error(e.message)
    rows.value = []
  }
})
</script>
