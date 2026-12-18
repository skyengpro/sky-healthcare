<template>
  <div v-if="!rows" class="surface divide-y divide-line"><div v-for="i in 5" :key="i" class="h-[68px] animate-pulse" /></div>
  <div v-else-if="!rows.length" class="surface"><EmptyState icon="lucide-users-round" :title="t('No staff yet')" /></div>
  <template v-else>
    <!-- desktop table -->
    <div class="surface hidden overflow-hidden lg:block">
      <table class="w-full text-left">
        <thead>
          <tr class="border-b border-line text-[12px] text-ink-mute">
            <th class="py-3.5 pl-6 pr-3 font-medium">{{ t('Person') }}</th>
            <th v-if="showCenter" class="px-3 py-3.5 font-medium">{{ t('Health center') }}</th>
            <th class="px-3 py-3.5 font-medium">{{ t('Roles') }}</th>
            <th class="px-3 py-3.5 font-medium">{{ t('Last seen') }}</th>
            <th class="w-px py-3.5 pl-1 pr-6" />
          </tr>
        </thead>
        <tbody>
          <tr v-for="u in rows" :key="u.name" class="cursor-pointer border-b border-line/70 transition last:border-0 hover:bg-paper/60" @click="emit('edit', u)">
            <!-- takes the width left by the other columns, and cuts a long name or email -->
            <td class="w-full max-w-0 py-3.5 pl-6 pr-3" :class="!u.enabled && 'opacity-60'">
              <div class="flex items-center gap-3">
                <Initials :name="u.full_name" />
                <div class="min-w-0">
                  <div class="truncate text-[14.5px] font-semibold text-ink">{{ u.full_name }}</div>
                  <div class="mt-0.5 truncate text-[12.5px] text-ink-mute">{{ u.email }}</div>
                </div>
              </div>
            </td>
            <td v-if="showCenter" class="min-w-[150px] px-3 py-3.5 text-[13.5px] text-ink-soft">{{ centerLabel(u.center) || t('No center') }}</td>
            <td class="px-3 py-3.5">
              <div class="flex gap-1"><span v-for="r in u.roles" :key="r" :class="badge(r)">{{ t(roleLabel(r)) }}</span></div>
            </td>
            <td class="whitespace-nowrap px-3 py-3.5 text-[13px]" :class="u.enabled ? 'text-ink-mute' : 'text-alert'">
              {{ !u.enabled ? t('Disabled') : u.last_login ? date(u.last_login) : t('never logged in') }}
            </td>
            <td class="py-3.5 pl-1 pr-6"><Btn size="sm" icon="lucide-pencil" :label="t('Edit')" @click.stop="emit('edit', u)" /></td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- phone and tablet rows -->
    <ul class="surface divide-y divide-line/70 overflow-hidden lg:hidden">
      <li v-for="u in rows" :key="u.name">
        <button class="flex w-full items-center gap-3 p-4 text-left active:bg-paper" @click="emit('edit', u)">
          <Initials :name="u.full_name" :class="!u.enabled && 'opacity-60'" />
          <span class="min-w-0 flex-1">
            <span class="block truncate text-[15px] font-semibold text-ink">{{ u.full_name }}</span>
            <span class="mt-0.5 block truncate text-[12.5px] text-ink-mute">{{ u.email }}</span>
            <span v-if="showCenter" class="mt-0.5 block truncate text-[12.5px] text-ink-soft">{{ centerLabel(u.center) || t('No center') }}</span>
            <span class="mt-2 flex flex-wrap items-center gap-1">
              <span v-for="r in u.roles" :key="r" :class="badge(r)">{{ t(roleLabel(r)) }}</span>
              <span class="pl-1 text-[12px]" :class="u.enabled ? 'text-ink-mute' : 'text-alert'">
                {{ !u.enabled ? t('Disabled') : u.last_login ? t('last seen {0}', date(u.last_login)) : t('never logged in') }}
              </span>
            </span>
          </span>
          <span class="lucide-chevron-right size-4 shrink-0 text-ink-faint" />
        </button>
      </li>
    </ul>
  </template>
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
const badge = (role) => ['whitespace-nowrap rounded-full px-2.5 py-1 text-[11.5px] font-semibold',
  role === 'Clinic Admin' ? 'bg-ink text-on-ink' : 'bg-apo-soft text-apo-deep']
</script>
