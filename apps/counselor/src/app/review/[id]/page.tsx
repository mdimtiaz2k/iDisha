"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, Award, BookOpen, Bell, Check, CheckCircle2, ChevronDown, ChevronUp, FileCheck2, Loader2, MessageSquare, RefreshCw, TrendingUp } from "lucide-react";
import api from "@/lib/api";

interface Student {
  id: string;
  class_grade: string;
  stream: string | null;
  board: string;
  profile_stage: string;
  name: string | null;
  psych_scores: Record<string, unknown> | null;
}

interface Recommendation {
  id: string;
  rank: number;
  career_cluster: string;
  path_score: number;
  score_a: number;
  score_b: number;
  score_c: number;
  confidence_band: string;
  sample_roles: string[];
  entry_paths: string[];
  counselor_approved: boolean;
  counselor_notes: string | null;
  explanation_rule_trace: Record<string, unknown> | null;
  explanation_features: Record<string, unknown> | null;
  explanation_contextual: string | null;
}

interface Profile {
  riasec_scores: Record<string, number>;
  confidence_score: number;
  gaps_flagged: string[];
}

const BUILD_STEPS = [
  { label: "Reading intake conversation",      detail: "Parsing collected responses and context" },
  { label: "Building student profile vector",  detail: "Mapping interests, aspirations and academic data" },
  { label: "Scoring 12 career clusters",       detail: "Aptitude · Interest · Contextual fit analysis" },
  { label: "Running ontology rules engine",    detail: "Applying stream, SES and gateway checks" },
  { label: "Generating AI explanations",       detail: "Writing personalised career narratives" },
  { label: "Finalising recommendations",       detail: "Ranking and storing top career paths" },
];

const STEP_DURATIONS = [2000, 3000, 3500, 2500, 5000, 2000];

function BuildProgressOverlay({ studentName }: { studentName: string }) {
  const [currentStep, setCurrentStep] = useState(0);
  const [doneSteps, setDoneSteps] = useState<Set<number>>(new Set());
  const timerRef = useRef<NodeJS.Timeout[]>([]);

  useEffect(() => {
    let elapsed = 0;
    STEP_DURATIONS.forEach((dur, idx) => {
      const t = setTimeout(() => {
        setDoneSteps((prev) => new Set([...prev, idx]));
        if (idx + 1 < BUILD_STEPS.length) setCurrentStep(idx + 1);
      }, elapsed + dur);
      timerRef.current.push(t);
      elapsed += dur;
    });
    return () => timerRef.current.forEach(clearTimeout);
  }, []);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-bg-warm/90 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-[2rem] border border-primary/10 bg-white p-8 shadow-[0_32px_80px_rgba(90,52,28,0.15)]">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary/10">
            <Loader2 className="h-6 w-6 animate-spin text-primary" />
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.24em] text-primary-dark/70">AI pipeline running</p>
            <h2 className="mt-0.5 text-lg font-semibold text-text-primary">
              Building {studentName}&apos;s profile
            </h2>
          </div>
        </div>

        <div className="space-y-3">
          {BUILD_STEPS.map((step, idx) => {
            const isDone = doneSteps.has(idx);
            const isActive = idx === currentStep && !isDone;
            return (
              <div
                key={idx}
                className={`flex items-start gap-3 rounded-xl px-4 py-3 transition-all duration-500 ${
                  isDone
                    ? "bg-emerald-50"
                    : isActive
                    ? "bg-primary/5 ring-1 ring-primary/20"
                    : "opacity-35"
                }`}
              >
                <div className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center">
                  {isDone ? (
                    <CheckCircle2 className="h-5 w-5 text-emerald-500" />
                  ) : isActive ? (
                    <Loader2 className="h-4 w-4 animate-spin text-primary" />
                  ) : (
                    <div className="h-2 w-2 rounded-full bg-text-primary/20" />
                  )}
                </div>
                <div className="min-w-0">
                  <p className={`text-sm font-medium ${isDone ? "text-emerald-700" : isActive ? "text-text-primary" : "text-text-primary/40"}`}>
                    {step.label}
                  </p>
                  {(isDone || isActive) && (
                    <p className="mt-0.5 text-xs text-text-primary/50">{step.detail}</p>
                  )}
                </div>
              </div>
            );
          })}
        </div>

        <p className="mt-6 text-center text-xs text-text-primary/40">
          This takes 10 – 25 seconds · do not close this page
        </p>
      </div>
    </div>
  );
}

export default function ReviewPage() {
  const router = useRouter();
  const params = useParams();
  const studentId = params.id as string;

  const [student, setStudent] = useState<Student | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [recs, setRecs] = useState<Recommendation[]>([]);
  const [loading, setLoading] = useState(true);
  const [building, setBuilding] = useState(false);
  const [buildSuccess, setBuildSuccess] = useState(false);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [approving, setApproving] = useState<string | null>(null);
  const [approved, setApproved] = useState<Set<string>>(new Set());
  const [error, setError] = useState("");

  // Rule trace and intake transcript expansion state
  const [expandedTrace, setExpandedTrace] = useState<Set<string>>(new Set());
  const [intakeTranscript, setIntakeTranscript] = useState<{ role: string; content: string }[] | null>(null);
  const [transcriptOpen, setTranscriptOpen] = useState(false);
  const [transcriptLoading, setTranscriptLoading] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const token = localStorage.getItem("idisha_token");
      if (!token) { router.push("/login"); return; }

      const studentRes = await api.get(`/api/v1/students/${studentId}`);
      const s = studentRes.data;
      setStudent({ ...s, name: s.name ?? `Student ${studentId.slice(0, 6)}` });

      const [profRes, recRes] = await Promise.allSettled([
        api.get(`/api/v1/profile/${studentId}`),
        api.get(`/api/v1/recommend/${studentId}`),
      ]);

      if (profRes.status === "fulfilled") setProfile(profRes.value.data);
      if (recRes.status === "fulfilled") {
        const items: Recommendation[] = recRes.value.data ?? [];
        setRecs(items);
        const initialApproved = new Set(items.filter((r) => r.counselor_approved).map((r) => r.id));
        setApproved(initialApproved);
        const initialNotes: Record<string, string> = {};
        items.forEach((r) => { if (r.counselor_notes) initialNotes[r.id] = r.counselor_notes; });
        setNotes(initialNotes);
      }
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      if (status === 401) { router.push("/login"); return; }
      setError("Failed to load student data.");
    } finally {
      setLoading(false);
    }
  }

  async function buildProfile() {
    setBuilding(true);
    setBuildSuccess(false);
    setError("");
    try {
      await api.post("/api/v1/profile/build", { student_id: studentId });
      setBuildSuccess(true);
      await new Promise((r) => setTimeout(r, 1200));
      setBuilding(false);
      await load();
    } catch {
      setBuilding(false);
      setError("Profile build failed. Check that the student has completed intake.");
    }
  }

  async function approveRec(recId: string) {
    setApproving(recId);
    try {
      const note = notes[recId] || "";
      await api.patch(`/api/v1/recommend/${studentId}/${recId}/approve`, null, {
        params: { notes: note || undefined },
      });
      setApproved((s) => new Set([...s, recId]));
    } catch {
      setError("Failed to approve recommendation.");
    } finally {
      setApproving(null);
    }
  }

  async function loadTranscript() {
    if (intakeTranscript) { setTranscriptOpen(true); return; }
    setTranscriptLoading(true);
    try {
      const { data } = await api.get(`/api/v1/intake/counselor/student/${studentId}/latest`);
      const history: { role: string; content: string }[] = (data.conversation_history || []).map((msg: Record<string, unknown>) => ({
        role: (msg.type === "human" || msg.role === "user") ? "student" : "disha",
        content: typeof msg.content === "string" ? msg.content : JSON.stringify(msg.content),
      }));
      setIntakeTranscript(history);
      setTranscriptOpen(true);
    } catch {
      setTranscriptOpen(false);
    } finally {
      setTranscriptLoading(false);
    }
  }

  useEffect(() => { load(); }, [studentId]); // eslint-disable-line react-hooks/exhaustive-deps

  const topRiasec = profile
    ? Object.entries(profile.riasec_scores).sort(([, a], [, b]) => b - a).slice(0, 3).map(([k]) => k.toUpperCase()).join("")
    : null;

  const stage = student?.profile_stage ?? "";
  const canBuild =
    stage === "intake_complete" ||
    stage === "profiled" ||
    stage === "needs_retake" ||
    stage === "recommended" ||
    stage === "report_sent" ||
    (recs.length > 0);

  const moreRecsRequested = !!(student?.psych_scores?.more_recs_requested);
  const DEFAULT_LIMIT = 3;

  // Recs that are hidden from the student (rank > default limit and not yet approved)
  const hiddenRecs = recs.filter((r) => r.rank > DEFAULT_LIMIT && !approved.has(r.id));
  const hiddenCount = hiddenRecs.length;
  const hiddenRanks = hiddenRecs.map((r) => `#${r.rank} ${r.career_cluster}`);
  const alreadyUnlocked = recs.filter((r) => r.rank > DEFAULT_LIMIT && approved.has(r.id));

  return (
    <>
      {building && <BuildProgressOverlay studentName={student?.name ?? "Student"} />}

      <main className="mx-auto max-w-5xl px-6 py-10">
        <button
          onClick={() => router.push("/")}
          className="mb-6 flex items-center gap-2 text-sm text-text-primary/60 transition hover:text-text-primary"
        >
          <ArrowLeft className="h-4 w-4" /> Back to queue
        </button>

        <header className="rounded-[2rem] border border-primary/10 bg-white/75 p-8 shadow-[0_24px_70px_rgba(90,52,28,0.08)] backdrop-blur">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
            <div>
              <p className="text-sm font-semibold uppercase tracking-[0.28em] text-primary-dark/70">Student review</p>
              <h1 className="font-display mt-3 text-4xl text-text-primary">
                {loading ? "…" : student?.name}
              </h1>
              {student && (
                <p className="mt-2 text-sm text-text-primary/60">
                  Class {student.class_grade} · {student.board} · {student.stream ?? "Stream TBD"} · Stage:{" "}
                  <span className="font-medium capitalize">{stage.replace(/_/g, " ")}</span>
                </p>
              )}
            </div>
            <div className="flex flex-col items-start gap-2 lg:items-end">
              {buildSuccess && (
                <p className="flex items-center gap-1.5 text-sm font-medium text-emerald-600">
                  <CheckCircle2 className="h-4 w-4" /> Profile built successfully
                </p>
              )}
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={loadTranscript}
                  disabled={transcriptLoading}
                  className="inline-flex items-center gap-2 rounded-full border border-primary/20 bg-white px-4 py-2.5 text-sm text-text-primary/70 transition hover:border-primary/50 hover:text-primary disabled:opacity-50"
                >
                  {transcriptLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <MessageSquare className="h-4 w-4" />}
                  Intake transcript
                </button>
                {canBuild && (
                  <button
                    onClick={buildProfile}
                    disabled={building}
                    className="inline-flex items-center gap-2 rounded-full border border-primary bg-white px-5 py-3 text-sm font-semibold text-primary shadow-sm transition hover:bg-primary hover:text-white disabled:opacity-50"
                  >
                    {building ? (
                      <><Loader2 className="h-4 w-4 animate-spin" /> Running AI pipeline…</>
                    ) : recs.length > 0 ? (
                      <><RefreshCw className="h-4 w-4" /> Rebuild profile</>
                    ) : (
                      "Build profile & recommendations"
                    )}
                  </button>
                )}
              </div>
            </div>
          </div>
        </header>

        {error && <p className="mt-4 rounded-xl bg-red-50 px-6 py-4 text-sm text-red-700">{error}</p>}

        {/* Intake transcript panel */}
        {transcriptOpen && intakeTranscript && (
          <div className="mt-4 rounded-[2rem] border border-primary/10 bg-white/80 shadow-[0_12px_30px_rgba(90,52,28,0.06)]">
            <button
              onClick={() => setTranscriptOpen(false)}
              className="flex w-full items-center justify-between px-6 py-4"
            >
              <div className="flex items-center gap-2">
                <MessageSquare className="h-4 w-4 text-primary" />
                <span className="text-sm font-semibold text-text-primary">
                  Intake conversation ({intakeTranscript.length} messages)
                </span>
              </div>
              <ChevronUp className="h-4 w-4 text-text-primary/40" />
            </button>
            <div className="max-h-96 overflow-y-auto border-t border-primary/10 px-6 py-4 space-y-3">
              {intakeTranscript.map((msg, i) => (
                <div key={i} className={`flex gap-3 ${msg.role === "student" ? "justify-end" : "justify-start"}`}>
                  <div className={`max-w-[80%] rounded-2xl px-4 py-2.5 text-sm leading-6 ${
                    msg.role === "student"
                      ? "bg-primary/10 text-text-primary"
                      : "border border-primary/10 bg-[#fffaf5] text-text-primary/80"
                  }`}>
                    <span className="mb-1 block text-xs font-semibold text-text-primary/40">
                      {msg.role === "student" ? "Student" : "Disha"}
                    </span>
                    {msg.content}
                  </div>
                </div>
              ))}
              {intakeTranscript.length === 0 && (
                <p className="text-sm text-text-primary/50">No messages found in this session.</p>
              )}
            </div>
          </div>
        )}

        {/* Report already sent — informational banner */}
        {stage === "report_sent" && (
          <div className="mt-4 flex items-center gap-3 rounded-[1.5rem] border border-emerald-200 bg-emerald-50 px-5 py-4">
            <FileCheck2 className="h-5 w-5 shrink-0 text-emerald-600" />
            <p className="text-sm text-emerald-800">
              The career report has been sent to{" "}
              <strong>{student?.name ?? "this student"}</strong>.
              You can still view their profile, edit counselor notes, approve additional recommendations, or rebuild the profile at any time.
            </p>
          </div>
        )}

        {/* Student requested more recommendations banner */}
        {moreRecsRequested && (
          <div className="mt-4 flex items-start gap-3 rounded-[1.5rem] border border-blue-200 bg-blue-50 p-5">
            <Bell className="mt-0.5 h-5 w-5 shrink-0 text-blue-600" />
            <div className="space-y-1">
              <p className="font-semibold text-blue-800">
                {student?.name ?? "This student"} has requested additional recommendations
              </p>
              {hiddenCount > 0 ? (
                <p className="text-sm text-blue-700">
                  They have seen their top {DEFAULT_LIMIT} recommendations and would like more.{" "}
                  <strong>{hiddenCount} recommendation{hiddenCount !== 1 ? "s are" : " is"} currently hidden</strong>:{" "}
                  {hiddenRanks.join(", ")}.{" "}
                  Approve {hiddenCount === 1 ? "it" : "any of them"} below to make {hiddenCount === 1 ? "it" : "them"} visible to {student?.name ?? "the student"} instantly.
                </p>
              ) : alreadyUnlocked.length > 0 ? (
                <p className="text-sm text-blue-700">
                  You have already shared {alreadyUnlocked.length} extra recommendation{alreadyUnlocked.length !== 1 ? "s" : ""}{" "}
                  ({alreadyUnlocked.map((r) => `#${r.rank} ${r.career_cluster}`).join(", ")}) with {student?.name ?? "the student"}.
                  All available recommendations are now visible to them.
                </p>
              ) : (
                <p className="text-sm text-blue-700">
                  They have seen their top {DEFAULT_LIMIT} recommendations and would like more options.
                  Build a new profile to generate additional recommendations, then approve them below.
                </p>
              )}
            </div>
          </div>
        )}

        {/* Needs retake banner */}
        {stage === "needs_retake" && (
          <div className="mt-4 flex items-start gap-3 rounded-[1.5rem] border border-orange-200 bg-orange-50 p-5">
            <RefreshCw className="mt-0.5 h-5 w-5 shrink-0 text-orange-600" />
            <div>
              <p className="font-semibold text-orange-800">Profile confidence below 80% — retake required</p>
              <p className="mt-1 text-sm text-orange-700">
                The student has been asked to redo their intake and psychometric quiz.
                Once they complete those, use <strong>Rebuild profile</strong> to generate better recommendations.
              </p>
            </div>
          </div>
        )}

        {loading ? (
          <div className="mt-8 rounded-[2rem] border border-primary/10 bg-white/80 py-16 text-center text-sm text-text-primary/50">
            Loading student data…
          </div>
        ) : (
          <div className="mt-8 space-y-6">
            {profile && (
              <div className="rounded-[2rem] border border-primary/10 bg-white/80 p-6 shadow-[0_20px_50px_rgba(90,52,28,0.06)]">
                <p className="text-xs font-semibold uppercase tracking-[0.24em] text-primary-dark/70">Profile summary</p>
                <div className="mt-4 flex flex-wrap items-center gap-6">
                  {topRiasec && (
                    <div>
                      <p className="text-xs text-text-primary/50">RIASEC code</p>
                      <p className="text-3xl font-bold text-primary">{topRiasec}</p>
                    </div>
                  )}
                  <div>
                    <p className="text-xs text-text-primary/50">Profile confidence</p>
                    <p className={`text-xl font-semibold ${profile.confidence_score < 0.8 ? "text-orange-600" : "text-text-primary"}`}>
                      {(profile.confidence_score * 100).toFixed(0)}%
                      {profile.confidence_score < 0.8 && (
                        <span className="ml-2 text-xs font-normal text-orange-500">(below 80% threshold)</span>
                      )}
                    </p>
                  </div>
                  {profile.gaps_flagged.length > 0 && (
                    <div>
                      <p className="text-xs text-text-primary/50">Data gaps</p>
                      <div className="mt-1 flex flex-wrap gap-1">
                        {profile.gaps_flagged.map((g) => (
                          <span key={g} className="rounded-full bg-amber-50 px-2 py-0.5 text-xs text-amber-700">
                            {g.replace(/_/g, " ")}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Intake incomplete warning */}
            {!["intake_complete", "recommended", "report_sent", "needs_retake"].includes(stage) && (
              <div className="rounded-[2rem] border border-amber-200 bg-amber-50 p-6">
                <p className="text-sm font-semibold text-amber-800">Student has not completed intake</p>
                <p className="mt-1 text-sm text-amber-700">
                  Ask the student to complete the Disha intake conversation at{" "}
                  <span className="font-mono">http://localhost:3010/intake</span>. Once done, the "Build profile" button will appear here.
                </p>
              </div>
            )}

            {recs.length === 0 ? (
              <div className="rounded-[2rem] border border-primary/10 bg-white/80 p-10 text-center text-sm text-text-primary/50">
                {stage === "intake_complete"
                  ? 'No recommendations yet. Click "Build profile & recommendations" above.'
                  : stage === "intake_partial"
                  ? "Student has not completed intake yet."
                  : "Student has not started intake yet."}
              </div>
            ) : (
              <div className="space-y-5">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-semibold uppercase tracking-[0.24em] text-primary-dark/70">
                    Recommendations — review &amp; approve
                  </p>
                  <p className="text-xs text-text-primary/50">
                    Student sees top {DEFAULT_LIMIT} + any you approve beyond that
                  </p>
                </div>

                {recs.map((rec) => {
                  const isApproved = approved.has(rec.id);
                  const isExtra = rec.rank > DEFAULT_LIMIT;
                  return (
                    <article
                      key={rec.id}
                      className={`rounded-[1.75rem] border bg-white/80 p-6 shadow-[0_20px_50px_rgba(90,52,28,0.06)] ${
                        isExtra && !isApproved
                          ? "border-blue-200 ring-1 ring-blue-100"
                          : "border-primary/10"
                      }`}
                    >
                      {isExtra && !isApproved && (
                        <div className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700">
                          <Bell className="h-3 w-3" />
                          Hidden from student — approve to share
                        </div>
                      )}
                      {isExtra && isApproved && (
                        <div className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
                          <Check className="h-3 w-3" />
                          Approved &amp; visible to student
                        </div>
                      )}

                      <div className="flex flex-col gap-4">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="flex flex-wrap items-center gap-3">
                            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-primary/10 text-xs font-bold text-primary">
                              #{rec.rank}
                            </span>
                            <h3 className="text-xl font-semibold text-text-primary">{rec.career_cluster}</h3>
                            {isApproved && (
                              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                                <Check className="h-3 w-3" /> Approved
                              </span>
                            )}
                            <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                              rec.confidence_band === "high" ? "bg-emerald-50 text-emerald-700" :
                              rec.confidence_band === "medium" ? "bg-amber-50 text-amber-700" :
                              "bg-red-50 text-red-700"
                            }`}>{rec.confidence_band}</span>
                          </div>
                          <div className="rounded-[1.25rem] border border-primary/10 bg-[#fffaf5] px-5 py-3 text-center">
                            <p className="text-xs text-text-primary/60">Path score</p>
                            <p className="text-2xl font-bold text-primary">{(rec.path_score * 100).toFixed(0)}%</p>
                          </div>
                        </div>

                        <div className="flex flex-wrap gap-3 text-sm">
                          {[
                            { icon: TrendingUp, label: `Aptitude ${(rec.score_a * 100).toFixed(0)}%` },
                            { icon: Award, label: `Interest ${(rec.score_b * 100).toFixed(0)}%` },
                            { icon: BookOpen, label: `Context ${(rec.score_c * 100).toFixed(0)}%` },
                          ].map(({ icon: Icon, label }) => (
                            <span key={label} className="inline-flex items-center gap-1.5 rounded-full bg-bg-warm px-3 py-1.5 text-text-primary/70">
                              <Icon className="h-3.5 w-3.5 text-primary-dark" /> {label}
                            </span>
                          ))}
                        </div>

                        {rec.explanation_contextual && (
                          <p className="text-sm leading-7 text-text-primary/70">{rec.explanation_contextual}</p>
                        )}

                        {/* Rule trace — collapsible */}
                        {rec.explanation_rule_trace && (
                          <div className="rounded-xl border border-primary/10 bg-bg-warm">
                            <button
                              onClick={() => setExpandedTrace((prev) => {
                                const next = new Set(prev);
                                next.has(rec.id) ? next.delete(rec.id) : next.add(rec.id);
                                return next;
                              })}
                              className="flex w-full items-center justify-between px-4 py-2.5 text-xs font-semibold text-text-primary/60 transition hover:text-primary"
                            >
                              <span>AI reasoning (ontology rule trace)</span>
                              {expandedTrace.has(rec.id) ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                            </button>
                            {expandedTrace.has(rec.id) && (
                              <div className="border-t border-primary/10 px-4 pb-3 pt-2">
                                {typeof rec.explanation_rule_trace.trace_text === "string" ? (
                                  <pre className="whitespace-pre-wrap font-mono text-xs leading-5 text-text-primary/70">
                                    {rec.explanation_rule_trace.trace_text}
                                  </pre>
                                ) : (
                                  <pre className="whitespace-pre-wrap font-mono text-xs leading-5 text-text-primary/70">
                                    {JSON.stringify(rec.explanation_rule_trace, null, 2)}
                                  </pre>
                                )}
                              </div>
                            )}
                          </div>
                        )}

                        {rec.sample_roles.length > 0 && (
                          <div className="flex flex-wrap gap-2">
                            {rec.sample_roles.map((role) => (
                              <span key={role} className="rounded-full border border-primary/10 px-3 py-1 text-xs text-text-primary/60">
                                {role}
                              </span>
                            ))}
                          </div>
                        )}

                        {rec.entry_paths.length > 0 && (
                          <div className="flex flex-wrap gap-2">
                            {rec.entry_paths.map((path) => (
                              <span key={path} className="rounded-full bg-primary/5 px-3 py-1 text-xs font-medium text-primary-dark">
                                {path}
                              </span>
                            ))}
                          </div>
                        )}

                        <div className="border-t border-primary/10 pt-4">
                          <label className="mb-2 block text-xs font-semibold text-text-primary/70">
                            Counselor notes (optional — shown to student)
                          </label>
                          <div className="flex gap-3">
                            <textarea
                              rows={2}
                              value={notes[rec.id] ?? ""}
                              onChange={(e) => setNotes((n) => ({ ...n, [rec.id]: e.target.value }))}
                              placeholder="Add your observations or guidance notes…"
                              className="flex-1 resize-none rounded-xl border border-primary/15 bg-bg-warm px-4 py-2.5 text-sm text-text-primary outline-none focus:border-primary"
                            />
                            <button
                              onClick={() => approveRec(rec.id)}
                              disabled={approving === rec.id || isApproved}
                              className={`self-end rounded-full px-5 py-2.5 text-sm font-semibold transition ${
                                isApproved
                                  ? "bg-emerald-100 text-emerald-700 cursor-default"
                                  : isExtra
                                  ? "bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50"
                                  : "bg-primary text-white hover:bg-primary-dark disabled:opacity-50"
                              }`}
                            >
                              {approving === rec.id ? (
                                <span className="flex items-center gap-1.5"><Loader2 className="h-3.5 w-3.5 animate-spin" /> Approving…</span>
                              ) : isApproved ? "✓ Approved" : isExtra ? "Approve & share" : "Approve"}
                            </button>
                          </div>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </main>
    </>
  );
}
