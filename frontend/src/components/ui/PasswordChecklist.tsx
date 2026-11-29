import { Check, X } from 'lucide-react'
import { cn } from '@/lib/cn'

export interface PasswordRules {
  minLength: boolean
  hasUppercase: boolean
  hasLowercase: boolean
  hasNumber: boolean
  hasSpecial: boolean
}

export function checkPassword(password: string): PasswordRules {
  return {
    minLength:    password.length >= 8,
    hasUppercase: /[A-Z]/.test(password),
    hasLowercase: /[a-z]/.test(password),
    hasNumber:    /[0-9]/.test(password),
    hasSpecial:   /[^A-Za-z0-9]/.test(password),
  }
}

export function isPasswordValid(rules: PasswordRules): boolean {
  return Object.values(rules).every(Boolean)
}

const RULES: Array<{ key: keyof PasswordRules; label: string }> = [
  { key: 'minLength',    label: 'At least 8 characters' },
  { key: 'hasUppercase', label: 'One uppercase letter' },
  { key: 'hasLowercase', label: 'One lowercase letter' },
  { key: 'hasNumber',    label: 'One number' },
  { key: 'hasSpecial',   label: 'One special character' },
]

export function PasswordChecklist({ password }: { password: string }) {
  const rules = checkPassword(password)
  const hasStarted = password.length > 0

  return (
    <ul className="mt-2 space-y-1">
      {RULES.map(({ key, label }) => {
        const met = rules[key]
        return (
          <li
            key={key}
            className={cn(
              'flex items-center gap-2 text-xs transition-colors',
              !hasStarted ? 'text-text-muted' : met ? 'text-good' : 'text-critical'
            )}
          >
            {!hasStarted ? (
              <span className="h-3.5 w-3.5 shrink-0" />
            ) : met ? (
              <Check className="h-3.5 w-3.5 shrink-0" strokeWidth={2} />
            ) : (
              <X className="h-3.5 w-3.5 shrink-0" strokeWidth={2} />
            )}
            {label}
          </li>
        )
      })}
    </ul>
  )
}
