import { forwardRef, type InputHTMLAttributes, type LabelHTMLAttributes, type TextareaHTMLAttributes } from 'react'
import { cn } from '@/lib/cn'

// ─── Label ────────────────────────────────────────────────────────────────────

export function Label({ className, ...props }: LabelHTMLAttributes<HTMLLabelElement>) {
  return (
    <label
      className={cn('block text-sm font-medium text-ink', className)}
      {...props}
    />
  )
}

// ─── Shared field styles ──────────────────────────────────────────────────────

const baseField = [
  'w-full rounded-xl border bg-surface text-sm text-ink placeholder:text-text-muted',
  'transition-colors duration-150',
  'focus:outline-none focus:ring-2 focus:ring-offset-0',
  'disabled:cursor-not-allowed disabled:opacity-50',
].join(' ')

const fieldState = (error: boolean) =>
  error
    ? 'border-critical focus:border-critical focus:ring-critical/20'
    : 'border-border focus:border-accent focus:ring-accent/20'

// ─── Input ────────────────────────────────────────────────────────────────────

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  error?: boolean
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ error = false, className, ...props }, ref) => (
    <input
      ref={ref}
      className={cn(baseField, 'h-11 px-4', fieldState(error), className)}
      {...props}
    />
  ),
)
Input.displayName = 'Input'

// ─── Textarea ─────────────────────────────────────────────────────────────────

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  error?: boolean
}

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ error = false, className, ...props }, ref) => (
    <textarea
      ref={ref}
      className={cn(baseField, 'min-h-[88px] resize-y px-4 py-3', fieldState(error), className)}
      {...props}
    />
  ),
)
Textarea.displayName = 'Textarea'
