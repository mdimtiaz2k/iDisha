"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import api from "@/lib/api";

type Step = "request" | "verify" | "name";

function isEmail(value: string) {
  return value.includes("@");
}

export default function StudentLoginPage() {
  const router = useRouter();
  const [step, setStep] = useState<Step>("request");
  const [contact, setContact] = useState("");
  const [otp, setOtp] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [consentGiven, setConsentGiven] = useState(false);
  const [hasStudentRecord, setHasStudentRecord] = useState(false);

  function extractError(err: unknown, fallback: string): string {
    const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
    if (!detail) return fallback;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map((e: { msg?: string }) => e.msg ?? String(e)).join(". ");
    return fallback;
  }

  async function requestOtp(e: FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    const value = contact.trim();
    const body = isEmail(value) ? { email: value } : { phone: value };
    try {
      await api.post("/api/v1/auth/otp/request", body);
      setStep("verify");
    } catch (err) {
      setError(extractError(err, "Failed to send OTP. Check your email or phone and try again."));
    } finally {
      setLoading(false);
    }
  }

  async function verifyOtp(e: FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    const value = contact.trim();
    try {
      const { data } = await api.post("/api/v1/auth/otp/verify", {
        phone_or_email: value,
        otp,
      });
      // Clear any stale session data before writing the new user's data
      localStorage.removeItem("idisha_student_id");
      localStorage.setItem("idisha_token", data.access_token);
      localStorage.setItem("idisha_role", data.role);
      localStorage.setItem("idisha_user_id", data.user_id);

      const { data: me } = await api.get("/api/v1/auth/me");
      if (me.student_id) {
        localStorage.setItem("idisha_student_id", me.student_id);
      }

      const nameIsUnset = !me.name || me.name === value || me.name === value.toLowerCase();
      const enrolled = !!me.student_id;
      const needsConsent = enrolled && !me.consent_given;

      const PROFILE_STAGES = new Set(["intake_complete", "profiled", "recommended", "report_sent"]);
      const destination = PROFILE_STAGES.has(me.profile_stage) ? "/profile" : "/pre-survey";

      if (nameIsUnset) {
        setConsentGiven(me.consent_given ?? false);
        setHasStudentRecord(enrolled);
        setStep("name");
      } else if (needsConsent) {
        router.push("/consent");
      } else {
        router.push(destination);
      }
    } catch (err) {
      setError(extractError(err, "Invalid OTP. Please try again."));
    } finally {
      setLoading(false);
    }
  }

  async function saveName(e: FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await api.patch("/api/v1/auth/profile", { name: name.trim() });
      const { data: meAfterName } = await api.get("/api/v1/auth/me");
      const PROFILE_STAGES_AFTER = new Set(["intake_complete", "profiled", "recommended", "report_sent"]);
      const destAfterName = PROFILE_STAGES_AFTER.has(meAfterName.profile_stage) ? "/profile" : "/pre-survey";
      if (hasStudentRecord && !consentGiven) {
        router.push("/consent");
      } else {
        router.push(destAfterName);
      }
    } catch (err) {
      setError(extractError(err, "Failed to save name"));
    } finally {
      setLoading(false);
    }
  }

  const usingEmail = isEmail(contact);

  return (
    <main className="flex min-h-screen items-center justify-center bg-bg-warm px-4">
      <div className="w-full max-w-md rounded-[2rem] border border-primary/10 bg-white p-10 shadow-[0_24px_70px_rgba(90,52,28,0.1)]">
        <div className="mb-8 flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary text-xl font-semibold text-white">
            दि
          </div>
          <div>
            <p className="font-semibold text-text-primary">iDisha</p>
            <p className="text-sm text-text-primary/60">Your career guide</p>
          </div>
        </div>

        {step === "request" && (
          <>
            <h1 className="text-2xl font-semibold text-text-primary">Get started</h1>
            <p className="mt-1 text-sm text-text-primary/60">
              Enter your email or mobile number to receive a one-time login code
            </p>
            <form onSubmit={requestOtp} className="mt-8 space-y-4">
              <div>
                <label className="mb-1.5 block text-sm font-medium text-text-primary">
                  Email or mobile number
                </label>
                <input
                  type="text"
                  required
                  value={contact}
                  onChange={(e) => setContact(e.target.value)}
                  className="w-full rounded-xl border border-primary/20 bg-bg-warm px-4 py-3 text-sm text-text-primary outline-none focus:border-primary"
                  placeholder="you@email.com or 9876543210"
                  autoFocus
                />
                {contact && (
                  <p className="mt-1.5 text-xs text-text-primary/50">
                    {usingEmail ? "We'll send an OTP to this email" : "We'll send an OTP to this mobile number"}
                  </p>
                )}
              </div>
              {error && <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
              <button
                type="submit"
                disabled={loading || contact.trim().length < 3}
                className="w-full rounded-xl bg-primary py-3 text-sm font-semibold text-white transition hover:bg-primary-dark disabled:opacity-60"
              >
                {loading ? "Sending…" : "Send OTP"}
              </button>
            </form>
          </>
        )}

        {step === "verify" && (
          <>
            <h1 className="text-2xl font-semibold text-text-primary">Enter your code</h1>
            <p className="mt-1 text-sm text-text-primary/60">
              Sent to <strong>{contact}</strong>
              <button
                onClick={() => { setStep("request"); setOtp(""); }}
                className="ml-2 text-primary underline"
              >
                Change
              </button>
            </p>
            <form onSubmit={verifyOtp} className="mt-8 space-y-4">
              <div>
                <label className="mb-1.5 block text-sm font-medium text-text-primary">6-digit code</label>
                <input
                  type="text"
                  required
                  maxLength={6}
                  pattern="[0-9]{6}"
                  value={otp}
                  onChange={(e) => setOtp(e.target.value)}
                  className="w-full rounded-xl border border-primary/20 bg-bg-warm px-4 py-3 text-center text-2xl font-bold tracking-[0.5em] text-text-primary outline-none focus:border-primary"
                  placeholder="——————"
                  autoFocus
                />
              </div>
              {error && <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
              <button
                type="submit"
                disabled={loading || otp.length !== 6}
                className="w-full rounded-xl bg-primary py-3 text-sm font-semibold text-white transition hover:bg-primary-dark disabled:opacity-60"
              >
                {loading ? "Verifying…" : "Verify & continue"}
              </button>
            </form>
          </>
        )}

        {step === "name" && (
          <>
            <h1 className="text-2xl font-semibold text-text-primary">What&apos;s your name?</h1>
            <p className="mt-1 text-sm text-text-primary/60">Your counselor will see this on your profile</p>
            <form onSubmit={saveName} className="mt-8 space-y-4">
              <div>
                <label className="mb-1.5 block text-sm font-medium text-text-primary">Full name</label>
                <input
                  type="text"
                  required
                  minLength={2}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full rounded-xl border border-primary/20 bg-bg-warm px-4 py-3 text-sm text-text-primary outline-none focus:border-primary"
                  placeholder="e.g. Priya Sharma"
                  autoFocus
                />
              </div>
              {error && <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
              <button
                type="submit"
                disabled={loading || name.trim().length < 2}
                className="w-full rounded-xl bg-primary py-3 text-sm font-semibold text-white transition hover:bg-primary-dark disabled:opacity-60"
              >
                {loading ? "Saving…" : "Continue"}
              </button>
            </form>
          </>
        )}
      </div>
    </main>
  );
}
