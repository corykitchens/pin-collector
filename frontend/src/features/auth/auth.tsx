import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { Navigate, Outlet, useLocation, useNavigate, useSearchParams } from "react-router";
import { z } from "zod";

import { ApiError, AUTH_EXPIRED_EVENT, errorMessage } from "@/api/http";
import { useLogin, useMe } from "@/api/queries";
import { Button } from "@/components/ui/button";
import { FieldError, Input, Label } from "@/components/ui/input";
import { Card, ErrorNote, PageSpinner } from "@/components/ui/misc";
import { useQueryClient } from "@tanstack/react-query";

/** Gate for every signed-in route. */
export function RequireAuth() {
  const me = useMe();
  const location = useLocation();
  const navigate = useNavigate();
  const qc = useQueryClient();

  useEffect(() => {
    const onExpired = () => {
      qc.setQueryData(["me"], null);
      navigate(`/login?next=${encodeURIComponent(location.pathname + location.search)}`, { replace: true });
    };
    window.addEventListener(AUTH_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, onExpired);
  }, [navigate, location, qc]);

  if (me.isPending) return <PageSpinner />;
  if (!me.data) {
    return <Navigate to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`} replace />;
  }
  return <Outlet />;
}

const schema = z.object({
  email: z.string().trim().min(1, "Enter your email"),
  password: z.string().min(1, "Enter your password"),
});
type LoginForm = z.infer<typeof schema>;

export function LoginPage() {
  const me = useMe();
  const login = useLogin();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const next = params.get("next")?.startsWith("/") ? params.get("next")! : "/pins";
  const { register, handleSubmit, formState } = useForm<LoginForm>({ resolver: zodResolver(schema) });

  if (me.data) return <Navigate to={next} replace />;

  const onSubmit = handleSubmit(async (values) => {
    await login.mutateAsync(values).then(
      () => navigate(next, { replace: true }),
      () => undefined, // shown below
    );
  });

  const err = login.error;
  const message =
    err instanceof ApiError && err.status === 429
      ? `Too many attempts. Try again in ${Math.ceil((err.body.retry_after ?? 60) / 60)} minutes.`
      : err
        ? errorMessage(err)
        : null;

  return (
    <div className="flex min-h-dvh items-center justify-center px-4">
      <Card className="w-full max-w-sm p-6">
        <div className="mb-6 text-center">
          <div className="text-2xl font-bold tracking-tight">
            <span className="text-primary">PIN</span> COLLECTOR
          </div>
          <p className="mt-1 text-sm text-muted-foreground">Sign in to your collection</p>
        </div>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="email">Email</Label>
            <Input id="email" type="email" autoComplete="username" {...register("email")} aria-invalid={!!formState.errors.email} />
            <FieldError message={formState.errors.email?.message} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="password">Password</Label>
            <Input
              id="password"
              type="password"
              autoComplete="current-password"
              {...register("password")}
              aria-invalid={!!formState.errors.password}
            />
            <FieldError message={formState.errors.password?.message} />
          </div>
          {message && <ErrorNote>{message}</ErrorNote>}
          <Button type="submit" className="w-full" disabled={login.isPending}>
            {login.isPending ? "Signing in…" : "Sign in"}
          </Button>
        </form>
      </Card>
    </div>
  );
}
