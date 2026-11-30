import { api } from './client'
import { DEMO } from '@/lib/demo'
import { DEMO_UPLOAD, DEMO_PREVIEW, DEMO_IMPORT_DONE } from '@/lib/demoData'

export interface ImportJobOut {
  id: string
  file_name: string
  file_type: string
  sheet_name: string | null
  status: string
  columns: string[]
  column_mapping: Record<string, string>
  rows_total: number
  rows_imported: number
  rows_rejected: number
  rows_duplicate: number
  rows_warned: number
  errors: unknown[]
  warnings: unknown[]
  created_at: string
  completed_at: string | null
}

export interface UploadOut extends ImportJobOut {
  sample_rows: unknown[][]
  suggested_mapping: Record<string, string>
}

export interface ColumnMapping {
  columns: Record<string, string>
  fixed: Record<string, string>
}

export interface PreviewIn {
  column_mapping: ColumnMapping
}

export interface RowResult {
  row: number
  status: string
  code: string | null
  message: string | null
  warnings: unknown[]
  values: Record<string, unknown>
}

export interface PreviewOut {
  id: string
  status: string
  totals: Record<string, number>
  rows: RowResult[]
  will_create: Record<string, unknown[]>
}

export const importsApi = {
  upload: (_file: File): Promise<UploadOut> => {
    if (DEMO) return new Promise(res => setTimeout(() => res(DEMO_UPLOAD as UploadOut), 800))
    const form = new FormData()
    form.append('file', _file)
    return api.upload<UploadOut>('/imports', form)
  },
  get: (jobId: string): Promise<ImportJobOut> => {
    if (DEMO) return Promise.resolve(DEMO_IMPORT_DONE as ImportJobOut)
    return api.get<ImportJobOut>(`/imports/${jobId}`)
  },
  preview: (_jobId: string, _body: PreviewIn): Promise<PreviewOut> => {
    if (DEMO) return new Promise(res => setTimeout(() => res(DEMO_PREVIEW as PreviewOut), 600))
    return api.post<PreviewOut>(`/imports/${_jobId}/preview`, _body)
  },
  commit: (_jobId: string): Promise<ImportJobOut> => {
    if (DEMO) return new Promise(res => setTimeout(() => res(DEMO_IMPORT_DONE as ImportJobOut), 500))
    return api.post<ImportJobOut>(`/imports/${_jobId}/commit`)
  },
}
