"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, Loader2, Shield, Smartphone } from "lucide-react";
import api from "@/lib/api";

type Step = "student-consent" | "parent-otp-request" | "parent-otp-verify" | "done";

export default function ConsentPage() {
  const router = useRouter();
  const [step, setStep] = useState<Step>("student-consent");
  const [studentId, setStudentId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Parent OTP state
  const [parentContact, setParentContact] = useState("");
  const [maskedContact, setMaskedContact] = useState("");
  const [otp, setOtp] = useState("");

  useEffect(() => {
    const token = localStorage.getItem("idisha_token");
    if (!token) { router.push("/login"); return; }

    const PAST_INTAKE = new Set(["intake_complete", "profiled", "recommended", "report_sent"]);
    api.get("/api/v1/auth/me").then(({ data }) => {
      if (!data.student_id) { router.push("/login"); return; }
      localStorage.setItem("idisha_student_id", data.student_id);
      setStudentId(data.student_id);
      if (data.consent_given) {
        // Already consented — check if parent consent also done (stored in profile_stage or psych_scores)
        router.push(PAST_INTAKE.has(data.profile_stage) ? "/profile" : "/pre-survey");
      }
    }).catch(() => router.push("/login"));
  }, [router]);

  async function giveStudentConsent() {
    if (!studentId) return;
    setLoading(true);
    setError("");
    try {
      await api.post(`/api/v1/students/${studentId}/consent`);
      setStep("parent-otp-request");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Failed to record consent. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  async function sendParentOtp() {
    if (!studentId || !parentContact.trim()) return;
    setLoading(true);
    setError("");
    try {
      const { data } = await api.post(`/api/v1/students/${studentId}/parent-otp/request`, {
        contact: parentContact.trim(),
      });
      setMaskedContact(data.contact_masked);
      setStep("parent-otp-verify");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Failed to send OTP. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  async function verifyParentOtp() {
    if (!studentId || !otp.trim()) return;
    setLoading(true);
    setError("");
    try {
      await api.post(`/api/v1/students/${studentId}/parent-otp/verify`, {
        contact: parentContact.trim(),
        otp: otp.trim(),
      });
      setStep("done");
      setTimeout(() => router.push("/pre-survey"), 1500);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Invalid OTP. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  async function skipParentOtp() {
    // Allow skip for cases where parent is unavailable — student can proceed
    const PAST_INTAKE = new Set(["intake_complete", "profiled", "recommended", "report_sent"]);
    try {
      const { data: me } = await api.get("/api/v1/auth/me");
      router.push(PAST_INTAKE.has(me.profile_stage) ? "/profile" : "/pre-survey");
    } catch {
      router.push("/pre-survey");
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-bg-warm px-4">
      <div className="w-full max-w-lg rounded-[2rem] border border-primary/10 bg-white p-10 shadow-[0_24px_70px_rgba(90,52,28,0.1)]">

        {/* Step 1 — Student Consent */}
        {step === "student-consent" && (
          <>
            <div className="mb-6 flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/10">
              <Shield className="h-7 w-7 text-primary" />
            </div>
            <p className="text-xs font-semibold uppercase tracking-widest text-primary/60">Step 1 of 2</p>
            <h1 className="mt-2 text-2xl font-semibold text-text-primary">Before we begin</h1>
            <p className="mt-2 text-sm text-text-primary/60">
              iDisha collects information to generate personalised career guidance. Please read and agree to proceed.
            </p>

            <div className="mt-6 space-y-3 rounded-xl bg-bg-warm p-5 text-sm text-text-primary/70">
              {[
                "We collect your academic background, interests, and psychometric responses to generate personalised career recommendations.",
                "Your data is shared with your school counselor and school administrator for academic guidance purposes only.",
                "Your data is never sold to third parties. You may request deletion at any time by contacting your school.",
                "AI-generated recommendations are for guidance only and should be discussed with your counselor and parents before making decisions.",
              ].map((text, i) => (
                <div key={i} className="flex gap-2.5">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
                  <p>{text}</p>
                </div>
              ))}
            </div>

            {error && <p className="mt-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}

            <button
              onClick={giveStudentConsent}
              disabled={loading || !studentId}
              className="mt-6 w-full rounded-xl bg-primary py-3 text-sm font-semibold text-white transition hover:bg-primary-dark disabled:opacity-60"
            >
              {loading ? "Recording…" : "I understand and agree →"}
            </button>
            <p className="mt-3 text-center text-xs text-text-primary/40">
              Consent version 1.0 · DPDP Act 2023 compliant
            </p>
          </>
        )}

        {/* Step 2a — Parent OTP Request */}
        {step === "parent-otp-request" && (
          <>
            <div className="mb-6 flex h-14 w-14 items-center justify-center rounded-2xl bg-amber-50">
              <Smartphone className="h-7 w-7 text-amber-600" />
            </div>
            <p className="text-xs font-semibold uppercase tracking-widest text-primary/60">Step 2 of 2</p>
            <h1 className="mt-2 text-2xl font-semibold text-text-primary">Parent / Guardian consent</h1>
            <p className="mt-2 text-sm text-text-primary/60">
              As required by DPDP Act 2023, a parent or guardian must also verify their consent for minors.
              Enter their email or phone to send a one-time verification code.
            </p>

            <div className="mt-5 space-y-3">
              <input
                type="text"
                value={parentContact}
                onChange={(e) => setParentContact(e.target.value)}
                placeholder="Parent email or phone number"
                className="w-full rounded-xl border border-primary/20 bg-bg-warm px-4 py-3 text-sm outline-none transition focus:border-primary focus:ring-1 focus:ring-primary/20"
              />
            </div>

            {error && <p className="mt-3 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}

            <button
              onClick={sendParentOtp}
              disabled={loading || !parentContact.trim()}
              className="mt-5 w-full rounded-xl bg-primary py-3 text-sm font-semibold text-white transition hover:bg-primary-dark disabled:opacity-60"
            >
              {loading ? <Loader2 className="mx-auto h-4 w-4 animate-spin" /> : "Send verification code"}
            </button>
            <button
              onClick={skipParentOtp}
              className="mt-3 w-full rounded-xl border border-primary/20 py-2.5 text-sm text-text-primary/60 transition hover:border-primary/40 hover:text-primary"
            >
              Skip for now (parent not available)
            </button>
          </>
        )}

        {/* Step 2b — OTP Entry */}
        {step === "parent-otp-verify" && (
          <>
            <div className="mb-6 flex h-14 w-14 items-center justify-center rounded-2xl bg-amber-50">
              <Smartphone className="h-7 w-7 text-amber-600" />
            </div>
            <h1 className="text-2xl font-semibold text-text-primary">Enter the code</h1>
            <p className="mt-2 text-sm text-text-primary/60">
              A 6-digit code was sent to <strong>{maskedContact}</strong>. Enter it below to confirm parent consent.
            </p>

            <input
              type="text"
              maxLength={6}
              value={otp}
              onChange={(e) => setOtp(e.target.value.replace(/\D/g, ""))}
              placeholder="6-digit code"
              className="mt-5 w-full rounded-xl border border-primary/20 bg-bg-warm px-4 py-3 text-center text-2xl font-bold tracking-[0.5em] outline-none transition focus:border-primary focus:ring-1 focus:ring-primary/20"
            />

            {error && <p className="mt-3 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}

            <button
              onClick={verifyParentOtp}
              disabled={loading || otp.length < 4}
              className="mt-5 w-full rounded-xl bg-primary py-3 text-sm font-semibold text-white transition hover:bg-primary-dark disabled:opacity-60"
            >
              {loading ? <Loader2 className="mx-auto h-4 w-4 animate-spin" /> : "Verify and continue"}
            </button>
            <button
              onClick={() => { setStep("parent-otp-request"); setOtp(""); setError(""); }}
              className="mt-3 w-full text-center text-xs text-text-primary/50 underline"
            >
              Resend code or change contact
            </button>
          </>
        )}

        {/* Done */}
        {step === "done" && (
          <div className="flex flex-col items-center py-6 text-center">
            <CheckCircle2 className="h-14 w-14 text-emerald-500" />
            <h1 className="mt-4 text-xl font-semibold text-text-primary">Consent verified!</h1>
            <p className="mt-2 text-sm text-text-primary/60">Taking you to the next step…</p>
            <Loader2 className="mt-4 h-5 w-5 animate-spin text-primary/50" />
          </div>
        )}
      </div>
    </main>
  );
}
