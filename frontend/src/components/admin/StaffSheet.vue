<template>
  <Sheet :open="open" :title="person ? t('Edit {0}', person.full_name) : t('Add a person')" icon="lucide-user-round"
    @update:open="emit('update:open', $event)">
    <form class="space-y-5" @submit.prevent="save">
      <FormControl v-model="form.full_name" :label="t('Full name')" required size="lg" variant="outline" />
      <FormControl v-model="form.email" type="email" :label="t('Email (used to log in)')" required size="lg" variant="outline" :disabled="!!person" />
      <div>
        <FormControl v-model="form.center" type="select" :label="t('Health center')" required size="lg" variant="outline"
          :options="[{ label: t('Choose a center'), value: '' }, ...openCenters.map((c) => ({ label: c.center_name, value: c.name }))]" />
        <p v-if="moving" class="mt-1.5 flex gap-1.5 text-[12.5px] text-warn">
          <span class="lucide-arrow-right-left mt-0.5 size-3.5 shrink-0" />
          {{ t('Transfer: what they did at {0} stays there. From now on their work is recorded at {1}.', centerLabel(person.center), centerLabel(form.center)) }}
        </p>
      </div>
      <div>
        <div class="mb-2 text-[13px] font-semibold text-ink">{{ t('Roles') }}</div>
        <div class="grid gap-2 sm:grid-cols-2">
          <button v-for="r in session.roles" :key="r" type="button" role="checkbox" :aria-checked="form.roles.includes(r)"
            class="flex gap-3 rounded-[14px] border p-3.5 text-left transition"
            :class="form.roles.includes(r) ? 'border-apo/40 bg-apo-mist ring-1 ring-apo/30' : 'border-line bg-card hover:border-line-strong'"
            @click="toggle(r)">
            <span class="mt-0.5 flex size-4 shrink-0 items-center justify-center rounded border"
              :class="form.roles.includes(r) ? 'border-apo bg-apo text-on-apo' : 'border-line-strong'">
              <span v-if="form.roles.includes(r)" class="lucide-check size-3" />
            </span>
            <span>
              <span class="block text-[14px] font-semibold text-ink">{{ t(roleLabel(r)) }}</span>
              <span v-if="roleText(r)" class="mt-0.5 block text-[12.5px] text-ink-mute">{{ t(roleText(r)) }}</span>
            </span>
          </button>
        </div>
        <div v-if="confirmManager" class="mt-3 rounded-[12px] bg-warn-soft px-3.5 py-3">
          <FormControl v-model="form.confirm_admin" type="checkbox" :label="t('Also center manager at {0}', centerLabel(form.center))" />
          <p class="mt-1 text-[12.5px] text-ink-soft">{{ t('This role gives authority over the new center. Confirm it, or remove the role.') }}</p>
        </div>
      </div>
      <PasswordField v-model="form.password" autocomplete="new-password" size="lg" variant="outline" :required="!person"
        :label="person ? t('New password (leave empty to keep)') : t('Password')"
        :description="t('At least 8 characters, with letters and numbers. Share it with the person privately.')" />
      <FormControl v-if="person" v-model="form.enabled" type="checkbox" :label="t('Can log in')" />

      <div v-if="person && history.length">
        <div class="mb-2 text-[13px] font-semibold text-ink">{{ t('Centers and roles over time') }}</div>
        <ol class="space-y-1.5">
          <li v-for="(h, i) in history" :key="i" class="rounded-[12px] bg-paper px-3.5 py-2.5 text-[13px]">
            <div class="flex items-start justify-between gap-3">
              <span class="font-medium text-ink">{{ h.kind === 'roles' ? t('Roles changed') : centerLabel(h.health_center) }}</span>
              <span class="shrink-0 text-ink-mute tabular">
                {{ h.kind === 'roles' ? date(h.at) : `${date(h.from_datetime)} → ${h.to_datetime ? date(h.to_datetime) : t('now')}` }}
              </span>
            </div>
            <div v-if="h.roles?.length" class="text-ink-soft">{{ t('Roles on arrival: {0}', roleNames(h.roles)) }}</div>
            <div v-if="h.added?.length" class="text-ink-soft">{{ t('Given: {0}', roleNames(h.added)) }}</div>
            <div v-if="h.removed?.length" class="text-ink-soft">{{ t('Taken away: {0}', roleNames(h.removed)) }}</div>
            <div v-if="h.by" class="text-[12.5px] text-ink-mute">{{ t('By {0}', h.by) }}</div>
          </li>
        </ol>
      </div>

      <p v-if="error" class="flex items-center gap-2 rounded-[12px] bg-alert-soft px-3.5 py-2.5 text-[13px] text-alert">
        <span class="lucide-circle-alert size-4 shrink-0" />{{ error }}
      </p>
    </form>
    <template #actions>
      <Btn variant="ghost" :label="t('Cancel')" @click="emit('update:open', false)" />
      <Btn variant="primary" :label="t('Save')" :loading="saving" @click="save" />
    </template>
  </Sheet>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { FormControl, toast } from 'frappe-ui'
import Sheet from '@/components/Sheet.vue'
import Btn from '@/components/Btn.vue'
import PasswordField from '@/components/PasswordField.vue'
import { get, post } from '@/api'
import { N, needsManagerConfirm, roleLabel, roleText } from '@/admin'
import { date } from '@/format'
import { t } from '@/i18n'
import { session } from '@/session'

// centers: every center (closed ones too, to name past assignments); center: the one to start with
const props = defineProps({ open: Boolean, person: Object, centers: { type: Array, default: () => [] }, center: String })
const emit = defineEmits(['update:open', 'saved'])
const form = reactive({ roles: [] })
const history = ref([])
const saving = ref(false)
const error = ref('')

const openCenters = computed(() => props.centers.filter((c) => c.enabled))
const centerLabel = (name) => props.centers.find((c) => c.name === name)?.center_name || name
const moving = computed(() => props.person?.center && form.center && form.center !== props.person.center)

const confirmManager = computed(() => needsManagerConfirm(props.person, form))
const roleNames = (roles) => roles.map((r) => t(roleLabel(r))).join(', ')

const toggle = (r) => (form.roles = form.roles.includes(r) ? form.roles.filter((x) => x !== r) : [...form.roles, r])

// a confirmation is for one center: choosing another asks again
watch(() => form.center, () => (form.confirm_admin = false))

watch(() => props.open, async (open) => {
  if (!open) return
  const p = props.person
  Object.assign(form, p
    ? { full_name: p.full_name, email: p.email || p.name, center: p.center || '', roles: [...p.roles], password: '', enabled: !!p.enabled, confirm_admin: false }
    : { full_name: '', email: '', center: props.center || '', roles: [], password: '', enabled: true, confirm_admin: false })
  error.value = ''
  history.value = []
  if (p) history.value = (await get(N('staff_history'), { email: p.name }).catch(() => [])) || []
}, { immediate: true })

async function save() {
  error.value = ''
  if (!form.full_name?.trim() || !form.email?.trim()) return (error.value = t('Please enter the name and email.'))
  if (!form.center) return (error.value = t('Please choose an open health center'))
  if (!form.roles.length) return (error.value = t('Please choose at least one role'))
  if (!props.person && !form.password) return (error.value = t('Please set a password.'))
  if (confirmManager.value && !form.confirm_admin) {
    return (error.value = t('Please confirm that this person also manages the new center, or remove that role.'))
  }
  saving.value = true
  try {
    const res = await post(N('save_staff'), {
      email: form.email, full_name: form.full_name, center: form.center, roles: form.roles,
      password: form.password || undefined, enabled: form.enabled ? 1 : 0,
      confirm_admin: confirmManager.value && form.confirm_admin ? 1 : 0,
    })
    toast.success(res.moved && props.person ? t('{0} moved to {1}', form.full_name, centerLabel(form.center))
      : props.person ? t('Saved') : t('{0} can now log in', form.full_name))
    emit('update:open', false)
    emit('saved', res.name)
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}
</script>
