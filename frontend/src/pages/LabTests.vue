<template>
  <div>
    <PageHeader :eyebrow="t('Care')" :title="t('Laboratory tests')" :subtitle="t('The tests a doctor can ask for in a consultation. The list is the same for every center.')">
      <template #actions>
        <Btn v-if="can('treatment_type.edit')" variant="primary" icon="lucide-plus" :label="t('New laboratory test')" @click="openForm" />
      </template>
    </PageHeader>

    <label v-if="tests?.length" class="relative mb-5 block">
      <span class="lucide-search pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-ink-mute" />
      <input v-model="search" type="search" :placeholder="t('Search a laboratory test…')" :aria-label="t('Search a laboratory test…')"
        class="h-11 w-full rounded-full border border-line bg-card pl-11 pr-4 text-[14px] text-ink shadow-card outline-none transition placeholder:text-ink-faint focus:border-apo-mid focus:ring-4 focus:ring-apo/10" />
    </label>

    <div v-if="!tests" class="surface divide-y divide-line"><div v-for="i in 6" :key="i" class="h-14 animate-pulse" /></div>
    <div v-else-if="!shown.length" class="surface">
      <EmptyState icon="lucide-flask-conical" :title="tests.length ? t('No laboratory test found') : t('No laboratory tests in the list')"
        :text="tests.length ? t('Try another name.') : t('Add the tests your doctors ask for.')" />
    </div>
    <template v-else>
      <p class="mb-2 text-[12.5px] text-ink-mute">{{ t('{0} laboratory test(s)', shown.length) }}</p>
      <ul class="surface overflow-hidden">
        <li v-for="x in shown" :key="x.name" class="flex min-h-14 items-center gap-3 border-b border-line/70 py-2 pl-5 pr-3 last:border-0">
          <span class="lucide-flask-conical size-4 shrink-0 text-info" />
          <span class="min-w-0 flex-1 break-words text-[14.5px] font-semibold text-ink">{{ t(x.name) }} <PendingTag :show="x.pending" /></span>
          <span class="shrink-0 text-[12.5px] text-ink-mute tabular">{{ t('Asked {0} time(s)', x.used) }}</span>
          <button v-if="can('catalogue.delete')" type="button" class="flex size-9 shrink-0 items-center justify-center rounded-full text-ink-mute transition hover:bg-alert-soft hover:text-alert"
            :aria-label="t('Delete') + ' ' + t(x.name)" @click="remove(x)"><span class="lucide-trash-2 size-4" /></button>
        </li>
      </ul>
    </template>

    <Sheet v-model:open="form.open" :title="t('New laboratory test')" :message="t('It joins the list of every center')" icon="lucide-flask-conical" theme="green" size="md">
      <form class="space-y-4" @submit.prevent="save">
        <FormControl v-model="form.name" variant="outline" :label="t('Name of the test')" required size="lg" maxlength="100" :placeholder="t('e.g. Serum zinc')" />
        <ErrorMessage :message="form.error" />
      </form>
      <template #actions>
        <Btn variant="ghost" :label="t('Cancel')" @click="form.open = false" />
        <Btn variant="primary" icon="lucide-check" :label="t('Add to the list')" :loading="form.saving" @click="save" />
      </template>
    </Sheet>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ErrorMessage, FormControl, dialog, toast } from 'frappe-ui'
import Btn from '@/components/Btn.vue'
import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import PendingTag from '@/components/PendingTag.vue'
import Sheet from '@/components/Sheet.vue'
import { get, write } from '@/api'
import { saved } from '@/offline/notify'
import { t } from '@/i18n'
import { can } from '@/session'
import { ui, changed, L } from '@/ui'

const tests = ref(null)
const search = ref('')
const form = reactive({ open: false, name: '', error: '', saving: false })

const plain = (v) => v.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
const shown = computed(() => {
  const q = plain(search.value.trim())
  return (tests.value || []).filter((x) => plain(x.name).includes(q) || plain(t(x.name)).includes(q)).sort((a, b) => t(a.name).localeCompare(t(b.name)))
})

const openForm = () => Object.assign(form, { open: true, name: '', error: '' })

async function save() {
  form.error = ''
  const name = form.name.trim().replace(/\s+/g, ' ')
  if (!name) return (form.error = t('Please enter the name of the laboratory test.'))
  // a test of the starting list is stored in English: its translated name is the same test
  if ((tests.value || []).some((x) => [plain(x.name), plain(t(x.name))].includes(plain(name)))) return (form.error = t('This laboratory test is already in the list'))
  form.saving = true
  try {
    const res = await write(L('add_lab_test'), { name }, t('New laboratory test'), { summary: name })
    form.open = false
    search.value = ''
    saved(res, t('Laboratory test added'), name)
    changed()
  } catch (e) {
    form.error = e.message
  } finally {
    form.saving = false
  }
}

function remove(x) {
  dialog.danger({
    title: t('Delete {0}?', t(x.name)), message: t('It is removed from the list of every center. Tests already asked stay in the patient files.'), confirmLabel: t('Delete'),
    onConfirm: async () => {
      try {
        const res = await write(L('delete_lab_test'), { name: x.name }, t('Delete a laboratory test'), { summary: t(x.name) })
        saved(res, t('Laboratory test deleted'), t(x.name))
        changed()
      } catch (e) {
        toast.error(e.message)
      }
    },
  })
}

async function load() {
  try {
    tests.value = await get(L('lab_tests'))
  } catch (e) {
    toast.error(e.message)
  }
}
watch(() => ui.version, load, { immediate: true })
</script>
