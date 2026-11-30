import { useState, useRef } from 'react'
import { Upload, CheckCircle2, XCircle } from 'lucide-react'
import { importsApi, type UploadOut, type PreviewOut } from '@/api/imports'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { SectionTitle, MicroLabel } from '@/components/ui/Typography'
import { cn } from '@/lib/cn'

// ─── Constants ────────────────────────────────────────────────────────────────

type Step = 'upload' | 'map' | 'preview' | 'done'

const SELECT_CLS = 'rounded-xl border border-border bg-surface px-2 py-1.5 text-xs text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20'

// ─── Step 1: Upload ───────────────────────────────────────────────────────────

function UploadStep({ onDone }: { onDone: (result: UploadOut) => void }) {
  const fileRef   = useRef<HTMLInputElement>(null)
  const [drag,    setDrag]    = useState(false)
  const [loading, setLoading] = useState(false)
  const [error,   setError]   = useState<string | null>(null)

  const upload = async (file: File) => {
    setLoading(true)
    setError(null)
    try {
      const result = await importsApi.upload(file)
      onDone(result)
    } catch {
      setError('Upload failed. Check the file and try again.')
    } finally {
      setLoading(false)
    }
  }

  const onFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) upload(file)
  }

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setDrag(false)
    const file = e.dataTransfer.files[0]
    if (file) upload(file)
  }

  return (
    <div className="space-y-4">
      <div>
        <h2 className="font-grotesk text-base font-medium text-ink">Upload your file</h2>
        <p className="mt-0.5 text-sm text-text-secondary">
          Accepts .xlsx, .xls, or .csv files with stock event data.
        </p>
      </div>

      <div
        onDragOver={e => { e.preventDefault(); setDrag(true) }}
        onDragLeave={() => setDrag(false)}
        onDrop={onDrop}
        onClick={() => fileRef.current?.click()}
        className={cn(
          'flex cursor-pointer flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed px-6 py-14 transition-colors',
          drag ? 'border-accent bg-accent/5' : 'border-border hover:border-accent/50 hover:bg-surface/50',
        )}
      >
        <Upload className="h-8 w-8 text-text-muted" strokeWidth={1.5} />
        <div className="text-center">
          <p className="text-sm font-medium text-ink">
            {loading ? 'Uploading…' : 'Drop file here or click to browse'}
          </p>
          <MicroLabel className="mt-1 text-text-muted">.xlsx · .xls · .csv</MicroLabel>
        </div>
        <input
          ref={fileRef}
          type="file"
          accept=".xlsx,.xls,.csv"
          className="hidden"
          onChange={onFileChange}
          disabled={loading}
        />
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl bg-critical/5 px-4 py-3 text-sm text-critical">
          <XCircle className="h-4 w-4 shrink-0" strokeWidth={1.5} />
          {error}
        </div>
      )}
    </div>
  )
}

// ─── Step 2: Column mapping ───────────────────────────────────────────────────

const KNOWN_TARGETS = [
  '',
  'item_name', 'item_id',
  'type', 'quantity',
  'occurred_at', 'batch_number', 'expiry_date',
  'unit_cost', 'department_name', 'waste_reason',
  'note', 'supplier_name',
]

function MappingStep({
  upload, onDone,
}: {
  upload: UploadOut
  onDone: (preview: PreviewOut) => void
}) {
  const [mapping, setMapping] = useState<Record<string, string>>(
    () => ({ ...upload.suggested_mapping }),
  )
  const [loading, setLoading] = useState(false)
  const [error,   setError]   = useState<string | null>(null)

  const targetOptions = Array.from(
    new Set([...KNOWN_TARGETS, ...Object.values(upload.suggested_mapping)]),
  )

  const handlePreview = async () => {
    setLoading(true)
    setError(null)
    try {
      const result = await importsApi.preview(upload.id, {
        column_mapping: { columns: mapping, fixed: {} },
      })
      onDone(result)
    } catch {
      setError('Preview failed. Adjust your mapping and try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h2 className="font-grotesk text-base font-medium text-ink">Map columns</h2>
        <p className="mt-0.5 text-sm text-text-secondary">
          <span className="font-medium">{upload.file_name}</span> — {upload.rows_total} rows detected.
          Map each column to the appropriate field.
        </p>
      </div>

      {/* Sample preview */}
      {upload.sample_rows.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-border">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-border bg-surface/50">
                {upload.columns.map(col => (
                  <th key={col} className="whitespace-nowrap px-3 py-2 text-left font-medium text-text-muted">
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(upload.sample_rows as unknown[][]).slice(0, 3).map((row, i) => (
                <tr key={i} className="border-b border-divider-subtle last:border-0">
                  {row.map((cell, j) => (
                    <td key={j} className="whitespace-nowrap px-3 py-2 text-text-secondary">
                      {String(cell ?? '')}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Mapping table */}
      <div className="overflow-hidden rounded-xl border border-border">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border bg-surface/50">
              <th className="px-4 py-2.5 text-left text-xs font-medium text-text-muted">Source column</th>
              <th className="px-4 py-2.5 text-left text-xs font-medium text-text-muted">Maps to</th>
            </tr>
          </thead>
          <tbody>
            {upload.columns.map(col => (
              <tr key={col} className="border-b border-divider-subtle last:border-0">
                <td className="px-4 py-2.5 text-sm text-ink">{col}</td>
                <td className="px-4 py-2.5">
                  <select
                    value={mapping[col] ?? ''}
                    onChange={e => setMapping(m => ({ ...m, [col]: e.target.value }))}
                    className={cn(SELECT_CLS, 'w-48')}
                  >
                    <option value="">(skip)</option>
                    {targetOptions.filter(Boolean).map(t => (
                      <option key={t} value={t}>{t}</option>
                    ))}
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {error && (
        <p className="text-sm text-critical">{error}</p>
      )}

      <Button variant="primary" size="md" onClick={handlePreview} disabled={loading}>
        {loading ? 'Loading preview…' : 'Preview import →'}
      </Button>
    </div>
  )
}

// ─── Step 3: Preview ──────────────────────────────────────────────────────────

function PreviewStep({
  upload, preview, onDone,
}: {
  upload: UploadOut
  preview: PreviewOut
  onDone: () => void
}) {
  const [loading, setLoading] = useState(false)
  const [error,   setError]   = useState<string | null>(null)

  const totals = preview.totals as Record<string, number>
  const accepted = totals.accepted ?? 0
  const rejected = totals.rejected ?? 0
  const dup      = totals.duplicate ?? 0
  const warned   = totals.warned ?? 0

  const handleCommit = async () => {
    setLoading(true)
    setError(null)
    try {
      await importsApi.commit(upload.id)
      onDone()
    } catch {
      setError('Commit failed. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h2 className="font-grotesk text-base font-medium text-ink">Preview results</h2>
        <p className="mt-0.5 text-sm text-text-secondary">Review before committing to the database.</p>
      </div>

      {/* Totals */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: 'Accepted', value: accepted, cls: 'text-good' },
          { label: 'Rejected', value: rejected, cls: 'text-critical' },
          { label: 'Duplicate', value: dup,     cls: 'text-warning-text' },
          { label: 'Warnings',  value: warned,   cls: 'text-text-secondary' },
        ].map(({ label, value, cls }) => (
          <div key={label} className="rounded-xl border border-border px-4 py-3 text-center">
            <p className={cn('text-xl font-semibold', cls)}>{value}</p>
            <MicroLabel className="text-text-muted">{label}</MicroLabel>
          </div>
        ))}
      </div>

      {/* Row preview */}
      {preview.rows.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-border">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-border bg-surface/50">
                <th className="px-3 py-2 text-left font-medium text-text-muted">Row</th>
                <th className="px-3 py-2 text-left font-medium text-text-muted">Status</th>
                <th className="px-3 py-2 text-left font-medium text-text-muted">Message</th>
              </tr>
            </thead>
            <tbody>
              {preview.rows.slice(0, 50).map(row => (
                <tr key={row.row} className="border-b border-divider-subtle last:border-0">
                  <td className="px-3 py-2 font-mono text-text-muted">{row.row}</td>
                  <td className="px-3 py-2">
                    <span className={cn(
                      'rounded-lg px-2 py-0.5 font-medium',
                      row.status === 'ACCEPTED'  ? 'bg-good/10 text-good' :
                      row.status === 'REJECTED'  ? 'bg-critical/10 text-critical' :
                      row.status === 'DUPLICATE' ? 'bg-warning/10 text-warning-text' :
                      'bg-border text-text-secondary',
                    )}>
                      {row.status}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-text-secondary">{row.message ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {error && <p className="text-sm text-critical">{error}</p>}

      <div className="flex gap-3">
        <Button
          variant="primary" size="md"
          disabled={accepted === 0 || loading}
          onClick={handleCommit}
        >
          {loading ? 'Importing…' : `Import ${accepted} row${accepted !== 1 ? 's' : ''}`}
        </Button>
        {rejected > 0 && (
          <p className="self-center text-xs text-text-muted">
            {rejected} row{rejected !== 1 ? 's' : ''} will be skipped.
          </p>
        )}
      </div>
    </div>
  )
}

// ─── Step 4: Done ─────────────────────────────────────────────────────────────

function DoneStep({ onReset }: { onReset: () => void }) {
  return (
    <div className="flex flex-col items-center gap-4 py-10 text-center">
      <CheckCircle2 className="h-14 w-14 text-good" strokeWidth={1.5} />
      <div>
        <p className="text-base font-medium text-ink">Import complete</p>
        <p className="mt-1 text-sm text-text-muted">
          Your stock data has been imported. It may take a moment to reflect.
        </p>
      </div>
      <Button variant="secondary" size="md" onClick={onReset}>
        Import another file
      </Button>
    </div>
  )
}

// ─── Stepper header ───────────────────────────────────────────────────────────

const STEP_LABELS: Record<Step, string> = {
  upload:  '1. Upload',
  map:     '2. Map columns',
  preview: '3. Preview',
  done:    '4. Done',
}

function StepHeader({ current }: { current: Step }) {
  const steps: Step[] = ['upload', 'map', 'preview', 'done']
  const idx = steps.indexOf(current)
  return (
    <div className="mb-6 flex gap-3">
      {steps.map((s, i) => (
        <div key={s} className="flex flex-1 flex-col items-center gap-1.5">
          <div className={cn('h-1 w-full rounded-full transition-colors', i <= idx ? 'bg-accent' : 'bg-divider-subtle')} />
          <MicroLabel className={cn(i === idx ? 'text-accent' : 'text-text-muted')}>
            {STEP_LABELS[s]}
          </MicroLabel>
        </div>
      ))}
    </div>
  )
}

// ─── Page ─────────────────────────────────────────────────────────────────────

export default function ImportPage() {
  const [step,    setStep]    = useState<Step>('upload')
  const [upload,  setUpload]  = useState<UploadOut | null>(null)
  const [preview, setPreview] = useState<PreviewOut | null>(null)

  const reset = () => {
    setStep('upload')
    setUpload(null)
    setPreview(null)
  }

  return (
    <div className="mx-auto max-w-content space-y-6 px-6 py-6 md:px-8 md:py-8">
      <div className="flex items-center gap-3">
        <SectionTitle>Import</SectionTitle>
        {step !== 'upload' && step !== 'done' && (
          <button onClick={reset} className="ml-auto text-xs text-text-muted underline-offset-2 hover:underline">
            Start over
          </button>
        )}
      </div>

      <Card>
        <StepHeader current={step} />

        {step === 'upload' && (
          <UploadStep onDone={result => { setUpload(result); setStep('map') }} />
        )}
        {step === 'map' && upload && (
          <MappingStep upload={upload} onDone={p => { setPreview(p); setStep('preview') }} />
        )}
        {step === 'preview' && upload && preview && (
          <PreviewStep upload={upload} preview={preview} onDone={() => setStep('done')} />
        )}
        {step === 'done' && (
          <DoneStep onReset={reset} />
        )}
      </Card>
    </div>
  )
}
