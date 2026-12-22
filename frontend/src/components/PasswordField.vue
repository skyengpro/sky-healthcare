<template>
  <FormControl v-model="model" :type="shown ? 'text' : 'password'" v-bind="$attrs">
    <template #suffix>
      <button type="button" class="flex size-7 items-center justify-center rounded-full text-ink-mute transition hover:bg-paper hover:text-ink"
        :aria-label="shown ? t('Hide password') : t('Show password')" :aria-pressed="shown" @pointerdown.prevent @click="toggle">
        <span :class="shown ? 'lucide-eye-off' : 'lucide-eye'" class="size-4" />
      </button>
    </template>
  </FormControl>
</template>

<script setup>
// A password input with an eye that shows what is typed. It hides again by itself after a short while.
import { onBeforeUnmount, ref } from 'vue'
import { FormControl } from 'frappe-ui'
import { t } from '@/i18n'

defineOptions({ inheritAttrs: false })
const model = defineModel()
const SHOWN_FOR = 10000
const shown = ref(false)
let timer = null

function toggle() {
  clearTimeout(timer)
  shown.value = !shown.value
  if (shown.value) timer = setTimeout(() => (shown.value = false), SHOWN_FOR)
}
onBeforeUnmount(() => clearTimeout(timer))
</script>
