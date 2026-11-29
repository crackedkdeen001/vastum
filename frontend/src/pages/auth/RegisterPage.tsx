import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Link, useNavigate } from 'react-router-dom'
import { AuthLayout } from './AuthLayout'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input, Label } from '@/components/ui/Input'
import { PasswordChecklist, checkPassword, isPasswordValid } from '@/components/ui/PasswordChecklist'
import { useAuthStore } from '@/stores/authStore'
import { api } from '@/api/client'
import type { Role } from '@/stores/authStore'

interface UserOut {
  id: string
  facility_id: string
  full_name: string
  email: string
  role: Role
}

const schema = z.object({
  facilityName:    z.string().min(2, 'Enter your facility name'),
  fullName:        z.string().min(2, 'Enter your full name'),
  email:           z.string().email('Enter a valid email'),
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

interface RegisterResponse {
  user: UserOut
  access_token: string
  refresh_token: string
}

export default function RegisterPage() {
  const setAuth = useAuthStore(s => s.setAuth)
  const navigate = useNavigate()
  const [serverError, setServerError] = useState<string | null>(null)

  const { register, handleSubmit, watch, formState: { errors, isSubmitting } } =
    useForm<FormValues>({ resolver: zodResolver(schema) })

  const password = watch('password', '')

  const onSubmit = async (values: FormValues) => {
    setServerError(null)
    try {
      const res = await api.public.post<RegisterResponse>('/auth/register', {
        facility_name: values.facilityName,
        full_name:     values.fullName,
        email:         values.email,
        password:      values.password,
      })
      setAuth(
        { id: res.user.id, fullName: res.user.full_name, email: res.user.email, facilityId: res.user.facility_id },
        res.user.role,
        res.access_token,
        res.refresh_token,
      )
      navigate('/setup', { replace: true })
    } catch (err) {
      setServerError(err instanceof Error ? err.message : 'Registration failed. Please try again.')
    }
  }

  return (
    <AuthLayout>
      <Card>
        <h1 className="mb-1 font-grotesk text-xl font-medium text-ink">Create your account</h1>
        <p className="mb-6 text-sm text-text-secondary">Set up Vastum for your facility.</p>

        <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">

          <div className="space-y-1.5">
            <Label htmlFor="facilityName">Facility name</Label>
            <Input
              id="facilityName"
              placeholder="Lagos General Hospital"
              error={!!errors.facilityName}
              {...register('facilityName')}
            />
            {errors.facilityName && (
              <p className="text-xs text-critical">{errors.facilityName.message}</p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="fullName">Your full name</Label>
            <Input
              id="fullName"
              placeholder="Dr. Amaka Osei"
              error={!!errors.fullName}
              {...register('fullName')}
            />
            {errors.fullName && (
              <p className="text-xs text-critical">{errors.fullName.message}</p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="email">Work email</Label>
            <Input
              id="email"
              type="email"
              placeholder="amaka@hospital.ng"
              error={!!errors.email}
              {...register('email')}
            />
            {errors.email && (
              <p className="text-xs text-critical">{errors.email.message}</p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="password">Password</Label>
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
            Create account
          </Button>

        </form>

        <p className="mt-5 text-center text-sm text-text-muted">
          Already have an account?{' '}
          <Link to="/login" className="text-accent hover:underline">Sign in</Link>
        </p>
      </Card>
    </AuthLayout>
  )
}
