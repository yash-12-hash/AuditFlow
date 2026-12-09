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

const registerSchema = z.object({
  full_name: z.string().min(2, "Full name is required"),
  email: z.string().email("Valid email is required"),
  password: z.string().min(8, "Password must be at least 8 characters"),
  organization_name: z.string().min(2, "Organization name is required"),
  country_code: z.string().length(2, "2-letter ISO code").default("IN"),
});

type RegisterForm = z.infer<typeof registerSchema>;

export default function RegisterPage() {
  const router = useRouter();
  const { loginWithTokens } = useAuth();
  const [error, setError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: { country_code: "IN" },
  });

  const onSubmit = async (values: RegisterForm) => {
    setError(null);
    try {
      const res = await apiFetch<{ access_token: string; refresh_token: string }>(
        "/auth/register",
        {
          method: "POST",
          body: JSON.stringify(values),
        }
      );
      await loginWithTokens(res.access_token, res.refresh_token);
      router.push("/dashboard");
    } catch (err: any) {
      setError(err?.message || "Registration failed");
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-[var(--bg-app)] px-4 py-8">
      <SurfaceCard className="w-full max-w-md p-8 space-y-6">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            Create Organization Workspace
          </h1>
          <p className="text-sm text-[var(--text-muted)]">
            Register as Organization Administrator for your trade compliance team.
          </p>
        </div>

        {error && <AlertBanner tone="fail">{error}</AlertBanner>}

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div>
            <label htmlFor="reg-full-name" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
              Full Name
            </label>
            <input
              id="reg-full-name"
              {...register("full_name")}
              className={INPUT_CLASSES}
              placeholder="Asha Verma"
            />
            {errors.full_name && (
              <p className="text-xs text-[var(--status-fail-text)] mt-1">{errors.full_name.message}</p>
            )}
          </div>

          <div>
            <label htmlFor="reg-email" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
              Work Email
            </label>
            <input
              id="reg-email"
              type="email"
              {...register("email")}
              className={INPUT_CLASSES}
              placeholder="asha@globaltrade.in"
            />
            {errors.email && (
              <p className="text-xs text-[var(--status-fail-text)] mt-1">{errors.email.message}</p>
            )}
          </div>

          <div>
            <label htmlFor="reg-password" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
              Password
            </label>
            <input
              id="reg-password"
              type="password"
              {...register("password")}
              className={INPUT_CLASSES}
              placeholder="Minimum 8 characters"
            />
            {errors.password && (
              <p className="text-xs text-[var(--status-fail-text)] mt-1">{errors.password.message}</p>
            )}
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div className="col-span-2">
              <label htmlFor="reg-org-name" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
                Organization Name
              </label>
              <input
                id="reg-org-name"
                {...register("organization_name")}
                className={INPUT_CLASSES}
                placeholder="Global Trade Logistics"
              />
              {errors.organization_name && (
                <p className="text-xs text-[var(--status-fail-text)] mt-1">
                  {errors.organization_name.message}
                </p>
              )}
            </div>
            <div>
              <label htmlFor="reg-country" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
                Country
              </label>
              <input
                id="reg-country"
                {...register("country_code")}
                className={`${INPUT_CLASSES} uppercase`}
                maxLength={2}
              />
              {errors.country_code && (
                <p className="text-xs text-[var(--status-fail-text)] mt-1">
                  {errors.country_code.message}
                </p>
              )}
            </div>
          </div>

          <Button type="submit" disabled={isSubmitting} className="w-full">
            {isSubmitting ? "Creating workspace..." : "Create Workspace"}
          </Button>
        </form>

        <div className="text-center text-sm text-[var(--text-muted)]">
          Already registered?{" "}
          <Link href="/login" className="text-[var(--accent-text)] hover:underline font-medium">
            Sign in
          </Link>
        </div>
      </SurfaceCard>
    </div>
  );
}
