<!-- The requests to give stock out: who asked, what was decided, and what this person may do about each. -->
<template>
  <div>
    <div class="mb-5 flex items-start gap-3 rounded-[16px] border border-line bg-card/60 px-4 py-3.5 text-[13.5px] text-ink-soft">
      <span class="lucide-info mt-0.5 size-4 shrink-0 text-apo" />
      <p>{{ t('The stock goes down when a clinic administrator approves, not when someone asks.') }}</p>
    </div>

    <div class="scrollbar-none -mx-4 mb-5 flex gap-1.5 overflow-x-auto px-4 md:mx-0 md:px-0">
      <button v-for="s in states" :key="s.value" class="flex shrink-0 items-center gap-2 rounded-full border px-3.5 py-1.5 text-[13px] font-medium transition"
        :class="status === s.value ? 'border-ink bg-ink text-on-ink' : 'border-line bg-card text-ink-soft hover:border-line-strong hover:text-ink'"
        @click="status = s.value">
        {{ t(s.label) }} <span class="tabular" :class="status === s.value ? 'text-on-ink/60' : 'text-ink-faint'">{{ of(s.value).length }}</span>
      </button>
    </div>

    <div v-if="!rows" class="space-y-2.5"><div v-for="i in 4" :key="i" class="surface h-24 animate-pulse" /></div>
    <div v-else-if="!shown.length" class="surface">
      <EmptyState icon="lucide-hand-heart" :title="t('No requests here')" :text="t('Requests to give stock out appear in this list.')" />
    </div>
    <ul v-else class="space-y-2.5">
      <li v-for="r in paged.items.value" :key="r.name" class="surface flex flex-wrap items-start gap-4 p-4 md:p-5" :data-request="r.name">
        <div class="flex size-11 shrink-0 items-center justify-center rounded-full bg-apo-soft text-apo"><span class="lucide-hand-heart size-[18px]" /></div>
        <div class="min-w-0 flex-1">
          <p class="text-[15px] font-semibold text-ink">
            <span v-for="(i, n) in r.items" :key="n">{{ n ? ', ' : '' }}{{ i.medicine_name || i.medicine }} <span class="tabular">× {{ num(i.qty) }}</span></span>
          </p>
          <p class="mt-1 text-[13.5px] text-ink-soft">{{ t(r.reason || '') }}<template v-if="r.recipient"> · {{ r.recipient }}</template></p>
          <p class="mt-1 text-[12.5px] text-ink-mute">
            <template v-if="r.number"><span class="tabular">{{ r.number }}</span> · </template>
            <template v-if="r.requested_by">{{ t('asked by {0}', r.requested_by) }} · </template>{{ date(r.date) }}
          </p>
          <p v-if="r.decided_by" class="mt-0.5 text-[12.5px] text-ink-mute">
            {{ r.issued_on ? t('approved by {0}', r.decided_by) : t('rejected by {0}', r.decided_by) }}<template v-if="r.issued_on"> · {{ date(r.issued_on) }}</template>
          </p>
          <p v-if="r.cancelled_by" class="mt-0.5 text-[12.5px] text-ink-mute">{{ t('cancelled by {0}', r.cancelled_by) }}</p>
          <p v-if="r.note" class="mt-2 whitespace-pre-line break-words text-[12.5px] text-ink-mute"><span class="font-semibold">{{ t('Note') }}:</span> {{ r.note }}</p>
        </div>
        <div class="flex w-full flex-wrap items-center justify-between gap-2 sm:w-auto sm:flex-col sm:items-end">
          <StatusBadge :status="r.state" />
          <PendingTag :show="r.pending" />
          <div v-if="r.can_decide" class="flex gap-2">
            <Btn size="sm" variant="danger" :label="t('Reject')" @click="decide(r, 'reject')" />
            <Btn size="sm" variant="brand" icon="lucide-check" :label="t('Approve')" @click="decide(r, 'approve')" />
          </div>
          <div v-if="r.can_edit" class="flex gap-2">
            <Btn size="sm" variant="ghost" :label="r.mine ? t('Change') : t('Lower the quantity')" @click="change(r)" />
            <Btn v-if="r.mine" size="sm" variant="ghost" :label="t('Withdraw')" @click="withdraw(r)" />
          </div>
          <Btn v-if="r.can_cancel" size="sm" variant="ghost" icon="lucide-undo-2" :label="t('Cancel and return the stock')" @click="cancel(r)" />
        </div>
      </li>
    </ul>
    <Pager v-if="shown.length" v-model:page="paged.page.value" :pages="paged.pages.value" :total="paged.total.value" :size="paged.size" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { dialog, toast } from 'frappe-ui'
import Btn from './Btn.vue'
import EmptyState from './EmptyState.vue'
import Pager from './Pager.vue'
import PendingTag from './PendingTag.vue'
import StatusBadge from './StatusBadge.vue'
import { get, post } from '@/api'
import { date, num } from '@/format'
import { t } from '@/i18n'
import { usePaged } from '@/paging'
import { session } from '@/session'
import { ui, changed } from '@/ui'

const route = useRoute()
const router = useRouter()
const rows = ref(null)
const states = [
  { value: 'all', label: 'All' },
  { value: 'pending', label: 'Waiting for approval' },
  { value: 'approved', label: 'Approved' },
  { value: 'rejected', label: 'Rejected' },
  { value: 'cancelled', label: 'Cancelled' },
]
const status = computed({
  get: () => route.query.status || 'all',
  set: (v) => router.replace({ query: { type: 'out', ...(v === 'all' ? {} : { status: v }) } }),
})
const of = (s) => (rows.value || []).filter((r) => s === 'all' || r.state === s)
const shown = computed(() => of(status.value))
const paged = usePaged(shown, 8)
const line = (r) => r.items.map((i) => `${i.medicine_name} × ${num(i.qty)}`).join(', ')

/** Send a decision or a change. These need a connection, so they are never kept on the device. */
async function send(method, data, message) {
  try {
    await post(method, data)
  } catch (e) {
    changed() // the request may have been handled or changed by someone else: show it as it is now
    throw e
  }
  toast.success(message)
  changed()
}

function decide(r, action) {
  const approve = action === 'approve'
  dialog.prompt({
    title: approve ? t('Approve this stock out?') : t('Reject this request?'),
    message: `${line(r)} · ${t(r.reason || '')}`,
    theme: approve ? 'green' : 'red',
    confirmLabel: approve ? t('Approve') : t('Reject'),
    fields: [{ name: 'note', label: t('Note (optional)'), type: 'textarea' }],
    // `seen` lets the server refuse a request that was changed while this page was open
    onConfirm: ({ values }) =>
      send('decide_issue', { name: r.name, action, note: values.note || '', seen: r.modified }, approve ? t('Approved. The stock has gone down.') : t('Request rejected')),
  })
}

function change(r) {
  const qty = { name: 'qty', label: t('Quantity'), required: true, defaultValue: String(r.qty),
    validate: (v) => (!(Number(v) > 0) ? t('Please enter a quantity above 0.') : !r.mine && Number(v) > r.qty ? t('You can only lower the quantity.') : null) }
  dialog.prompt({
    title: r.mine ? t('Change this request') : t('Lower the quantity'),
    message: line(r),
    confirmLabel: t('Save changes'),
    fields: r.mine
      ? [qty,
          { name: 'reason', label: t('Reason'), type: 'select', defaultValue: r.reason, options: session.options.reasons.map((x) => ({ label: t(x), value: x })) },
          { name: 'recipient', label: t('Note'), defaultValue: r.recipient || '' }]
      : [qty],
    onConfirm: ({ values }) => send('change_issue', { name: r.name, ...values, qty: Number(values.qty) }, t('Request updated')),
  })
}

function withdraw(r) {
  dialog.danger({
    title: t('Withdraw this request?'),
    message: t('{0}. Nothing leaves the stock. The request stays in the list as cancelled.', line(r)),
    confirmLabel: t('Withdraw'),
    onConfirm: () => send('withdraw_issue', { name: r.name }, t('Request withdrawn')),
  })
}

function cancel(r) {
  dialog.prompt({
    title: t('Cancel this stock out?'),
    message: t('{0} goes back into the same batches. The history keeps both movements.', line(r)),
    theme: 'red',
    confirmLabel: t('Return the stock'),
    cancelLabel: t('Keep it'),
    fields: [{ name: 'reason', label: t('Reason'), type: 'textarea', validate: (v) => (v?.trim() ? null : t('Please give the reason for cancelling.')) }],
    onConfirm: ({ values }) => send('cancel_issue', { name: r.name, reason: values.reason }, t('Cancelled. The stock is back.')),
  })
}

async function load() {
  try {
    rows.value = await get('issues')
  } catch (e) {
    toast.error(e.message)
    rows.value = rows.value || []
  }
}
onMounted(load)
watch(() => ui.version, load)
</script>
