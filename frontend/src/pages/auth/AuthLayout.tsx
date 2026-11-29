import { type ReactNode } from 'react'

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-dvh bg-bg font-jakarta flex items-center justify-center px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-8 flex justify-center">
          <div className="flex items-center gap-3">
            <img src="/favicon.svg" alt="Vastum" className="h-10 w-10" />
            <span className="font-grotesk text-2xl font-medium text-ink">Vastum</span>
          </div>
        </div>
        {children}
      </div>
    </div>
  )
}
