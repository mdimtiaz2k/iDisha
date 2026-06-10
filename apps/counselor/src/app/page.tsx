"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, ChevronRight, Clock3, FileCheck2, KeyRound, LogOut, RefreshCw, X } from "lucide-react";
import api from "@/lib/api";

interface Student {
  id: string;
  user_id: string;
  school_id: string;
  class_grade: string;
  profile_stage: string;
  stream: string | null;
  created_at: string;
  name: string | null;
}

const STAGE_LABEL: Record<string, string> = {
  INTAKE_COMPLETE: "Intake complete",
  PROFILED: "Profile built",
  RECOMMENDED: "Recommendations ready",
  NEEDS_RETAKE: "Retake required",
  REPORT_SENT: "Report sent",
  INTAKE_PARTIAL: "Intake in progress",
  CONSENTED: "Consented",
  INVITED: "Invited",
};

const STAGE_PRIORITY: Record<string, string> = {
  RECOMMENDED: "Ready for review",
  NEEDS_RETAKE: "Low confidence — student redoing intake",
  REPORT_SENT: "Report shared with student",
  PROFILED: "Profile needs counselor notes",
  INTAKE_COMPLETE: "Awaiting profile build",
  INTAKE_PARTIAL: "Student follow-up required",
};

export default function CounselorHomePage() {
  const router = useRouter();
  const [students, setStudents] = useState<Student[]>([]);
  const [counselorName, setCounselorName] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showPwModal, setShowPwModal] = useState(false);
  const [pwForm, setPwForm] = useState({ current: "", next: "", confirm: "" });
  const [pwError, setPwError] = useState("");
  const [pwLoading, setPwLoading] = useState(false);
  const [pwSuccess, setPwSuccess] = useState(false);
  const [fairnessAlerts, setFairnessAlerts] = useState<{ axis: string; gap: number; message: string }[]>([]);
  const [fairnessDismissed, setFairnessDismissed] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [meRes, studentsRes] = await Promise.all([
        api.get("/api/v1/auth/me"),
        api.get("/api/v1/students?page_size=50"),
      ]);
      setCounselorName(meRes.data.name ?? null);

      // Load fairness alerts silently (don't block on failure)
      api.get("/api/v1/admin/fairness-report").then(({ data }) => {
        if (data.has_alerts) setFairnessAlerts(data.alerts ?? []);
      }).catch(() => {});

      const items: Student[] = studentsRes.data.items ?? studentsRes.data;
      setStudents(items);
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      if (status === 401) { router.push("/login"); return; }
      setError("Failed to load students.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const token = localStorage.getItem("idisha_token");
    if (!token) { router.push("/login"); return; }
    load();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  function signOut() {
    localStorage.clear();
    router.push("/login");
  }

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    setPwError("");
    if (pwForm.next !== pwForm.confirm) { setPwError("New passwords do not match."); return; }
    if (pwForm.next.length < 8) { setPwError("New password must be at least 8 characters."); return; }
    setPwLoading(true);
    try {
      await api.patch("/api/v1/auth/profile", { current_password: pwForm.current, new_password: pwForm.next });
      setPwSuccess(true);
      setPwForm({ current: "", next: "", confirm: "" });
      setTimeout(() => { setShowPwModal(false); setPwSuccess(false); }, 1500);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setPwError(detail || "Failed to change password.");
    } finally {
      setPwLoading(false);
    }
  }

  const stage = (s: Student) => s.profile_stage.toUpperCase();

  const readyCount = students.filter(
    (s) => stage(s) === "RECOMMENDED" || stage(s) === "PROFILED" || stage(s) === "NEEDS_RETAKE"
  ).length;

  const pendingCount = students.filter(
    (s) => stage(s) === "INTAKE_PARTIAL" || stage(s) === "INTAKE_COMPLETE"
  ).length;

  return (
    <main className="mx-auto max-w-7xl px-6 py-10">
      <header className="flex flex-col gap-6 rounded-[2rem] border border-primary/10 bg-white/75 p-8 shadow-[0_24px_70px_rgba(90,52,28,0.08)] backdrop-blur lg:flex-row lg:items-end lg:justify-between">
        <div>
          <p className="text-sm font-semibold uppercase tracking-[0.28em] text-primary-dark/70">Counselor console</p>
          <h1 className="font-display mt-3 text-5xl text-text-primary">Review Queue</h1>
          {counselorName && (
            <p className="mt-2 text-sm text-text-primary/60">Welcome, {counselorName}</p>
          )}
          <p className="mt-4 max-w-2xl text-base leading-8 text-text-primary/70">
            Students ready for human review, profile notes, and recommendation approval.
          </p>
        </div>

        <div className="flex flex-col items-end gap-3">
          <div className="flex gap-2">
            <button onClick={load} disabled={loading} className="flex items-center gap-2 rounded-xl border border-primary/20 px-4 py-2 text-sm text-text-primary/70 transition hover:border-primary hover:text-primary disabled:opacity-40">
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} /> Refresh
            </button>
            <button onClick={() => { setShowPwModal(true); setPwError(""); setPwSuccess(false); }} className="flex items-center gap-2 rounded-xl border border-primary/20 px-4 py-2 text-sm text-text-primary/70 transition hover:border-primary hover:text-primary">
              <KeyRound className="h-4 w-4" /> Change password
            </button>
            <button onClick={signOut} className="flex items-center gap-2 rounded-xl border border-primary/20 px-4 py-2 text-sm text-text-primary/70 transition hover:border-red-300 hover:text-red-600">
              <LogOut className="h-4 w-4" /> Sign out
            </button>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-[1.5rem] border border-primary/10 bg-[#fffaf5] px-5 py-4">
              <p className="text-sm text-text-primary/60">Ready for review</p>
              <p className="mt-2 text-3xl font-semibold text-text-primary">{loading ? "…" : readyCount}</p>
            </div>
            <div className="rounded-[1.5rem] border border-primary/10 bg-[#fffaf5] px-5 py-4">
              <p className="text-sm text-text-primary/60">Pending follow-up</p>
              <p className="mt-2 text-3xl font-semibold text-text-primary">{loading ? "…" : pendingCount}</p>
            </div>
          </div>
        </div>
      </header>

      {error && (
        <p className="mt-4 rounded-xl bg-red-50 px-6 py-4 text-sm text-red-700">{error}</p>
      )}

      {/* Fairness alert banner */}
      {fairnessAlerts.length > 0 && !fairnessDismissed && (
        <div className="mt-4 rounded-[1.5rem] border border-orange-200 bg-orange-50 p-5">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-orange-600" />
            <div className="flex-1">
              <p className="font-semibold text-orange-800">Fairness alert — score disparity detected</p>
              <ul className="mt-2 space-y-1">
                {fairnessAlerts.map((a) => (
                  <li key={a.axis} className="text-sm text-orange-700">
                    <strong>{a.axis}:</strong> {a.message}
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-orange-600">
                Review affected student groups to ensure equitable guidance. Contact the platform admin for a detailed fairness report.
              </p>
            </div>
            <button onClick={() => setFairnessDismissed(true)} className="rounded-full p-1 text-orange-600 hover:bg-orange-100">
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      <section className="mt-8 grid gap-5">
        {loading ? (
          <div className="rounded-[2rem] border border-primary/10 bg-white/80 py-16 text-center text-sm text-text-primary/50">
            Loading students…
          </div>
        ) : students.length === 0 ? (
          <div className="rounded-[2rem] border border-primary/10 bg-white/80 py-16 text-center text-sm text-text-primary/50">
            No students in your queue yet. Students appear here once they complete intake.
          </div>
        ) : (
          students.map((s) => (
            <article key={s.id} className="rounded-[1.75rem] border border-primary/10 bg-white/80 p-6 shadow-[0_20px_50px_rgba(90,52,28,0.06)]">
              <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
                <div className="space-y-3">
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-[0.24em] text-primary-dark/70">
                      Class {s.class_grade} · {s.stream ?? "Stream TBD"}
                    </p>
                    <h2 className="mt-1 text-2xl font-semibold text-text-primary">{s.name ?? `Student ${s.id.slice(0, 6)}`}</h2>
                  </div>
                  <div className="flex flex-wrap gap-3 text-sm text-text-primary/70">
                    <span className="inline-flex items-center gap-2 rounded-full bg-bg-warm px-3 py-2">
                      <FileCheck2 className="h-4 w-4 text-primary-dark" />
                      {STAGE_LABEL[stage(s)] ?? s.profile_stage}
                    </span>
                    {STAGE_PRIORITY[stage(s)] && (
                      <span className="inline-flex items-center gap-2 rounded-full bg-bg-warm px-3 py-2">
                        <Clock3 className="h-4 w-4 text-primary-dark" />
                        {STAGE_PRIORITY[stage(s)]}
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex flex-col items-start gap-3 lg:items-end">
                  {stage(s) === "INTAKE_COMPLETE" ? (
                    <button
                      onClick={() => router.push(`/review/${s.id}`)}
                      className="inline-flex items-center gap-2 rounded-full border border-primary px-5 py-3 text-sm font-semibold text-primary transition hover:bg-primary hover:text-white"
                    >
                      Build profile <ChevronRight className="h-4 w-4" />
                    </button>
                  ) : (
                    <button
                      onClick={() => router.push(`/review/${s.id}`)}
                      className="inline-flex items-center gap-2 rounded-full bg-primary px-5 py-3 text-sm font-semibold text-white transition hover:bg-primary-dark"
                    >
                      {stage(s) === "REPORT_SENT" ? "View profile" : "Open review"} <ChevronRight className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </div>
            </article>
          ))
        )}
      </section>

      {showPwModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4 backdrop-blur-sm">
          <div className="w-full max-w-sm rounded-[2rem] border border-primary/10 bg-white p-8 shadow-[0_30px_80px_rgba(90,52,28,0.15)]">
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-semibold text-text-primary">Change password</h2>
              <button onClick={() => setShowPwModal(false)} className="rounded-full p-2 text-text-primary/50 hover:bg-bg-warm">
                <X className="h-5 w-5" />
              </button>
            </div>

            {pwSuccess ? (
              <p className="mt-6 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-700">Password changed successfully!</p>
            ) : (
              <form onSubmit={handleChangePassword} className="mt-6 space-y-4">
                {pwError && <p className="rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{pwError}</p>}
                {[
                  { label: "Current password", key: "current" as const },
                  { label: "New password",     key: "next"    as const },
                  { label: "Confirm new",      key: "confirm" as const },
                ].map(({ label, key }) => (
                  <div key={key}>
                    <label className="mb-1 block text-xs font-semibold text-text-primary/70">{label}</label>
                    <input
                      type="password"
                      required
                      value={pwForm[key]}
                      onChange={(e) => setPwForm((f) => ({ ...f, [key]: e.target.value }))}
                      className="w-full rounded-xl border border-primary/20 bg-bg-warm px-3 py-2.5 text-sm outline-none focus:border-primary"
                    />
                  </div>
                ))}
                <button type="submit" disabled={pwLoading}
                  className="w-full rounded-xl bg-primary py-2.5 text-sm font-semibold text-white transition hover:bg-primary-dark disabled:opacity-60">
                  {pwLoading ? "Saving…" : "Update password"}
                </button>
              </form>
            )}
          </div>
        </div>
      )}
    </main>
  );
}
