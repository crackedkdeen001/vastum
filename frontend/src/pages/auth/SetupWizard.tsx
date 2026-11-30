import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useForm, useFieldArray } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Plus, Trash2 } from 'lucide-react'
import { AuthLayout } from './AuthLayout'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input, Label } from '@/components/ui/Input'
import { MicroLabel } from '@/components/ui/Typography'
import { api } from '@/api/client'
import { departmentsApi } from '@/api/departments'
import { itemsApi, ITEM_CATEGORIES, type ItemCategory } from '@/api/items'

// ─── Step progress bar ────────────────────────────────────────────────────────

const STEP_LABELS = ['Departments', 'Inventory', 'Invite users']

function StepBar({ step }: { step: number }) {
  return (
    <div className="mb-7 flex gap-3">
      {STEP_LABELS.map((label, i) => (
        <div key={label} className="flex flex-1 flex-col items-center gap-1.5">
          <div
            className={`h-1 w-full rounded-full transition-colors duration-300 ${
              i <= step ? 'bg-accent' : 'bg-divider-subtle'
            }`}
          />
          <MicroLabel className={i === step ? 'text-accent' : 'text-text-muted'}>
            {label}
          </MicroLabel>
        </div>
      ))}
    </div>
  )
}

// ─── Step 1: Departments ──────────────────────────────────────────────────────

const deptSchema = z.object({
  departments: z.array(z.object({ name: z.string() })),
})

type DeptValues = z.infer<typeof deptSchema>

function DepartmentsStep({ onNext }: { onNext: () => void }) {
  const { control, register, handleSubmit } = useForm<DeptValues>({
    resolver: zodResolver(deptSchema),
    defaultValues: { departments: [{ name: '' }] },
  })
  const { fields, append, remove } = useFieldArray({ control, name: 'departments' })

  const onSubmit = async (values: DeptValues) => {
    const filled = values.departments.map(d => d.name.trim()).filter(Boolean)
    if (filled.length > 0) {
      await Promise.allSettled(filled.map(name => departmentsApi.create({ name })))
    }
    onNext()
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-5">
      <div>
        <h2 className="font-grotesk text-lg font-medium text-ink">Add departments</h2>
        <p className="mt-0.5 text-sm text-text-secondary">Which departments use this system?</p>
      </div>

      <div className="space-y-2">
        {fields.map((field, i) => (
          <div key={field.id} className="flex gap-2">
            <Input placeholder="e.g. Pharmacy" {...register(`departments.${i}.name`)} />
            {fields.length > 1 && (
              <button
                type="button"
                onClick={() => remove(i)}
                className="rounded-xl px-3 text-text-muted transition-colors hover:text-critical"
                aria-label="Remove department"
              >
                <Trash2 className="h-4 w-4" strokeWidth={1.5} />
              </button>
            )}
          </div>
        ))}
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => append({ name: '' })}
          className="mt-1"
        >
          <Plus className="mr-1 h-4 w-4" strokeWidth={1.5} />
          Add department
        </Button>
      </div>

      <div className="flex gap-3 pt-1">
        <Button type="button" variant="secondary" size="md" className="flex-1" onClick={onNext}>
          Skip
        </Button>
        <Button type="submit" variant="primary" size="md" className="flex-1">
          Next
        </Button>
      </div>
    </form>
  )
}

// ─── Step 2: Inventory items ──────────────────────────────────────────────────

const CATEGORY_OPTIONS = ITEM_CATEGORIES

const itemSchema = z.object({
  items: z.array(z.object({
    name:     z.string(),
    category: z.enum(['drug', 'consumable', 'reagent', 'equipment', 'other'] as const),
    unit:     z.string(),
  })),
})

type ItemValues = z.infer<typeof itemSchema>

function ItemsStep({ onNext }: { onNext: () => void }) {
  const { control, register, handleSubmit } = useForm<ItemValues>({
    resolver: zodResolver(itemSchema),
    defaultValues: { items: [{ name: '', category: 'drug', unit: '' }] },
  })
  const { fields, append, remove } = useFieldArray({ control, name: 'items' })

  const onSubmit = async (values: ItemValues) => {
    const filled = values.items.filter(it => it.name.trim())
    if (filled.length > 0) {
      await Promise.allSettled(
        filled.map(it => itemsApi.create({
          name:      it.name.trim(),
          category:  it.category as ItemCategory,
          base_unit: it.unit.trim() || 'unit',
        }))
      )
    }
    onNext()
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-5">
      <div>
        <h2 className="font-grotesk text-lg font-medium text-ink">Add inventory items</h2>
        <p className="mt-0.5 text-sm text-text-secondary">What do you want to track?</p>
      </div>

      <div className="space-y-2">
        <div className="grid grid-cols-[1fr_auto_5rem] gap-2 px-0.5">
          <Label>Item name</Label>
          <Label>Category</Label>
          <Label>Unit</Label>
        </div>
        {fields.map((field, i) => (
          <div key={field.id} className="flex gap-2">
            <Input
              placeholder="e.g. Paracetamol 500mg"
              {...register(`items.${i}.name`)}
              className="flex-1"
            />
            <select
              {...register(`items.${i}.category`)}
              className="rounded-xl border border-border bg-surface px-3 py-2 text-sm text-ink transition-colors focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
            >
              {CATEGORY_OPTIONS.map(c => (
                <option key={c.value} value={c.value}>{c.label}</option>
              ))}
            </select>
            <Input
              placeholder="tabs"
              {...register(`items.${i}.unit`)}
              className="w-20"
            />
            {fields.length > 1 && (
              <button
                type="button"
                onClick={() => remove(i)}
                className="rounded-xl px-3 text-text-muted transition-colors hover:text-critical"
                aria-label="Remove item"
              >
                <Trash2 className="h-4 w-4" strokeWidth={1.5} />
              </button>
            )}
          </div>
        ))}
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => append({ name: '', category: 'drug', unit: '' })}
          className="mt-1"
        >
          <Plus className="mr-1 h-4 w-4" strokeWidth={1.5} />
          Add item
        </Button>
      </div>

      <div className="flex gap-3 pt-1">
        <Button type="button" variant="secondary" size="md" className="flex-1" onClick={onNext}>
          Skip
        </Button>
        <Button type="submit" variant="primary" size="md" className="flex-1">
          Next
        </Button>
      </div>
    </form>
  )
}

// ─── Step 3: Invite users ─────────────────────────────────────────────────────

const inviteSchema = z.object({
  invites: z.array(z.object({
    email: z.string().email('Enter a valid email').or(z.literal('')),
    role:  z.enum(['logger', 'viewer'] as const),
  })),
})

type InviteValues = z.infer<typeof inviteSchema>

function InviteStep({ onFinish }: { onFinish: () => void }) {
  const { control, register, handleSubmit, formState: { errors } } = useForm<InviteValues>({
    resolver: zodResolver(inviteSchema),
    defaultValues: { invites: [{ email: '', role: 'logger' }] },
  })
  const { fields, append, remove } = useFieldArray({ control, name: 'invites' })

  const onSubmit = async (values: InviteValues) => {
    const filled = values.invites.filter(inv => inv.email.trim())
    if (filled.length > 0) {
      // POST /users/invite once per person — backend takes single invites
      await Promise.allSettled(
        filled.map(inv => api.post('/users/invite', { email: inv.email, role: inv.role }))
      )
    }
    onFinish()
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-5">
      <div>
        <h2 className="font-grotesk text-lg font-medium text-ink">Invite your team</h2>
        <p className="mt-0.5 text-sm text-text-secondary">
          They'll receive an email link to join.
        </p>
      </div>

      <div className="space-y-2">
        {fields.map((field, i) => (
          <div key={field.id} className="flex gap-2">
            <Input
              type="email"
              placeholder="colleague@hospital.ng"
              error={!!errors.invites?.[i]?.email}
              {...register(`invites.${i}.email`)}
              className="flex-1"
            />
            <select
              {...register(`invites.${i}.role`)}
              className="rounded-xl border border-border bg-surface px-3 py-2 text-sm text-ink transition-colors focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
            >
              <option value="logger">Logger</option>
              <option value="viewer">Viewer</option>
            </select>
            {fields.length > 1 && (
              <button
                type="button"
                onClick={() => remove(i)}
                className="rounded-xl px-3 text-text-muted transition-colors hover:text-critical"
                aria-label="Remove invite"
              >
                <Trash2 className="h-4 w-4" strokeWidth={1.5} />
              </button>
            )}
          </div>
        ))}
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => append({ email: '', role: 'logger' })}
          className="mt-1"
        >
          <Plus className="mr-1 h-4 w-4" strokeWidth={1.5} />
          Add person
        </Button>
      </div>

      <div className="flex gap-3 pt-1">
        <Button type="button" variant="secondary" size="md" className="flex-1" onClick={onFinish}>
          Skip
        </Button>
        <Button type="submit" variant="primary" size="md" className="flex-1">
          Finish setup
        </Button>
      </div>
    </form>
  )
}

// ─── Wizard shell ─────────────────────────────────────────────────────────────

export default function SetupWizard() {
  const navigate = useNavigate()
  const [step, setStep] = useState(0)

  const next = () => setStep(s => s + 1)
  const finish = () => navigate('/dashboard', { replace: true })

  return (
    <AuthLayout>
      <Card>
        <StepBar step={step} />
        {step === 0 && <DepartmentsStep onNext={next} />}
        {step === 1 && <ItemsStep onNext={next} />}
        {step === 2 && <InviteStep onFinish={finish} />}
      </Card>
    </AuthLayout>
  )
}
