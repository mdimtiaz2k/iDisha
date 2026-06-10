"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { BookOpen, GraduationCap, KeyRound, Link2, LogOut, Plus, RefreshCw, UserPlus, Users, X } from "lucide-react";
import api from "@/lib/api";

interface SchoolInfo {
  id: string;
  name: string;
  district: string;
  state: string;
  board: string;
  status: string;
}

interface Student {
  id: string;
  name: string;
  email: string | null;
  class_grade: string;
  profile_stage: string;
}

interface Counselor {
  id: string;
  name: string;
  email: string;
}

const STAGE_LABELS: Record<string, { label: string; color: string }> = {
  invited:         { label: "Invited",          color: "bg-gray-100 text-gray-600" },
  consented:       { label: "Consented",         color: "bg-blue-100 text-blue-700" },
  intake_partial:  { label: "Intake partial",    color: "bg-amber-100 text-amber-700" },
  intake_complete: { label: "Intake done",       color: "bg-orange-100 text-orange-700" },
  profiled:        { label: "Profiled",          color: "bg-purple-100 text-purple-700" },
  recommended:     { label: "Recommended",       color: "bg-emerald-100 text-emerald-700" },
  report_sent:     { label: "Report sent",       color: "bg-teal-100 text-teal-700" },
};

const EMPTY_COUNSELOR = { name: "", email: "", password: "" };

export default function SchoolDashboardPage() {
  const router = useRouter();
  const [school, setSchool] = useState<SchoolInfo | null>(null);
  const [students, setStudents] = useState<Student[]>([]);
  const [counselors, setCounselors] = useState<Counselor[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showModal, setShowModal] = useState(false);
  const [form, setForm] = useState(EMPTY_COUNSELOR);
  const [formLoading, setFormLoading] = useState(false);
  const [formError, setFormError] = useState("");
  const [showStudentModal, setShowStudentModal] = useState(false);
  const [studentForm, setStudentForm] = useState({ name: "", email: "", class_grade: "" });
  const [studentFormLoading, setStudentFormLoading] = useState(false);
  const [studentFormError, setStudentFormError] = useState("");
  const [sendingLink, setSendingLink] = useState<string | null>(null);
  const [linkSentFor, setLinkSentFor] = useState<string | null>(null);
  const [showPwModal, setShowPwModal] = useState(false);
  const [pwForm, setPwForm] = useState({ current: "", next: "", confirm: "" });
  const [pwError, setPwError] = useState("");
  const [pwLoading, setPwLoading] = useState(false);
  const [pwSuccess, setPwSuccess] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const meRes = await api.get("/api/v1/auth/me");
      const schoolId = meRes.data.school_id;
      if (!schoolId) { setError("No school linked to your account."); setLoading(false); return; }

      const [schoolRes, studentsRes, counselorsRes] = await Promise.all([
        api.get(`/api/v1/schools/${schoolId}`),
        api.get("/api/v1/students?page=1&page_size=100"),
        api.get(`/api/v1/schools/${schoolId}/counselors`),
      ]);

      setSchool(schoolRes.data);
      setStudents(studentsRes.data.items ?? []);
      setCounselors(counselorsRes.data);
    } catch (err: unknown) {
      const s = (err as { response?: { status?: number } })?.response?.status;
      if (s === 401) { router.push("/login"); return; }
      setError("Failed to load dashboard data.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const token = localStorage.getItem("idisha_token");
    if (!token) { router.push("/login"); return; }
    const role = localStorage.getItem("idisha_role");
    if (role === "platform_admin") { router.push("/"); return; }
    load();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  function signOut() {
    localStorage.clear();
    router.push("/login");
  }

  async function handleEnrollStudent(e: FormEvent) {
    e.preventDefault();
    setStudentFormError("");
    setStudentFormLoading(true);
    try {
      await api.post("/api/v1/students", studentForm);
      setShowStudentModal(false);
      setStudentForm({ name: "", email: "", class_grade: "" });
      await load();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setStudentFormError(detail || "Failed to enroll student.");
    } finally {
      setStudentFormLoading(false);
    }
  }

  async function handleAddCounselor(e: FormEvent) {
    e.preventDefault();
    setFormError("");
    setFormLoading(true);
    try {
      await api.post(`/api/v1/schools/${school!.id}/counselors`, form);
      setShowModal(false);
      setForm(EMPTY_COUNSELOR);
      await load();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setFormError(detail || "Failed to add counselor.");
    } finally {
      setFormLoading(false);
    }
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

  async function sendInviteLink(studentId: string) {
    setSendingLink(studentId);
    try {
      await api.post(`/api/v1/students/${studentId}/send-link`);
      setLinkSentFor(studentId);
      setTimeout(() => setLinkSentFor(null), 3000);
    } catch {
      setError("Failed to send invite link.");
    } finally {
      setSendingLink(null);
    }
  }

  const stageCount = students.reduce<Record<string, number>>((acc, s) => {
    acc[s.profile_stage] = (acc[s.profile_stage] ?? 0) + 1;
    return acc;
  }, {});

  const progressStages = ["intake_complete", "profiled", "recommended", "report_sent"];
  const progressed = progressStages.reduce((n, k) => n + (stageCount[k] ?? 0), 0);

  return (
    <main className="mx-auto max-w-7xl px-6 py-10">
      {/* Header */}
      <header className="rounded-[2rem] border border-primary/10 bg-white/75 p-8 shadow-[0_24px_70px_rgba(90,52,28,0.08)] backdrop-blur">
        <div className="flex items-start justify-between">
          <div>
            <p className="text-sm font-semibold uppercase tracking-[0.28em] text-primary-dark/70">School Admin</p>
            <h1 className="font-display mt-3 text-4xl text-text-primary">
              {loading ? "Loading…" : (school?.name ?? "Your School")}
            </h1>
            {school && (
              <p className="mt-2 text-sm text-text-primary/60">
                {school.district}, {school.state} · {school.board}
              </p>
            )}
          </div>
          <div className="flex gap-2">
            <button onClick={load} disabled={loading}
              className="flex items-center gap-2 rounded-xl border border-primary/20 px-4 py-2 text-sm text-text-primary/70 transition hover:border-primary hover:text-primary disabled:opacity-40">
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} /> Refresh
            </button>
            <button onClick={() => { setShowPwModal(true); setPwError(""); setPwSuccess(false); }}
              className="flex items-center gap-2 rounded-xl border border-primary/20 px-4 py-2 text-sm text-text-primary/70 transition hover:border-primary hover:text-primary">
              <KeyRound className="h-4 w-4" /> Change password
            </button>
            <button onClick={signOut}
              className="flex items-center gap-2 rounded-xl border border-primary/20 px-4 py-2 text-sm text-text-primary/70 transition hover:border-red-300 hover:text-red-600">
              <LogOut className="h-4 w-4" /> Sign out
            </button>
          </div>
        </div>

        {error && <p className="mt-4 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}

        {/* Stat cards */}
        <div className="mt-8 grid gap-4 sm:grid-cols-3">
          {[
            { icon: GraduationCap, label: "Total students",    value: loading ? "…" : String(students.length) },
            { icon: Users,         label: "Counselors",        value: loading ? "…" : String(counselors.length) },
            { icon: BookOpen,      label: "Completed sessions", value: loading ? "…" : String(progressed) },
          ].map(({ icon: Icon, label, value }) => (
            <div key={label} className="rounded-[1.5rem] border border-primary/10 bg-[#fffaf5] p-5">
              <Icon className="h-5 w-5 text-primary-dark" />
              <p className="mt-4 text-sm text-text-primary/60">{label}</p>
              <p className="mt-2 text-3xl font-semibold text-text-primary">{value}</p>
            </div>
          ))}
        </div>
      </header>

      <div className="mt-8 grid gap-8 xl:grid-cols-[1.5fr_1fr]">
        {/* Students table */}
        <div className="rounded-[2rem] border border-primary/10 bg-white/80 p-6 shadow-[0_20px_50px_rgba(90,52,28,0.06)]">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-semibold uppercase tracking-[0.24em] text-primary-dark/70">Students</p>
              <h2 className="mt-2 text-2xl font-semibold text-text-primary">Enrolled students</h2>
            </div>
            <button
              onClick={() => { setShowStudentModal(true); setStudentFormError(""); setStudentForm({ name: "", email: "", class_grade: "" }); }}
              className="inline-flex items-center gap-2 rounded-full bg-primary px-4 py-2 text-sm font-semibold text-white transition hover:bg-primary-dark"
            >
              <UserPlus className="h-4 w-4" /> Enroll student
            </button>
          </div>

          <div className="mt-6 overflow-hidden rounded-[1.5rem] border border-primary/10">
            {loading ? (
              <div className="py-12 text-center text-sm text-text-primary/50">Loading…</div>
            ) : students.length === 0 ? (
              <div className="py-12 text-center text-sm text-text-primary/50">No students yet.</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-primary/10 text-left">
                  <thead className="bg-[#fffaf5] text-sm text-text-primary/70">
                    <tr>
                      {["Name", "Email", "Grade", "Stage", ""].map((h) => (
                        <th key={h} className="px-4 py-4 font-medium">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-primary/10 bg-white text-sm text-text-primary">
                    {students.map((s) => {
                      const stage = STAGE_LABELS[s.profile_stage] ?? { label: s.profile_stage, color: "bg-gray-100 text-gray-600" };
                      const isSending = sendingLink === s.id;
                      const wasSent = linkSentFor === s.id;
                      return (
                        <tr key={s.id}>
                          <td className="px-4 py-4 font-medium">{s.name}</td>
                          <td className="px-4 py-4 text-text-primary/70">{s.email ?? <span className="text-text-primary/30 italic">—</span>}</td>
                          <td className="px-4 py-4 text-text-primary/70">{s.class_grade}</td>
                          <td className="px-4 py-4">
                            <span className={`rounded-full px-3 py-1 text-xs font-semibold ${stage.color}`}>
                              {stage.label}
                            </span>
                          </td>
                          <td className="px-4 py-4 text-right">
                            <button
                              onClick={() => sendInviteLink(s.id)}
                              disabled={isSending}
                              title="Send / resend invite link"
                              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition disabled:opacity-40 ${
                                wasSent
                                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                                  : "border-primary/20 text-text-primary/60 hover:border-primary hover:text-primary"
                              }`}
                            >
                              <Link2 className="h-3.5 w-3.5" />
                              {isSending ? "Sending…" : wasSent ? "Sent!" : "Send link"}
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {/* Counselors */}
        <div className="rounded-[2rem] border border-primary/10 bg-white/80 p-6 shadow-[0_20px_50px_rgba(90,52,28,0.06)]">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-semibold uppercase tracking-[0.24em] text-primary-dark/70">Team</p>
              <h2 className="mt-2 text-2xl font-semibold text-text-primary">Counselors</h2>
            </div>
            <button
              onClick={() => { setShowModal(true); setFormError(""); setForm(EMPTY_COUNSELOR); }}
              className="inline-flex items-center gap-2 rounded-full bg-primary px-4 py-2 text-sm font-semibold text-white transition hover:bg-primary-dark"
            >
              <Plus className="h-4 w-4" /> Add
            </button>
          </div>

          <div className="mt-6 space-y-3">
            {loading ? (
              <div className="py-8 text-center text-sm text-text-primary/50">Loading…</div>
            ) : counselors.length === 0 ? (
              <div className="rounded-[1.5rem] border border-dashed border-primary/20 py-10 text-center text-sm text-text-primary/50">
                No counselors yet.{" "}
                <button onClick={() => setShowModal(true)} className="text-primary underline">Add one now.</button>
              </div>
            ) : (
              counselors.map((c) => (
                <div key={c.id} className="flex items-center gap-4 rounded-[1.5rem] border border-primary/10 bg-[#fffaf5] px-5 py-4">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-primary/10 text-sm font-semibold text-primary">
                    {c.name.charAt(0).toUpperCase()}
                  </div>
                  <div className="min-w-0">
                    <p className="truncate font-medium text-text-primary">{c.name}</p>
                    <p className="truncate text-xs text-text-primary/60">{c.email}</p>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Stage breakdown */}
      {!loading && Object.keys(stageCount).length > 0 && (
        <section className="mt-8 rounded-[2rem] border border-primary/10 bg-white/80 p-6 shadow-[0_20px_50px_rgba(90,52,28,0.06)]">
          <p className="text-sm font-semibold uppercase tracking-[0.24em] text-primary-dark/70">Progress</p>
          <h2 className="mt-2 text-2xl font-semibold text-text-primary">Student pipeline</h2>
          <div className="mt-6 flex flex-wrap gap-3">
            {Object.entries(STAGE_LABELS).map(([key, { label, color }]) => {
              const count = stageCount[key] ?? 0;
              if (count === 0) return null;
              return (
                <div key={key} className={`flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold ${color}`}>
                  {label}
                  <span className="rounded-full bg-white/60 px-2 py-0.5 text-xs font-bold">{count}</span>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Enroll Student Modal */}
      {showStudentModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-[2rem] border border-primary/10 bg-white p-8 shadow-[0_30px_80px_rgba(90,52,28,0.15)]">
            <div className="flex items-center justify-between">
              <h2 className="text-2xl font-semibold text-text-primary">Enroll student</h2>
              <button onClick={() => setShowStudentModal(false)} className="rounded-full p-2 text-text-primary/50 hover:bg-bg-warm hover:text-text-primary">
                <X className="h-5 w-5" />
              </button>
            </div>
            <p className="mt-2 text-sm text-text-primary/60">
              The student will receive a welcome email with a link to log in and start their career assessment.
            </p>

            {studentFormError && (
              <p className="mt-4 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{studentFormError}</p>
            )}

            <form onSubmit={handleEnrollStudent} className="mt-6 space-y-4">
              <div>
                <label className="mb-1 block text-xs font-semibold text-text-primary/70">Student name</label>
                <input
                  required
                  value={studentForm.name}
                  onChange={(e) => setStudentForm((f) => ({ ...f, name: e.target.value }))}
                  placeholder="Priya Sharma"
                  className="w-full rounded-xl border border-primary/20 bg-bg-warm px-3 py-2.5 text-sm text-text-primary outline-none focus:border-primary"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-text-primary/70">Email address</label>
                <input
                  required
                  type="email"
                  value={studentForm.email}
                  onChange={(e) => setStudentForm((f) => ({ ...f, email: e.target.value }))}
                  placeholder="priya@example.com"
                  className="w-full rounded-xl border border-primary/20 bg-bg-warm px-3 py-2.5 text-sm text-text-primary outline-none focus:border-primary"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-text-primary/70">Class / Grade</label>
                <select
                  required
                  value={studentForm.class_grade}
                  onChange={(e) => setStudentForm((f) => ({ ...f, class_grade: e.target.value }))}
                  className="w-full rounded-xl border border-primary/20 bg-bg-warm px-3 py-2.5 text-sm text-text-primary outline-none focus:border-primary"
                >
                  <option value="">Select grade</option>
                  {["8", "9", "10", "11", "12"].map((g) => (
                    <option key={g} value={g}>Grade {g}</option>
                  ))}
                </select>
              </div>
              <div className="flex justify-end gap-3 pt-2">
                <button type="button" onClick={() => setShowStudentModal(false)}
                  className="rounded-full border border-primary/20 px-5 py-2.5 text-sm font-semibold text-text-primary/70 transition hover:border-primary/40">
                  Cancel
                </button>
                <button type="submit" disabled={studentFormLoading}
                  className="rounded-full bg-primary px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-dark disabled:opacity-60">
                  {studentFormLoading ? "Enrolling…" : "Enroll & send invite"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Add Counselor Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-[2rem] border border-primary/10 bg-white p-8 shadow-[0_30px_80px_rgba(90,52,28,0.15)]">
            <div className="flex items-center justify-between">
              <h2 className="text-2xl font-semibold text-text-primary">Add counselor</h2>
              <button onClick={() => setShowModal(false)} className="rounded-full p-2 text-text-primary/50 hover:bg-bg-warm hover:text-text-primary">
                <X className="h-5 w-5" />
              </button>
            </div>

            {formError && (
              <p className="mt-4 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{formError}</p>
            )}

            <form onSubmit={handleAddCounselor} className="mt-6 space-y-4">
              {[
                { label: "Full name",          key: "name",     type: "text",     placeholder: "Dr. Meena Sharma" },
                { label: "Email address",      key: "email",    type: "email",    placeholder: "counselor@school.edu" },
                { label: "Temporary password", key: "password", type: "password", placeholder: "At least 8 characters" },
              ].map(({ label, key, type, placeholder }) => (
                <div key={key}>
                  <label className="mb-1 block text-xs font-semibold text-text-primary/70">{label}</label>
                  <input
                    required
                    type={type}
                    value={form[key as keyof typeof form]}
                    onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
                    placeholder={placeholder}
                    className="w-full rounded-xl border border-primary/20 bg-bg-warm px-3 py-2.5 text-sm text-text-primary outline-none focus:border-primary"
                  />
                </div>
              ))}
              <p className="text-xs text-text-primary/50">
                Share the temporary password with the counselor. They can change it after logging in at the counselor portal.
              </p>
              <div className="flex justify-end gap-3 pt-2">
                <button type="button" onClick={() => setShowModal(false)}
                  className="rounded-full border border-primary/20 px-5 py-2.5 text-sm font-semibold text-text-primary/70 transition hover:border-primary/40">
                  Cancel
                </button>
                <button type="submit" disabled={formLoading}
                  className="rounded-full bg-primary px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-dark disabled:opacity-60">
                  {formLoading ? "Adding…" : "Add counselor"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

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
