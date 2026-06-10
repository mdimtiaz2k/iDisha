"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Activity, Building2, LogOut, Plus, RefreshCw, Send, ShieldCheck, Users, X } from "lucide-react";
import api from "@/lib/api";

interface Stats {
  schools: number;
  students: number;
  active_sessions_24h: number;
  completed_sessions: number;
  profile_stage_breakdown: Record<string, number>;
  agent_health: AgentHealth[];
}

interface AgentHealth {
  id: string;
  name: string;
  aim: string;
  status: string;
}

interface School {
  id: string;
  name: string;
  district: string;
  state: string;
  board: string;
  status: string;
  students_count: number;
  admin_name: string;
  admin_email: string;
}

const BOARDS = ["CBSE", "ICSE", "RBSE", "MSBSHSE", "TN_STATE", "UP_STATE", "OTHER"];

const EMPTY_FORM = {
  name: "", district: "", state: "", board: "CBSE",
  admin_name: "", admin_email: "", admin_phone: "",
};

export default function AdminHomePage() {
  const router = useRouter();
  const [stats, setStats] = useState<Stats | null>(null);
  const [schools, setSchools] = useState<School[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showModal, setShowModal] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formLoading, setFormLoading] = useState(false);
  const [formError, setFormError] = useState("");
  const [inviting, setInviting] = useState<string | null>(null);
  const [inviteMsg, setInviteMsg] = useState<Record<string, string>>({});

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [statsRes, schoolsRes] = await Promise.all([
        api.get("/api/v1/admin/stats"),
        api.get("/api/v1/schools"),
      ]);
      setStats(statsRes.data);
      setSchools(schoolsRes.data.items ?? schoolsRes.data);
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      if (status === 401) { router.push("/login"); return; }
      setError("Failed to load data. Make sure you are signed in.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const token = localStorage.getItem("idisha_token");
    if (!token) { router.push("/login"); return; }
    const role = localStorage.getItem("idisha_role");
    if (role === "school_admin") { router.push("/school"); return; }
    load();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  function signOut() {
    localStorage.clear();
    router.push("/login");
  }

  async function handleAddSchool(e: FormEvent) {
    e.preventDefault();
    setFormError("");
    setFormLoading(true);
    try {
      await api.post("/api/v1/schools", form);
      setShowModal(false);
      setForm(EMPTY_FORM);
      await load();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setFormError(detail || "Failed to create school.");
    } finally {
      setFormLoading(false);
    }
  }

  async function sendInvite(schoolId: string) {
    setInviting(schoolId);
    try {
      const { data } = await api.post(`/api/v1/schools/${schoolId}/invite`);
      setInviteMsg((m) => ({ ...m, [schoolId]: data.invite_link || "Invite sent" }));
    } catch {
      setInviteMsg((m) => ({ ...m, [schoolId]: "Failed to send invite" }));
    } finally {
      setInviting(null);
    }
  }

  const activeAgents = stats?.agent_health.filter((a) => a.status === "active").length ?? 0;
  const totalAgents = stats?.agent_health.length ?? 0;

  return (
    <main className="mx-auto max-w-7xl px-6 py-10">
      <header className="rounded-[2rem] border border-primary/10 bg-white/75 p-8 shadow-[0_24px_70px_rgba(90,52,28,0.08)] backdrop-blur">
        <div className="flex items-start justify-between">
          <div>
            <p className="text-sm font-semibold uppercase tracking-[0.28em] text-primary-dark/70">Admin portal</p>
            <h1 className="font-display mt-3 text-5xl text-text-primary">Overview</h1>
            <p className="mt-4 max-w-3xl text-base leading-8 text-text-primary/70">
              Track school onboarding, student coverage, and core agent health.
            </p>
          </div>
          <div className="flex gap-2">
            <button onClick={load} disabled={loading} className="flex items-center gap-2 rounded-xl border border-primary/20 px-4 py-2 text-sm text-text-primary/70 transition hover:border-primary hover:text-primary disabled:opacity-40">
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} /> Refresh
            </button>
            <button onClick={signOut} className="flex items-center gap-2 rounded-xl border border-primary/20 px-4 py-2 text-sm text-text-primary/70 transition hover:border-red-300 hover:text-red-600">
              <LogOut className="h-4 w-4" /> Sign out
            </button>
          </div>
        </div>

        {error && <p className="mt-4 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}

        <div className="mt-8 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {[
            { icon: Building2, label: "Schools live", value: loading ? "…" : String(stats?.schools ?? 0) },
            { icon: Users, label: "Students onboarded", value: loading ? "…" : String(stats?.students ?? 0) },
            { icon: Activity, label: "Active sessions (24h)", value: loading ? "…" : String(stats?.active_sessions_24h ?? 0) },
            { icon: ShieldCheck, label: "Agent health", value: loading ? "…" : `${activeAgents} / ${totalAgents} active` },
          ].map(({ icon: Icon, label, value }) => (
            <div key={label} className="rounded-[1.5rem] border border-primary/10 bg-[#fffaf5] p-5">
              <Icon className="h-5 w-5 text-primary-dark" />
              <p className="mt-4 text-sm text-text-primary/60">{label}</p>
              <p className="mt-2 text-3xl font-semibold text-text-primary">{value}</p>
            </div>
          ))}
        </div>
      </header>

      <section className="mt-8 grid gap-8 xl:grid-cols-[1.5fr_1fr]">
        {/* Schools table */}
        <div className="rounded-[2rem] border border-primary/10 bg-white/80 p-6 shadow-[0_20px_50px_rgba(90,52,28,0.06)]">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-semibold uppercase tracking-[0.24em] text-primary-dark/70">Schools</p>
              <h2 className="mt-2 text-2xl font-semibold text-text-primary">Partner schools</h2>
            </div>
            <button
              onClick={() => { setShowModal(true); setFormError(""); setForm(EMPTY_FORM); }}
              className="inline-flex items-center gap-2 rounded-full bg-primary px-4 py-2 text-sm font-semibold text-white transition hover:bg-primary-dark"
            >
              <Plus className="h-4 w-4" /> Add school
            </button>
          </div>

          <div className="mt-6 overflow-hidden rounded-[1.5rem] border border-primary/10">
            {loading ? (
              <div className="py-12 text-center text-sm text-text-primary/50">Loading…</div>
            ) : schools.length === 0 ? (
              <div className="py-12 text-center text-sm text-text-primary/50">
                No schools yet.{" "}
                <button onClick={() => setShowModal(true)} className="text-primary underline">Add one now.</button>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-primary/10 text-left">
                  <thead className="bg-[#fffaf5] text-sm text-text-primary/70">
                    <tr>
                      {["School", "District", "Board", "Students", "Status", "Action"].map((h) => (
                        <th key={h} className="px-4 py-4 font-medium">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-primary/10 bg-white text-sm text-text-primary">
                    {schools.map((s) => (
                      <tr key={s.id}>
                        <td className="px-4 py-4">
                          <p className="font-medium">{s.name}</p>
                          <p className="text-xs text-text-primary/50">{s.admin_email}</p>
                        </td>
                        <td className="px-4 py-4 text-text-primary/70">{s.district}</td>
                        <td className="px-4 py-4 text-text-primary/70">{s.board}</td>
                        <td className="px-4 py-4 text-text-primary/70">{s.students_count}</td>
                        <td className="px-4 py-4">
                          <span className="rounded-full bg-bg-warm px-3 py-1.5 text-xs font-semibold uppercase tracking-[0.18em] text-primary-dark">
                            {s.status}
                          </span>
                        </td>
                        <td className="px-4 py-4">
                          {inviteMsg[s.id] ? (
                            <p className="max-w-[180px] truncate text-xs text-emerald-700">{inviteMsg[s.id]}</p>
                          ) : (
                            <button
                              onClick={() => sendInvite(s.id)}
                              disabled={inviting === s.id}
                              className="inline-flex items-center gap-1.5 rounded-full border border-primary/20 px-3 py-1.5 text-xs font-semibold text-primary transition hover:bg-primary hover:text-white disabled:opacity-40"
                            >
                              <Send className="h-3 w-3" />
                              {inviting === s.id ? "Sending…" : "Send invite"}
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {/* Agent health */}
        <div className="rounded-[2rem] border border-primary/10 bg-white/80 p-6 shadow-[0_20px_50px_rgba(90,52,28,0.06)]">
          <p className="text-sm font-semibold uppercase tracking-[0.24em] text-primary-dark/70">Agent health</p>
          <h2 className="mt-2 text-2xl font-semibold text-text-primary">System monitor</h2>

          <div className="mt-6 space-y-4">
            {loading ? (
              <div className="py-8 text-center text-sm text-text-primary/50">Loading…</div>
            ) : (
              (stats?.agent_health ?? []).map((agent) => (
                <article key={agent.id} className="rounded-[1.5rem] border border-primary/10 bg-[#fffaf5] p-5">
                  <div className="flex items-start justify-between gap-4">
                    <div>
                      <h3 className="text-base font-semibold text-text-primary">{agent.id} · {agent.name}</h3>
                      <p className="mt-1 text-xs text-text-primary/60">{agent.aim}</p>
                    </div>
                    <span className={`rounded-full px-3 py-1.5 text-xs font-semibold uppercase tracking-[0.18em] ${
                      agent.status === "active" ? "bg-emerald-100 text-emerald-700" :
                      agent.status === "stub" ? "bg-amber-100 text-amber-700" :
                      "bg-red-100 text-red-700"
                    }`}>
                      {agent.status}
                    </span>
                  </div>
                </article>
              ))
            )}
          </div>
        </div>
      </section>

      {/* Student pipeline breakdown */}
      {!loading && stats?.profile_stage_breakdown && Object.keys(stats.profile_stage_breakdown).length > 0 && (
        <section className="mt-8 rounded-[2rem] border border-primary/10 bg-white/80 p-6 shadow-[0_20px_50px_rgba(90,52,28,0.06)]">
          <p className="text-sm font-semibold uppercase tracking-[0.24em] text-primary-dark/70">Platform overview</p>
          <h2 className="mt-2 text-2xl font-semibold text-text-primary">Student pipeline</h2>
          <div className="mt-6 flex flex-wrap gap-3">
            {(
              [
                ["invited",         "Invited",         "bg-gray-100 text-gray-600"],
                ["consented",       "Consented",        "bg-blue-100 text-blue-700"],
                ["intake_partial",  "Intake partial",   "bg-amber-100 text-amber-700"],
                ["intake_complete", "Intake done",      "bg-orange-100 text-orange-700"],
                ["profiled",        "Profiled",         "bg-purple-100 text-purple-700"],
                ["recommended",     "Recommended",      "bg-emerald-100 text-emerald-700"],
                ["report_sent",     "Report sent",      "bg-teal-100 text-teal-700"],
              ] as [string, string, string][]
            ).map(([key, label, color]) => {
              const count = stats.profile_stage_breakdown[key] ?? 0;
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

      {/* Add School Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-[2rem] border border-primary/10 bg-white p-8 shadow-[0_30px_80px_rgba(90,52,28,0.15)]">
            <div className="flex items-center justify-between">
              <h2 className="text-2xl font-semibold text-text-primary">Add new school</h2>
              <button onClick={() => setShowModal(false)} className="rounded-full p-2 text-text-primary/50 hover:bg-bg-warm hover:text-text-primary">
                <X className="h-5 w-5" />
              </button>
            </div>

            {formError && (
              <p className="mt-4 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{formError}</p>
            )}

            <form onSubmit={handleAddSchool} className="mt-6 space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                {[
                  { label: "School name", key: "name", placeholder: "Delhi Public School" },
                  { label: "District", key: "district", placeholder: "South Delhi" },
                  { label: "State", key: "state", placeholder: "Delhi" },
                  { label: "Principal / Admin name", key: "admin_name", placeholder: "Dr. Sharma" },
                ].map(({ label, key, placeholder }) => (
                  <div key={key}>
                    <label className="mb-1 block text-xs font-semibold text-text-primary/70">{label}</label>
                    <input
                      required
                      value={form[key as keyof typeof form]}
                      onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
                      placeholder={placeholder}
                      className="w-full rounded-xl border border-primary/20 bg-bg-warm px-3 py-2.5 text-sm text-text-primary outline-none focus:border-primary"
                    />
                  </div>
                ))}
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-text-primary/70">Board</label>
                <select
                  value={form.board}
                  onChange={(e) => setForm((f) => ({ ...f, board: e.target.value }))}
                  className="w-full rounded-xl border border-primary/20 bg-bg-warm px-3 py-2.5 text-sm text-text-primary outline-none focus:border-primary"
                >
                  {BOARDS.map((b) => <option key={b} value={b}>{b}</option>)}
                </select>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-text-primary/70">Admin email</label>
                  <input
                    type="email"
                    required
                    value={form.admin_email}
                    onChange={(e) => setForm((f) => ({ ...f, admin_email: e.target.value }))}
                    placeholder="principal@school.edu"
                    className="w-full rounded-xl border border-primary/20 bg-bg-warm px-3 py-2.5 text-sm text-text-primary outline-none focus:border-primary"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-text-primary/70">Admin phone</label>
                  <input
                    type="tel"
                    required
                    value={form.admin_phone}
                    onChange={(e) => setForm((f) => ({ ...f, admin_phone: e.target.value }))}
                    placeholder="9876543210"
                    className="w-full rounded-xl border border-primary/20 bg-bg-warm px-3 py-2.5 text-sm text-text-primary outline-none focus:border-primary"
                  />
                </div>
              </div>

              <div className="flex justify-end gap-3 pt-2">
                <button type="button" onClick={() => setShowModal(false)} className="rounded-full border border-primary/20 px-5 py-2.5 text-sm font-semibold text-text-primary/70 transition hover:border-primary/40">
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={formLoading}
                  className="rounded-full bg-primary px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-dark disabled:opacity-60"
                >
                  {formLoading ? "Creating…" : "Create school"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </main>
  );
}
