import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useSearchParams, useNavigate } from 'react-router-dom'
import { AuthLayout } from './AuthLayout'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input, Label } from '@/components/ui/Input'
import { PasswordChecklist, checkPassword, isPasswordValid } from '@/components/ui/PasswordChecklist'
import { LoadingSkeleton, ErrorState } from '@/components/ui/ScreenStates'
import { useAuthStore } from '@/stores/authStore'
import { api } from '@/api/client'
import type { Role } from '@/stores/authStore'

// ─── API shapes ───────────────────────────────────────────────────────────────

interface InvitePreviewOut {
  email: string
  role: Role
  full_name: string | null
  facility_name: string
  expires_at: string
}

interface UserOut {
  id: string
  facility_id: string
  full_name: string
  email: string
  role: Role
}

interface AcceptResponse {
  user: UserOut
  access_token: string
  refresh_token: string
}

// ─── Form schema ──────────────────────────────────────────────────────────────

const schema = z.object({
  fullName:        z.string().min(2, 'Enter your full name'),
  password:        z.string().refine(
    p => isPasswordValid(checkPassword(p)),
    'Password does not meet all requirements'
  ),
  confirmPassword: z.string(),
}).refine(d => d.password === d.confirmPassword, {
  message: 'Passwords do not match',
  path: ['confirmPassword'],
})

type FormValues = z.infer<typeof schema>

// ─── Page ─────────────────────────────────────────────────────────────────────

export default function InviteAcceptPage() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const setAuth = useAuthStore(s => s.setAuth)
  const token = searchParams.get('token')

  const [invite, setInvite] = useState<InvitePreviewOut | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [serverError, setServerError] = useState<string | null>(null)

  const { register, handleSubmit, watch, formState: { errors, isSubmitting } } =
    useForm<FormValues>({ resolver: zodResolver(schema) })

  const password = watch('password', '')

  useEffect(() => {
    if (!token) {
      setLoadError('Invalid invite link.')
      return
    }
    // GET /auth/invites/{token} — token in path, no body
    api.public.get<InvitePreviewOut>(`/auth/invites/${token}`)
      .then(setInvite)
      .catch(() => setLoadError('This invite link is invalid or has expired.'))
  }, [token])

  const onSubmit = async (values: FormValues) => {
    if (!token) return
    setServerError(null)
    try {
      const res = await api.public.post<AcceptResponse>('/auth/accept-invite', {
        token,
        full_name: values.fullName,
        password:  values.password,
      })
      setAuth(
        { id: res.user.id, fullName: res.user.full_name, email: res.user.email, facilityId: res.user.facility_id },
        res.user.role,
        res.access_token,
        res.refresh_token,
      )
      navigate(res.user.role === 'logger' ? '/log' : '/dashboard', { replace: true })
    } catch (err) {
      setServerError(err instanceof Error ? err.message : 'Could not accept invite. Please try again.')
    }
  }

  if (!token || loadError) {
    return (
      <AuthLayout>
        <Card>
          <ErrorState message={loadError ?? 'Missing invite token.'} />
        </Card>
      </AuthLayout>
    )
  }

  if (!invite) {
    return (
      <AuthLayout>
        <Card><LoadingSkeleton /></Card>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout>
      <Card>
        <h1 className="mb-1 font-grotesk text-xl font-medium text-ink">Accept your invite</h1>
        <p className="mb-6 text-sm text-text-secondary">
          You've been invited to <strong className="text-ink">{invite.facility_name}</strong> as{' '}
          <span className="text-ink">{invite.email}</span>.
        </p>

        <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">

          <div className="space-y-1.5">
            <Label htmlFor="fullName">Your full name</Label>
            <Input
              id="fullName"
              placeholder="Your name"
              defaultValue={invite.full_name ?? ''}
              error={!!errors.fullName}
              {...register('fullName')}
            />
            {errors.fullName && (
              <p className="text-xs text-critical">{errors.fullName.message}</p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="password">Create a password</Label>
            <Input
              id="password"
              type="password"
              placeholder="Create a password"
              error={!!errors.password}
              {...register('password')}
            />
            <PasswordChecklist password={password} />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="confirmPassword">Confirm password</Label>
            <Input
              id="confirmPassword"
              type="password"
              placeholder="Repeat your password"
              error={!!errors.confirmPassword}
              {...register('confirmPassword')}
            />
            {errors.confirmPassword && (
              <p className="text-xs text-critical">{errors.confirmPassword.message}</p>
            )}
          </div>

          {serverError && (
            <p className="rounded-xl bg-critical/10 px-4 py-2.5 text-sm text-critical">
              {serverError}
            </p>
          )}

          <Button
            type="submit"
            variant="primary"
            size="lg"
            loading={isSubmitting}
            className="w-full"
          >
            Set up my account
          </Button>

        </form>
      </Card>
    </AuthLayout>
  )
}
