<template>
  <span v-if="show" class="inline-flex items-center gap-1 rounded-full bg-info-soft px-2 py-0.5 text-[11.5px] font-semibold text-info">
    <span class="lucide-bed-single size-3" />{{ t('In hospital') }}
  </span>
</template>

<script setup>
import { t } from '@/i18n'

defineProps({ show: Boolean })
</script>
