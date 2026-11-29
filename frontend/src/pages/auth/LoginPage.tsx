import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Link, useNavigate, useLocation } from 'react-router-dom'
import { AuthLayout } from './AuthLayout'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input, Label } from '@/components/ui/Input'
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
  email:    z.string().email('Enter a valid email'),
  password: z.string().min(1, 'Enter your password'),
})

type FormValues = z.infer<typeof schema>

interface LoginResponse {
  user: UserOut
  access_token: string
  refresh_token: string
}

function roleHome(role: Role): string {
  return role === 'logger' ? '/log' : '/dashboard'
}

export default function LoginPage() {
  const setAuth = useAuthStore(s => s.setAuth)
  const navigate = useNavigate()
  const location = useLocation()
  const [serverError, setServerError] = useState<string | null>(null)

  const from = (location.state as { from?: { pathname: string } } | null)?.from?.pathname

  const { register, handleSubmit, formState: { errors, isSubmitting } } =
    useForm<FormValues>({ resolver: zodResolver(schema) })

  const onSubmit = async (values: FormValues) => {
    setServerError(null)
    try {
      const res = await api.public.post<LoginResponse>('/auth/login', {
        email:    values.email,
        password: values.password,
      })
      setAuth(
        { id: res.user.id, fullName: res.user.full_name, email: res.user.email, facilityId: res.user.facility_id },
        res.user.role,
        res.access_token,
        res.refresh_token,
      )
      navigate(from ?? roleHome(res.user.role), { replace: true })
    } catch (err) {
      setServerError(err instanceof Error ? err.message : 'Invalid email or password.')
    }
  }

  return (
    <AuthLayout>
      <Card>
        <h1 className="mb-1 font-grotesk text-xl font-medium text-ink">Welcome back</h1>
        <p className="mb-6 text-sm text-text-secondary">Sign in to your Vastum account.</p>

        <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">

          <div className="space-y-1.5">
            <Label htmlFor="email">Email</Label>
            <Input
              id="email"
              type="email"
              placeholder="you@hospital.ng"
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
              placeholder="Your password"
              error={!!errors.password}
              {...register('password')}
            />
            {errors.password && (
              <p className="text-xs text-critical">{errors.password.message}</p>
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
            Sign in
          </Button>

        </form>

        <p className="mt-5 text-center text-sm text-text-muted">
          No account yet?{' '}
          <Link to="/register" className="text-accent hover:underline">Register your facility</Link>
        </p>
      </Card>
    </AuthLayout>
  )
}
