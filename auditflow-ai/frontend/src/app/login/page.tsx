"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { AlertBanner } from "@/components/ui/StatusBadge";
import { Button, INPUT_CLASSES, SurfaceCard } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
});

type LoginForm = z.infer<typeof loginSchema>;

export default function LoginPage() {
  const router = useRouter();
  const { loginWithTokens } = useAuth();
  const [error, setError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({ resolver: zodResolver(loginSchema) });

  const onSubmit = async (values: LoginForm) => {
    setError(null);
    try {
      const res = await apiFetch<{ access_token: string; refresh_token: string }>("/auth/login", {
        method: "POST",
        body: JSON.stringify(values),
      });
      await loginWithTokens(res.access_token, res.refresh_token);
      router.push("/dashboard");
    } catch (err: any) {
      setError(err?.message || "Login failed");
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-[var(--bg-app)] px-4 py-8">
      <SurfaceCard className="w-full max-w-md p-8 space-y-6">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            Sign in to AuditFlow AI
          </h1>
          <p className="text-sm text-[var(--text-muted)]">
            Access your organization&apos;s trade verification workspace.
          </p>
        </div>

        {error && <AlertBanner tone="fail">{error}</AlertBanner>}

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div>
            <label htmlFor="login-email" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
              Email
            </label>
            <input
              id="login-email"
              type="email"
              {...register("email")}
              className={INPUT_CLASSES}
              placeholder="operator@company.com"
            />
            {errors.email && (
              <p className="text-xs text-[var(--status-fail-text)] mt-1">{errors.email.message}</p>
            )}
          </div>

          <div>
            <label htmlFor="login-password" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
              Password
            </label>
            <input
              id="login-password"
              type="password"
              {...register("password")}
              className={INPUT_CLASSES}
              placeholder="••••••••"
            />
            {errors.password && (
              <p className="text-xs text-[var(--status-fail-text)] mt-1">{errors.password.message}</p>
            )}
          </div>

          <Button type="submit" disabled={isSubmitting} className="w-full">
            {isSubmitting ? "Signing in..." : "Sign In"}
          </Button>
        </form>

        <div className="text-center text-sm text-[var(--text-muted)]">
          Need a new organization workspace?{" "}
          <Link href="/register" className="text-[var(--accent-text)] hover:underline font-medium">
            Register
          </Link>
        </div>
      </SurfaceCard>
    </div>
  );
}
