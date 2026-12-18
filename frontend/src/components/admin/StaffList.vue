<template>
  <div v-if="!rows" class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3"><div v-for="i in 3" :key="i" class="surface h-40 animate-pulse" /></div>
  <div v-else-if="!rows.length" class="surface"><EmptyState icon="lucide-users-round" :title="t('No staff yet')" /></div>
  <ul v-else class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
    <li v-for="u in rows" :key="u.name" class="surface flex flex-col p-5" :class="!u.enabled && 'opacity-60'">
      <div class="flex items-start justify-between gap-3">
        <Initials :name="u.full_name" size="lg" />
        <div class="flex flex-wrap justify-end gap-1">
          <span v-for="r in u.roles" :key="r" class="rounded-full px-2.5 py-1 text-[11.5px] font-semibold"
            :class="r === 'Clinic Admin' ? 'bg-ink text-on-ink' : 'bg-apo-soft text-apo-deep'">{{ t(roleLabel(r)) }}</span>
        </div>
      </div>
      <div class="mt-4 font-display text-[21px] leading-tight text-ink">{{ u.full_name }}</div>
      <div class="mt-1 truncate text-[13px] text-ink-mute">{{ u.email }}</div>
      <div v-if="showCenter" class="mt-2 flex items-center gap-1.5 text-[13px] text-ink-soft">
        <span class="lucide-hospital size-3.5 text-ink-mute" />{{ centerLabel(u.center) || t('No center') }}
      </div>
      <div class="mt-5 flex items-center justify-between border-t border-line pt-4">
        <span class="flex items-center gap-1.5 text-[12.5px]" :class="u.enabled ? 'text-ink-mute' : 'text-alert'">
          <span class="size-1.5 rounded-full" :class="u.enabled ? (u.last_login ? 'bg-apo-mid' : 'bg-ink-faint') : 'bg-alert'" />
          {{ !u.enabled ? t('Disabled') : u.last_login ? t('last seen {0}', date(u.last_login)) : t('never logged in') }}
        </span>
        <Btn size="sm" icon="lucide-pencil" :label="t('Edit')" @click="emit('edit', u)" />
      </div>
    </li>
  </ul>
</template>

<script setup>
import Initials from '@/components/Initials.vue'
import Btn from '@/components/Btn.vue'
import EmptyState from '@/components/EmptyState.vue'
import { roleLabel } from '@/admin'
import { date } from '@/format'
import { t } from '@/i18n'

const props = defineProps({ rows: Array, centers: { type: Array, default: () => [] }, showCenter: Boolean })
const emit = defineEmits(['edit'])
const centerLabel = (name) => props.centers.find((c) => c.name === name)?.center_name || name
</script>
