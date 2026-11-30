import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, ToggleLeft, ToggleRight } from 'lucide-react'
import { itemsApi, ITEM_CATEGORIES, type ItemOut, type ItemCategory } from '@/api/items'
import { departmentsApi, type DepartmentOut } from '@/api/departments'
import { suppliersApi, type SupplierOut } from '@/api/suppliers'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input, Label } from '@/components/ui/Input'
import { SectionTitle, MicroLabel } from '@/components/ui/Typography'
import { LoadingSkeleton, ErrorState, EmptyState } from '@/components/ui/ScreenStates'
import { cn } from '@/lib/cn'

const SELECT_CLS = 'rounded-xl border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20'

type Tab = 'items' | 'departments' | 'suppliers'

// ─── Departments tab ──────────────────────────────────────────────────────────

function DepartmentsTab() {
  const qc = useQueryClient()
  const [adding, setAdding] = useState(false)
  const [name,   setName]   = useState('')

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['departments'],
    queryFn:  () => departmentsApi.list({ limit: 200 }),
    staleTime: 1000 * 60 * 5,
  })

  const add = useMutation({
    mutationFn: (n: string) => departmentsApi.create({ name: n }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['departments'] }); setAdding(false); setName('') },
  })

  const toggle = useMutation({
    mutationFn: (d: DepartmentOut) =>
      departmentsApi.patch(d.id, { is_active: !d.is_active, version: d.version }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['departments'] }),
  })

  if (isLoading) return <LoadingSkeleton />
  if (isError)   return <ErrorState message="Failed to load departments." onRetry={refetch} />

  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <Button variant="secondary" size="sm" onClick={() => setAdding(a => !a)}>
          <Plus className="mr-1 h-4 w-4" strokeWidth={1.5} />
          Add department
        </Button>
      </div>

      {adding && (
        <div className="flex gap-3 rounded-xl border border-border bg-surface/50 p-4">
          <Input
            value={name}
            onChange={e => setName(e.target.value)}
            placeholder="Department name"
            className="flex-1"
            onKeyDown={e => e.key === 'Enter' && name.trim() && add.mutate(name.trim())}
          />
          <Button
            variant="primary" size="md"
            disabled={!name.trim() || add.isPending}
            onClick={() => add.mutate(name.trim())}
          >
            {add.isPending ? 'Saving…' : 'Save'}
          </Button>
          <Button variant="ghost" size="md" onClick={() => { setAdding(false); setName('') }}>
            Cancel
          </Button>
        </div>
      )}

      {!(data?.items?.length) ? (
        <EmptyState heading="No departments" description="Add your first department to get started." />
      ) : (
        <ul className="space-y-2">
          {(data?.items ?? []).map(d => (
            <li key={d.id} className="flex items-center justify-between gap-4 rounded-xl border border-border px-4 py-3">
              <div>
                <p className={cn('text-sm font-medium', d.is_active ? 'text-ink' : 'text-text-muted line-through')}>
                  {d.name}
                </p>
                <MicroLabel className="text-text-muted">{d.is_active ? 'Active' : 'Inactive'}</MicroLabel>
              </div>
              <button
                onClick={() => toggle.mutate(d)}
                disabled={toggle.isPending}
                className="text-text-muted transition-colors hover:text-accent"
                aria-label={d.is_active ? 'Deactivate' : 'Activate'}
              >
                {d.is_active
                  ? <ToggleRight className="h-6 w-6 text-accent" strokeWidth={1.5} />
                  : <ToggleLeft  className="h-6 w-6" strokeWidth={1.5} />}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

// ─── Suppliers tab ────────────────────────────────────────────────────────────

function SuppliersTab() {
  const qc = useQueryClient()
  const [adding,  setAdding]  = useState(false)
  const [sName,   setSName]   = useState('')
  const [sPhone,  setSPhone]  = useState('')

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['suppliers'],
    queryFn:  () => suppliersApi.list({ limit: 200 }),
    staleTime: 1000 * 60 * 5,
  })

  const add = useMutation({
    mutationFn: () => suppliersApi.create({ name: sName.trim(), phone: sPhone.trim() || undefined }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['suppliers'] })
      setAdding(false); setSName(''); setSPhone('')
    },
  })

  const toggle = useMutation({
    mutationFn: (s: SupplierOut) =>
      suppliersApi.patch(s.id, { is_active: !s.is_active, version: s.version }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['suppliers'] }),
  })

  if (isLoading) return <LoadingSkeleton />
  if (isError)   return <ErrorState message="Failed to load suppliers." onRetry={refetch} />

  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <Button variant="secondary" size="sm" onClick={() => setAdding(a => !a)}>
          <Plus className="mr-1 h-4 w-4" strokeWidth={1.5} />
          Add supplier
        </Button>
      </div>

      {adding && (
        <div className="space-y-3 rounded-xl border border-border bg-surface/50 p-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>Name *</Label>
              <Input value={sName} onChange={e => setSName(e.target.value)} placeholder="Supplier name" className="mt-1" />
            </div>
            <div>
              <Label>Phone</Label>
              <Input value={sPhone} onChange={e => setSPhone(e.target.value)} placeholder="+234…" className="mt-1" />
            </div>
          </div>
          <div className="flex gap-3">
            <Button variant="primary" size="sm" disabled={!sName.trim() || add.isPending} onClick={() => add.mutate()}>
              {add.isPending ? 'Saving…' : 'Save'}
            </Button>
            <Button variant="ghost" size="sm" onClick={() => { setAdding(false); setSName(''); setSPhone('') }}>Cancel</Button>
          </div>
        </div>
      )}

      {!(data?.items?.length) ? (
        <EmptyState heading="No suppliers" description="Add your first supplier." />
      ) : (
        <ul className="space-y-2">
          {(data?.items ?? []).map(s => (
            <li key={s.id} className="flex items-center justify-between gap-4 rounded-xl border border-border px-4 py-3">
              <div>
                <p className={cn('text-sm font-medium', s.is_active ? 'text-ink' : 'text-text-muted line-through')}>
                  {s.name}
                </p>
                {s.phone && <MicroLabel className="text-text-muted">{s.phone}</MicroLabel>}
              </div>
              <button
                onClick={() => toggle.mutate(s)}
                disabled={toggle.isPending}
                className="text-text-muted transition-colors hover:text-accent"
              >
                {s.is_active
                  ? <ToggleRight className="h-6 w-6 text-accent" strokeWidth={1.5} />
                  : <ToggleLeft  className="h-6 w-6" strokeWidth={1.5} />}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

// ─── Items tab ────────────────────────────────────────────────────────────────

function ItemsTab() {
  const qc = useQueryClient()
  const [adding,   setAdding]   = useState(false)
  const [iName,    setIName]    = useState('')
  const [iCat,     setICat]     = useState<ItemCategory>('drug')
  const [iUnit,    setIUnit]    = useState('')
  const [iReorder, setIReorder] = useState('')

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['items', { limit: 200 }],
    queryFn:  () => itemsApi.list({ limit: 200 }),
    staleTime: 1000 * 60 * 5,
  })

  const add = useMutation({
    mutationFn: () => itemsApi.create({
      name:          iName.trim(),
      category:      iCat,
      base_unit:     iUnit.trim() || 'unit',
      reorder_level: iReorder ? Number(iReorder) : undefined,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['items'] })
      setAdding(false); setIName(''); setIUnit(''); setIReorder('')
    },
  })

  const toggle = useMutation({
    mutationFn: (it: ItemOut) =>
      itemsApi.patch(it.id, { is_active: !it.is_active, version: it.version }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['items'] }),
  })

  if (isLoading) return <LoadingSkeleton />
  if (isError)   return <ErrorState message="Failed to load items." onRetry={refetch} />

  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <Button variant="secondary" size="sm" onClick={() => setAdding(a => !a)}>
          <Plus className="mr-1 h-4 w-4" strokeWidth={1.5} />
          Add item
        </Button>
      </div>

      {adding && (
        <div className="space-y-3 rounded-xl border border-border bg-surface/50 p-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="sm:col-span-2">
              <Label>Name *</Label>
              <Input value={iName} onChange={e => setIName(e.target.value)} placeholder="e.g. Paracetamol 500mg" className="mt-1" />
            </div>
            <div>
              <Label>Category *</Label>
              <select
                value={iCat}
                onChange={e => setICat(e.target.value as ItemCategory)}
                className={cn(SELECT_CLS, 'mt-1 w-full')}
              >
                {ITEM_CATEGORIES.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
              </select>
            </div>
            <div>
              <Label>Unit *</Label>
              <Input value={iUnit} onChange={e => setIUnit(e.target.value)} placeholder="tabs" className="mt-1" />
            </div>
          </div>
          <div className="max-w-[12rem]">
            <Label>Reorder level</Label>
            <Input
              type="number"
              value={iReorder}
              onChange={e => setIReorder(e.target.value)}
              placeholder="e.g. 100"
              className="mt-1"
            />
          </div>
          <div className="flex gap-3">
            <Button variant="primary" size="sm" disabled={!iName.trim() || !iUnit.trim() || add.isPending} onClick={() => add.mutate()}>
              {add.isPending ? 'Saving…' : 'Save'}
            </Button>
            <Button variant="ghost" size="sm" onClick={() => { setAdding(false); setIName(''); setIUnit(''); setIReorder('') }}>Cancel</Button>
          </div>
        </div>
      )}

      {!(data?.items?.length) ? (
        <EmptyState heading="No items" description='Add items here or use "Import" to upload in bulk.' />
      ) : (
        <div className="overflow-hidden rounded-xl border border-border">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-surface/50">
                <th className="px-4 py-3 text-left text-xs font-medium text-text-muted">Name</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-text-muted">Category</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-text-muted">Unit</th>
                <th className="hidden px-4 py-3 text-right text-xs font-medium text-text-muted sm:table-cell">Reorder level</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody>
              {(data?.items ?? []).map(it => (
                <tr key={it.id} className="border-b border-divider-subtle last:border-0 hover:bg-surface/50 transition-colors">
                  <td className={cn('px-4 py-3 font-medium', it.is_active ? 'text-ink' : 'text-text-muted line-through')}>
                    {it.name}
                  </td>
                  <td className="px-4 py-3 capitalize text-text-secondary">{it.category}</td>
                  <td className="px-4 py-3 text-text-secondary">{it.base_unit}</td>
                  <td className="hidden px-4 py-3 text-right text-text-secondary sm:table-cell">
                    {it.reorder_level ?? '—'}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      onClick={() => toggle.mutate(it)}
                      disabled={toggle.isPending}
                      className="text-text-muted transition-colors hover:text-accent"
                    >
                      {it.is_active
                        ? <ToggleRight className="h-6 w-6 text-accent" strokeWidth={1.5} />
                        : <ToggleLeft  className="h-6 w-6" strokeWidth={1.5} />}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

// ─── Page ─────────────────────────────────────────────────────────────────────

const TABS: { id: Tab; label: string }[] = [
  { id: 'items',       label: 'Items' },
  { id: 'departments', label: 'Departments' },
  { id: 'suppliers',   label: 'Suppliers' },
]

export default function SettingsPage() {
  const [tab, setTab] = useState<Tab>('items')

  return (
    <div className="mx-auto max-w-content space-y-6 px-6 py-6 md:px-8 md:py-8">
      <SectionTitle>Settings</SectionTitle>

      {/* Tab switcher */}
      <div className="flex gap-1 rounded-xl border border-border bg-bg p-0.5">
        {TABS.map(t => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={cn(
              'flex-1 rounded-[10px] px-3 py-1.5 text-xs font-medium transition-colors',
              tab === t.id ? 'bg-surface text-ink shadow-sm' : 'text-text-muted hover:text-ink',
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      <Card>
        {tab === 'items'       && <ItemsTab />}
        {tab === 'departments' && <DepartmentsTab />}
        {tab === 'suppliers'   && <SuppliersTab />}
      </Card>
    </div>
  )
}
