<template>
  <div class="min-h-screen md:flex">
    <aside class="sticky top-0 hidden h-screen w-[248px] shrink-0 flex-col border-r border-line bg-card md:flex">
      <div class="px-6 pb-6 pt-6">
        <RouterLink to="/admin" :aria-label="t('Health centers')"><Logo :subtitle="t('Network administration')" /></RouterLink>
      </div>
      <nav class="flex-1 overflow-y-auto px-3">
        <p class="eyebrow mb-2 px-3">{{ t('Administration') }}</p>
        <RouterLink v-for="item in items" :key="item.to" :to="item.to" custom v-slot="{ navigate, isActive, isExactActive }">
          <a :href="'/sky-healthcare' + item.to" class="group mb-0.5 flex items-center gap-3 rounded-[12px] px-3 py-2.5 text-[14px] transition"
            :class="active(item, isActive, isExactActive) ? 'bg-paper-deep font-semibold text-ink' : 'font-medium text-ink-soft hover:bg-paper hover:text-ink'"
            @click="navigate">
            <span :class="[item.icon, active(item, isActive, isExactActive) ? 'text-apo' : 'text-ink-mute group-hover:text-ink-soft']" class="size-[18px] shrink-0" />
            {{ t(item.label) }}
          </a>
        </RouterLink>
      </nav>
      <div class="p-3">
        <Dropdown :options="userMenu" side="top" align="start">
          <template #default>
            <button class="flex w-full items-center gap-3 rounded-[12px] p-2 text-left transition hover:bg-paper">
              <Initials :name="session.user.full_name" />
              <div class="min-w-0 flex-1">
                <div class="truncate text-[13.5px] font-semibold text-ink">{{ session.user.full_name }}</div>
                <div class="truncate text-[12px] text-ink-mute">{{ t('Network administrator') }}</div>
              </div>
              <span class="lucide-chevrons-up-down size-4 text-ink-faint" />
            </button>
          </template>
        </Dropdown>
      </div>
    </aside>

    <div class="flex min-w-0 flex-1 flex-col">
      <header class="sticky top-0 z-20 flex h-[60px] items-center gap-2 bg-paper/85 px-4 backdrop-blur-md md:h-16 md:px-8 lg:px-10">
        <RouterLink to="/admin" class="md:hidden" :aria-label="t('Health centers')"><Logo mark-class="size-9" /></RouterLink>
        <div class="flex-1" />
        <div class="flex items-center rounded-full border border-line bg-card p-0.5" role="group" :aria-label="t('Language')">
          <button v-for="l in ['fr', 'en']" :key="l" class="rounded-full px-2.5 py-1 text-[11.5px] font-semibold uppercase tracking-wide transition"
            :class="lang === l ? 'bg-ink text-on-ink' : 'text-ink-mute hover:text-ink'" @click="setLanguage(l)">{{ l }}</button>
        </div>
        <button class="hidden size-10 items-center justify-center rounded-full border border-line bg-card text-ink-soft shadow-card transition hover:text-ink sm:flex"
          :title="isDark ? t('Light theme') : t('Dark theme')" :aria-label="isDark ? t('Light theme') : t('Dark theme')"
          @click="setTheme(isDark ? 'light' : 'dark')">
          <span :class="isDark ? 'lucide-sun' : 'lucide-moon'" class="size-[17px]" />
        </button>
        <div class="md:hidden">
          <Dropdown :options="userMenu" align="end">
            <template #default>
              <button class="rounded-full" :aria-label="t('My account')"><Initials :name="session.user.full_name" /></button>
            </template>
          </Dropdown>
        </div>
      </header>

      <main class="mx-auto w-full max-w-[1200px] flex-1 px-4 pb-32 pt-3 md:px-8 md:pb-14 md:pt-5 lg:px-10">
        <slot />
      </main>
    </div>

    <nav class="fixed inset-x-3 bottom-[max(12px,env(safe-area-inset-bottom))] z-30 mx-auto max-w-[360px] md:hidden">
      <div class="grid grid-cols-3 rounded-[24px] border border-line bg-card/95 px-1 py-1 shadow-lift backdrop-blur">
        <RouterLink v-for="item in items" :key="item.to" :to="item.to" custom v-slot="{ navigate, isActive, isExactActive }">
          <a :href="'/sky-healthcare' + item.to" class="relative flex flex-col items-center gap-0.5 py-1.5"
            :class="active(item, isActive, isExactActive) ? 'text-ink' : 'text-ink-mute'" @click="navigate">
            <span :class="item.icon" class="size-[19px]" />
            <span class="text-[10.5px] font-semibold">{{ t(item.label) }}</span>
          </a>
        </RouterLink>
      </div>
    </nav>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { Dropdown } from 'frappe-ui'
import Logo from '@/components/Logo.vue'
import Initials from '@/components/Initials.vue'
import { lang, setLanguage, t } from '@/i18n'
import { isDark, setTheme } from '@/theme'
import { session, logout } from '@/session'

const route = useRoute()
const items = [
  { to: '/admin', label: 'Health centers', icon: 'lucide-hospital', exact: true },
  { to: '/admin/staff', label: 'Staff', icon: 'lucide-id-card' },
  { to: '/admin/patients', label: 'Patients', icon: 'lucide-users-round' },
]
// a center's own page belongs to "Health centers"
const active = (item, isActive, isExactActive) => (item.exact ? isExactActive || route.name === 'admin-center' : isActive)

const userMenu = computed(() => [
  { label: isDark.value ? t('Light theme') : t('Dark theme'), icon: isDark.value ? 'lucide-sun' : 'lucide-moon', onClick: () => setTheme(isDark.value ? 'light' : 'dark') },
  { label: lang.value === 'fr' ? 'English' : 'Français', icon: 'lucide-languages', onClick: () => setLanguage(lang.value === 'fr' ? 'en' : 'fr') },
  { label: t('Log out'), icon: 'lucide-log-out', theme: 'red', onClick: logout },
])
</script>
