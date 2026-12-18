<template>
  <div>
    <PageHeader :eyebrow="t('Administration')" :title="t('Staff')"
      :subtitle="t('Each person works in one center at a time. A transfer keeps what they did in their previous center.')">
      <template #actions>
        <Btn variant="primary" icon="lucide-user-plus" :label="t('Add a person')" @click="edit(null)" />
      </template>
    </PageHeader>

    <div class="mb-4 max-w-xs">
      <FormControl v-model="filter" type="select" size="md" variant="outline" :aria-label="t('Health center')"
        :options="[{ label: t('All centers'), value: '' }, ...centers.map((c) => ({ label: c.center_name, value: c.name }))]" />
    </div>
    <StaffList :rows="shown" :centers="centers" show-center @edit="edit" />
    <StaffSheet v-model:open="open" :person="person" :centers="centers" :center="filter" @saved="load" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { FormControl, toast } from 'frappe-ui'
import PageHeader from '@/components/PageHeader.vue'
import Btn from '@/components/Btn.vue'
import StaffList from '@/components/admin/StaffList.vue'
import StaffSheet from '@/components/admin/StaffSheet.vue'
import { get } from '@/api'
import { N } from '@/admin'
import { t } from '@/i18n'

const rows = ref(null)
const centers = ref([])
const filter = ref('')
const open = ref(false)
const person = ref(null)
const shown = computed(() => rows.value && (filter.value ? rows.value.filter((r) => r.center === filter.value) : rows.value))

function edit(u) {
  person.value = u
  open.value = true
}

async function load() {
  try {
    ;[rows.value, centers.value] = await Promise.all([get(N('staff')), get(N('health_centers'))])
  } catch (e) {
    toast.error(e.message)
    rows.value = []
  }
}
onMounted(load)
</script>
