import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useQueryClient, useMutation } from '@tanstack/react-query'
import { CheckCircle2 } from 'lucide-react'
import { eventsApi, type EventIn, type WasteReason } from '@/api/events'
import { ApiError } from '@/api/client'
import { useItems } from '@/hooks/useItems'
import { useDepartments } from '@/hooks/useDepartments'
import { useSuppliers } from '@/hooks/useSuppliers'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input, Label } from '@/components/ui/Input'
import { SectionTitle } from '@/components/ui/Typography'
import { cn } from '@/lib/cn'

// ─── Constants ────────────────────────────────────────────────────────────────

const EVENT_TABS = [
  { id: 'STOCK_IN',     label: 'Stock in',  cls: 'text-good' },
  { id: 'USAGE',        label: 'Usage',     cls: 'text-accent' },
  { id: 'WASTE',        label: 'Waste',     cls: 'text-critical' },
  { id: 'COUNT_ADJUST', label: 'Count adj', cls: 'text-warning-text' },
  { id: 'TRANSFER',     label: 'Transfer',  cls: 'text-text-secondary' },
] as const

type EventTabId = (typeof EVENT_TABS)[number]['id']

const WASTE_REASONS = [
  { value: 'EXPIRED',          label: 'Expired' },
  { value: 'DAMAGED',          label: 'Damaged' },
  { value: 'SPOILED',          label: 'Spoiled' },
  { value: 'LOST',             label: 'Lost' },
  { value: 'OVERSTOCK_DISPOSAL', label: 'Overstock disposal' },
]

const SELECT_CLS = 'w-full rounded-xl border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20 disabled:opacity-50'

// ─── Date helper ─────────────────────────────────────────────────────────────

function nowLocal(): string {
  const d   = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

// ─── Schema ───────────────────────────────────────────────────────────────────

const schema = z.object({
  item_id:       z.string().min(1, 'Select an item'),
  quantity:      z.coerce.number().int('Must be a whole number'),
  occurred_at:   z.string().min(1, 'Required'),
  department_id: z.string().optional(),
  to_dept_id:    z.string().optional(),
  waste_reason:  z.string().optional(),
  batch_number:  z.string().optional(),
  expiry_date:   z.string().optional(),
  unit_cost:     z.coerce.number().min(0).optional(),
  supplier_id:   z.string().optional(),
  note:          z.string().optional(),
})

type FormValues = z.infer<typeof schema>

// ─── Log form ─────────────────────────────────────────────────────────────────

function LogForm({ type }: { type: EventTabId }) {
  const queryClient = useQueryClient()
  const [success, setSuccess] = useState(false)

  const { data: itemsData } = useItems()
  const { data: deptsData  } = useDepartments()
  const { data: suppData   } = useSuppliers()

  const { register, handleSubmit, reset, formState: { errors } } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { occurred_at: nowLocal() },
  })

  const { mutate, isPending, isError, error } = useMutation({
    mutationFn: (body: FormValues) => {
      const eventIn: EventIn = {
        id:             crypto.randomUUID(),
        type,
        item_id:        body.item_id,
        quantity:       body.quantity,
        occurred_at:    new Date(body.occurred_at).toISOString(),
        department_id:    body.department_id  || undefined,
        to_department_id: body.to_dept_id     || undefined,
        waste_reason:   (body.waste_reason as WasteReason) || undefined,
        batch_number:   body.batch_number     || undefined,
        expiry_date:    body.expiry_date       || undefined,
        unit_cost_kobo: body.unit_cost         ? Math.round(body.unit_cost * 100) : undefined,
        supplier_id:    body.supplier_id       || undefined,
        note:           body.note              || undefined,
      }
      return eventsApi.create(eventIn)
    },
    onSuccess: (ev) => {
      if (ev.status === 'REJECTED') return
      queryClient.invalidateQueries({ queryKey: ['stock'] })
      queryClient.invalidateQueries({ queryKey: ['events'] })
      reset({ occurred_at: nowLocal() })
      setSuccess(true)
      setTimeout(() => setSuccess(false), 3000)
    },
  })

  const apiErr = isError && error instanceof ApiError
    ? `Error ${error.status}`
    : isError ? 'Failed to log event'
    : null

  return (
    <form onSubmit={handleSubmit(d => mutate(d))} noValidate className="space-y-5">
      {/* Item */}
      <div>
        <Label>Item *</Label>
        <select {...register('item_id')} className={cn(SELECT_CLS, 'mt-1', errors.item_id && 'border-critical')}>
          <option value="">— Select item —</option>
          {(itemsData?.items ?? []).filter(it => it.is_active).map(it => (
            <option key={it.id} value={it.id}>{it.name} ({it.base_unit})</option>
          ))}
        </select>
        {errors.item_id && <p className="mt-1 text-xs text-critical">{errors.item_id.message}</p>}
      </div>

      {/* Quantity */}
      <div>
        <Label>
          Quantity *{type === 'COUNT_ADJUST' ? ' (use negative to reduce)' : ''}
        </Label>
        <Input
          type="number"
          {...register('quantity')}
          className="mt-1"
          error={!!errors.quantity}
          placeholder={type === 'COUNT_ADJUST' ? 'e.g. -5 or +20' : 'e.g. 100'}
        />
        {errors.quantity && <p className="mt-1 text-xs text-critical">{errors.quantity.message}</p>}
      </div>

      {/* Date / time */}
      <div>
        <Label>Date &amp; time *</Label>
        <input
          type="datetime-local"
          {...register('occurred_at')}
          className={cn(SELECT_CLS, 'mt-1', errors.occurred_at && 'border-critical')}
        />
      </div>

      {/* Department (from) */}
      <div>
        <Label>{type === 'TRANSFER' ? 'From department' : 'Department'}</Label>
        <select {...register('department_id')} className={cn(SELECT_CLS, 'mt-1')}>
          <option value="">— None —</option>
          {(deptsData?.items ?? []).filter(d => d.is_active).map(d => (
            <option key={d.id} value={d.id}>{d.name}</option>
          ))}
        </select>
      </div>

      {/* Transfer: to department */}
      {type === 'TRANSFER' && (
        <div>
          <Label>To department *</Label>
          <select {...register('to_dept_id')} className={cn(SELECT_CLS, 'mt-1', errors.to_dept_id && 'border-critical')}>
            <option value="">— Select —</option>
            {(deptsData?.items ?? []).filter(d => d.is_active).map(d => (
              <option key={d.id} value={d.id}>{d.name}</option>
            ))}
          </select>
          {errors.to_dept_id && <p className="mt-1 text-xs text-critical">{errors.to_dept_id.message}</p>}
        </div>
      )}

      {/* Waste reason */}
      {type === 'WASTE' && (
        <div>
          <Label>Waste reason *</Label>
          <select {...register('waste_reason')} className={cn(SELECT_CLS, 'mt-1', errors.waste_reason && 'border-critical')}>
            <option value="">— Select reason —</option>
            {WASTE_REASONS.map(r => (
              <option key={r.value} value={r.value}>{r.label}</option>
            ))}
          </select>
          {errors.waste_reason && <p className="mt-1 text-xs text-critical">{errors.waste_reason.message}</p>}
        </div>
      )}

      {/* Stock-in extras */}
      {type === 'STOCK_IN' && (
        <>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <Label>Batch number</Label>
              <Input {...register('batch_number')} className="mt-1" placeholder="e.g. BN-2024-001" />
            </div>
            <div>
              <Label>Expiry date</Label>
              <input type="date" {...register('expiry_date')} className={cn(SELECT_CLS, 'mt-1')} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <Label>Unit cost (₦)</Label>
              <Input type="number" {...register('unit_cost')} className="mt-1" placeholder="e.g. 250" />
            </div>
            <div>
              <Label>Supplier</Label>
              <select {...register('supplier_id')} className={cn(SELECT_CLS, 'mt-1')}>
                <option value="">— None —</option>
                {(suppData?.items ?? []).filter(s => s.is_active).map(s => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </select>
            </div>
          </div>
        </>
      )}

      {/* Note */}
      <div>
        <Label>Note</Label>
        <textarea
          {...register('note')}
          rows={2}
          placeholder="Optional note…"
          className="mt-1 w-full rounded-xl border border-border bg-surface px-3 py-2 text-sm text-ink transition-colors focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
        />
      </div>

      {/* Feedback */}
      {apiErr && <p className="text-sm text-critical">{apiErr}</p>}

      {success && (
        <div className="flex items-center gap-2 rounded-xl bg-good/5 px-4 py-2">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-good" strokeWidth={1.5} />
          <p className="text-sm text-good">Event logged successfully.</p>
        </div>
      )}

      <Button type="submit" variant="primary" size="md" disabled={isPending} className="w-full">
        {isPending ? 'Logging…' : `Log ${EVENT_TABS.find(t => t.id === type)?.label}`}
      </Button>
    </form>
  )
}

// ─── Page ─────────────────────────────────────────────────────────────────────

export default function LogPage() {
  const [activeType, setActiveType] = useState<EventTabId>('STOCK_IN')

  return (
    <div className="mx-auto max-w-content space-y-6 px-6 py-6 md:px-8 md:py-8">
      <SectionTitle>Log event</SectionTitle>

      {/* Event type tabs */}
      <div className="flex gap-1 overflow-x-auto rounded-xl border border-border bg-bg p-0.5">
        {EVENT_TABS.map(tab => (
          <button
            key={tab.id}
            onClick={() => setActiveType(tab.id)}
            className={cn(
              'whitespace-nowrap rounded-[10px] px-3 py-1.5 text-xs font-medium transition-colors',
              activeType === tab.id
                ? `bg-surface shadow-sm ${tab.cls}`
                : 'text-text-muted hover:text-ink',
            )}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <Card>
        <LogForm key={activeType} type={activeType} />
      </Card>
    </div>
  )
}
