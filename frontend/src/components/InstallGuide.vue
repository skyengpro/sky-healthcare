<template>
  <!-- When the browser sent no install offer: these steps lead to its own menu (Share menu on Safari) -->
  <Sheet :open="install.guideOpen" :title="t('Install the app')" :message="t(message)" icon="lucide-download" theme="green"
    @update:open="install.guideOpen = $event">
    <p v-if="!install.secure" class="flex items-start gap-2 rounded-[12px] border border-line bg-paper px-3.5 py-3 text-[13px] text-ink-soft">
      <span class="lucide-shield-alert mt-0.5 size-4 shrink-0 text-apo" />
      {{ t('Ask your administrator for the address that starts with https, then open the app from it.') }}
    </p>
    <ol v-else class="space-y-3">
      <li v-for="(step, i) in steps" :key="i" class="flex items-start gap-3 rounded-[12px] border border-line bg-paper px-3.5 py-3">
        <span class="flex size-9 shrink-0 items-center justify-center rounded-full bg-card text-apo shadow-card">
          <span :class="step.icon" class="size-[18px]" />
        </span>
        <div class="min-w-0 flex-1">
          <p class="text-[13.5px] font-semibold text-ink">{{ i + 1 }}. {{ t(step.title) }}</p>
          <p v-if="step.hint" class="mt-0.5 text-[12.5px] leading-snug text-ink-mute">{{ t(step.hint) }}</p>
        </div>
      </li>
    </ol>
    <template #actions>
      <Btn variant="brand" :label="t('Got it')" @click="install.guideOpen = false" />
    </template>
  </Sheet>
</template>

<script setup>
import { computed } from 'vue'
import Sheet from './Sheet.vue'
import Btn from './Btn.vue'
import { install, guideKind } from '@/install'
import { t } from '@/i18n'

const PHONE = [
  {
    icon: 'lucide-share',
    title: 'Tap the Share button.',
    hint: 'At the bottom of the screen on iPhone, at the top on iPad. If you do not see it, tap the ••• button first.',
  },
  { icon: 'lucide-square-plus', title: 'Choose Add to Home Screen.', hint: 'Scroll down the list if you do not see it.' },
  { icon: 'lucide-check', title: 'Tap Add.', hint: 'The app then opens from its icon on your home screen and works offline.' },
]
const MAC = [
  { icon: 'lucide-share', title: 'Click the Share button.', hint: 'In the Safari toolbar, at the top right. Add to Dock is also in the File menu.' },
  { icon: 'lucide-app-window', title: 'Choose Add to Dock.' },
  { icon: 'lucide-check', title: 'Click Add.', hint: 'The app then opens from the Dock and Launchpad, like any other app.' },
]
// Android does not install from the Share menu: Chrome (and Samsung Internet) install from their own menu.
const ANDROID = [
  {
    icon: 'lucide-ellipsis-vertical',
    title: 'Open the browser menu.',
    hint: 'In Chrome, the ⋮ button at the top right. In Samsung Internet, the ≡ button at the bottom.',
  },
  {
    icon: 'lucide-square-plus',
    title: 'Choose Install app, or Add to Home screen.',
    hint: 'If Open app appears instead, the app is already installed: look for its icon on the home screen.',
  },
  { icon: 'lucide-check', title: 'Tap Install.', hint: 'The app then opens from its icon on your home screen and works offline.' },
]
const BROWSER = [
  {
    icon: 'lucide-ellipsis-vertical',
    title: 'Open the browser menu.',
    hint: 'In Chrome and Edge, the ⋮ or ⋯ button at the top right. An install icon may also show at the right of the address bar.',
  },
  { icon: 'lucide-app-window', title: 'Choose Install app.', hint: 'In Chrome it can be under Cast, save and share.' },
  { icon: 'lucide-check', title: 'Click Install.', hint: 'The app then opens in its own window, like any other app.' },
]
const STEPS = { ios: PHONE, mac: MAC, android: ANDROID, browser: BROWSER }
const steps = computed(() => STEPS[guideKind])
const message = computed(() => {
  if (!install.secure) return 'This address is not secure, so the browser cannot install the app.'
  return guideKind === 'ios' || guideKind === 'mac'
    ? 'Safari installs it from its Share menu, in three steps.'
    : 'Your browser installs it from its menu, in three steps.'
})
</script>
