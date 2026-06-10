"use client";

import { FormEvent, Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CheckCircle2 } from "lucide-react";
import api from "@/lib/api";

type Step = "loading" | "error" | "form" | "done";

export default function OnboardPage() {
  return (
    <Suspense fallback={
      <main className="flex min-h-screen items-center justify-center bg-bg-warm">
        <p className="text-text-primary/50">Verifying invite link…</p>
      </main>
    }>
      <OnboardContent />
    </Suspense>
  );
}

function OnboardContent() {
  const router = useRouter();
  const params = useSearchParams();
  const token = params.get("token") ?? "";

  const [step, setStep] = useState<Step>("loading");
  const [schoolName, setSchoolName] = useState("");
  const [adminEmail, setAdminEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [formError, setFormError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!token) { setStep("error"); return; }
    api.get(`/api/v1/schools/onboard/${token}`)
      .then(({ data }) => {
        setSchoolName(data.school_name);
        setAdminEmail(data.admin_email);
        setStep("form");
      })
      .catch(() => setStep("error"));
  }, [token]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError("");
    if (password !== confirm) { setFormError("Passwords do not match."); return; }
    if (password.length < 8) { setFormError("Password must be at least 8 characters."); return; }
    setSubmitting(true);
    try {
      const { data } = await api.post(`/api/v1/schools/onboard/${token}`, { name, password });
      localStorage.setItem("idisha_token", data.access_token);
      localStorage.setItem("idisha_role", data.role);
      setStep("done");
      setTimeout(() => router.push(data.role === "school_admin" ? "/school" : "/"), 2000);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setFormError(detail || "Failed to complete setup. The link may have expired.");
    } finally {
      setSubmitting(false);
    }
  }

  if (step === "loading") {
    return (
      <main className="flex min-h-screen items-center justify-center bg-bg-warm">
        <p className="text-text-primary/50">Verifying invite link…</p>
      </main>
    );
  }

  if (step === "error") {
    return (
      <main className="flex min-h-screen items-center justify-center bg-bg-warm px-4">
        <div className="w-full max-w-md rounded-[2rem] border border-red-100 bg-white p-10 text-center shadow-[0_24px_70px_rgba(90,52,28,0.1)]">
          <h1 className="text-2xl font-semibold text-text-primary">Invalid invite link</h1>
          <p className="mt-3 text-sm text-text-primary/60">
            This link is invalid or has already been used. Please contact your iDisha platform administrator.
          </p>
        </div>
      </main>
    );
  }

  if (step === "done") {
    return (
      <main className="flex min-h-screen items-center justify-center bg-bg-warm px-4">
        <div className="w-full max-w-md rounded-[2rem] border border-primary/10 bg-white p-10 text-center shadow-[0_24px_70px_rgba(90,52,28,0.1)]">
          <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-500" />
          <h1 className="mt-4 text-2xl font-semibold text-text-primary">School activated!</h1>
          <p className="mt-2 text-sm text-text-primary/60">Redirecting to your dashboard…</p>
        </div>
      </main>
    );
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-bg-warm px-4">
      <div className="w-full max-w-md rounded-[2rem] border border-primary/10 bg-white p-10 shadow-[0_24px_70px_rgba(90,52,28,0.1)]">
        <div className="mb-8 flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary text-xl font-semibold text-white">
            दि
          </div>
          <div>
            <p className="font-semibold text-text-primary">iDisha</p>
            <p className="text-sm text-text-primary/60">School onboarding</p>
          </div>
        </div>

        <h1 className="text-2xl font-semibold text-text-primary">Set up your account</h1>
        <p className="mt-1 text-sm text-text-primary/60">
          You&apos;re setting up <strong className="text-text-primary">{schoolName}</strong>
        </p>

        <div className="mt-4 rounded-xl bg-bg-warm px-4 py-3 text-sm text-text-primary/70">
          Signing in as <span className="font-medium text-text-primary">{adminEmail}</span>
        </div>

        {formError && (
          <p className="mt-4 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{formError}</p>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label className="mb-1.5 block text-sm font-medium text-text-primary">Your name</label>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Dr. Sharma"
              className="w-full rounded-xl border border-primary/20 bg-bg-warm px-4 py-3 text-sm text-text-primary outline-none focus:border-primary"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-sm font-medium text-text-primary">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 8 characters"
              className="w-full rounded-xl border border-primary/20 bg-bg-warm px-4 py-3 text-sm text-text-primary outline-none focus:border-primary"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-sm font-medium text-text-primary">Confirm password</label>
            <input
              type="password"
              required
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              placeholder="Repeat your password"
              className="w-full rounded-xl border border-primary/20 bg-bg-warm px-4 py-3 text-sm text-text-primary outline-none focus:border-primary"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="mt-2 w-full rounded-xl bg-primary py-3 text-sm font-semibold text-white transition hover:bg-primary-dark disabled:opacity-60"
          >
            {submitting ? "Setting up…" : "Activate school account"}
          </button>
        </form>
      </div>
    </main>
  );
}
