<template>
  <div class="flex min-h-screen items-center justify-center px-6">
    <div class="surface w-full max-w-md p-8 text-center">
      <div class="mx-auto mb-4 flex size-12 items-center justify-center rounded-full bg-warn-soft text-warn">
        <span class="lucide-lock size-5" />
      </div>
      <h1 class="font-display text-[24px] text-ink">{{ t('No access for now') }}</h1>
      <p class="mt-2 text-[14px] text-ink-mute">{{ session.blocked }}</p>
      <Btn class="mt-6" variant="primary" icon="lucide-log-out" :label="t('Log out')" @click="logout" />
    </div>
  </div>
</template>

<script setup>
import Btn from './Btn.vue'
import { t } from '@/i18n'
import { session, logout } from '@/session'
</script>
