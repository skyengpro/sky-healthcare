<template>
  <div>
    <ul v-if="modelValue.length" class="mb-3 space-y-2">
      <li v-for="(x, i) in modelValue" :key="x.test" class="flex flex-wrap items-center gap-2 rounded-[14px] border border-line bg-paper/60 py-2 pl-3.5 pr-2">
        <span class="lucide-flask-conical size-4 shrink-0 text-info" />
        <span class="min-w-0 flex-1 break-words text-[14px] font-semibold text-ink">{{ t(x.test) }}</span>
        <button type="button" class="flex size-9 shrink-0 items-center justify-center rounded-full text-ink-mute transition hover:bg-alert-soft hover:text-alert sm:order-last"
          :aria-label="t('Remove') + ' ' + t(x.test)" @click="remove(i)"><span class="lucide-x size-4" /></button>
        <input :value="x.note" maxlength="500" :placeholder="t('e.g. fasting, urgent')" :aria-label="t('Instruction for {0}', t(x.test))"
          class="h-9 w-full rounded-[10px] border border-line bg-card px-3 text-[13.5px] text-ink outline-none transition placeholder:text-ink-faint focus:border-apo-mid focus:ring-4 focus:ring-apo/10 sm:w-64"
          @input="note(i, $event.target.value)" @keydown.enter.prevent />
      </li>
    </ul>

    <!-- the list stays closed until asked for; it keeps no value: each choice becomes a line above -->
    <Combobox v-model:open="open" v-model:query="query" :model-value="null" trigger="button" variant="outline" size="lg" class="w-full"
      :options="options" :filterable="false" :placeholder="t('Add a laboratory test')" :empty-text="t('No laboratory test found')" @update:model-value="(v) => v && add(v)" />
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Combobox } from 'frappe-ui'
import { t } from '@/i18n'

// modelValue: [{ test, note }]; tests: names of the list, the most used first
const props = defineProps({ modelValue: { type: Array, default: () => [] }, tests: { type: Array, default: () => [] } })
const emit = defineEmits(['update:modelValue'])
const open = ref(false)
const query = ref('')
watch(open, () => (query.value = ''))

const plain = (v) => v.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
const typed = computed(() => query.value.trim().replace(/\s+/g, ' '))
// searched by the name on the screen and by the name in the list, so a translated name never makes a second test
const named = (n) => [plain(n), plain(t(n))]
const known = computed(() => [...props.tests, ...props.modelValue.map((x) => x.test)].some((n) => named(n).includes(plain(typed.value))))
const options = computed(() => {
  const q = plain(typed.value)
  const found = props.tests
    .filter((n) => !props.modelValue.some((x) => x.test === n) && named(n).some((v) => v.includes(q)))
    .map((n) => ({ label: t(n), value: n }))
  if (!q || known.value) return found
  return [...found, { type: 'custom', key: 'new', label: t('Add “{0}”', typed.value), description: t('It joins the list of every center'), icon: 'lucide-plus', condition: () => true, onClick: () => add(typed.value) }]
})

const add = (name) => emit('update:modelValue', [...props.modelValue, { test: name, note: '' }])
const note = (i, value) => emit('update:modelValue', props.modelValue.map((x, n) => (n === i ? { ...x, note: value } : x)))
const remove = (i) => emit('update:modelValue', props.modelValue.filter((_, n) => n !== i))
</script>
