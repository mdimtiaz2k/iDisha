"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Award, BookOpen, CheckCircle2, ChevronRight, Clock3,
  Download, LogOut, MessageSquare, RefreshCw, Send, Sparkles, TrendingUp, X
} from "lucide-react";
import Link from "next/link";
import api from "@/lib/api";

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
  explanation_contextual: string | null;
}

interface StreamRecommendation {
  stream: string;
  value: string;
  score: number;
  rationale: string;
  sample_paths: string[];
}

interface Profile {
  id: string;
  riasec_scores: Record<string, number>;
  profile_vector: Record<string, unknown>;
  confidence_score: number;
  gaps_flagged: string[];
}

const BAND_STYLES: Record<string, string> = {
  high: "bg-emerald-50 text-emerald-700",
  medium: "bg-amber-50 text-amber-700",
  watch: "bg-orange-50 text-orange-700",
  low: "bg-red-50 text-red-700",
};

const RIASEC_LABELS: Record<string, string> = {
  R: "Realistic", I: "Investigative", A: "Artistic",
  S: "Social", E: "Enterprising", C: "Conventional",
};

export default function ProfilePage() {
  const router = useRouter();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [recs, setRecs] = useState<Recommendation[]>([]);
  const [studentId, setStudentId] = useState<string | null>(null);
  const [profileStage, setProfileStage] = useState<string | null>(null);
  const [studentName, setStudentName] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [ratings, setRatings] = useState<Record<string, number>>({});
  const [downloading, setDownloading] = useState(false);
  const [requestingMore, setRequestingMore] = useState(false);
  const [moreRequested, setMoreRequested] = useState(false);
  const [totalRecs, setTotalRecs] = useState<number | null>(null);

  // A18 — post-result chat
  const [chatOpen, setChatOpen] = useState(false);
  const [chatMessages, setChatMessages] = useState<{ role: "user" | "assistant"; content: string }[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatSending, setChatSending] = useState(false);
  const chatEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const token = localStorage.getItem("idisha_token");
    if (!token) { router.push("/login"); return; }

    (async () => {
      try {
        const { data: me } = await api.get("/api/v1/auth/me");
        const sid = me.student_id;
        setStudentId(sid);
        setStudentName(me.name ?? null);
        setProfileStage(me.profile_stage ?? (sid ? null : "no_student"));

        if (!sid) {
          setLoading(false);
          return;
        }

        const [profRes, recRes, totalRes] = await Promise.allSettled([
          api.get(`/api/v1/profile/${sid}`),
          api.get(`/api/v1/recommend/${sid}`),
          api.get(`/api/v1/recommend/${sid}/total`),
        ]);

        if (profRes.status === "fulfilled") setProfile(profRes.value.data);
        if (recRes.status === "fulfilled") setRecs(recRes.value.data ?? []);
        if (totalRes.status === "fulfilled") setTotalRecs(totalRes.value.data?.total ?? null);
      } catch (err: unknown) {
        const status = (err as { response?: { status?: number } })?.response?.status;
        if (status === 401) { router.push("/login"); return; }
        setError("Failed to load profile.");
      } finally {
        setLoading(false);
      }
    })();
  }, [router]);

  function signOut() {
    localStorage.clear();
    router.push("/login");
  }

  async function downloadReport() {
    if (!studentId) return;
    setDownloading(true);
    try {
      const token = localStorage.getItem("idisha_token");
      const res = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/api/v1/report/${studentId}/download`,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      if (!res.ok) throw new Error("Report not ready");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `idisha_report_${studentId.slice(0, 8)}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setError("Report not ready yet. Ask your counselor to approve recommendations first.");
    } finally {
      setDownloading(false);
    }
  }

  async function requestMoreRecs() {
    if (!studentId) return;
    setRequestingMore(true);
    try {
      await api.post(`/api/v1/recommend/${studentId}/request-more`);
      setMoreRequested(true);
    } catch {
      setError("Could not send request. Please try again or contact your counselor directly.");
    } finally {
      setRequestingMore(false);
    }
  }

  async function rateRecommendation(recId: string, rating: number) {
    if (!studentId) return;
    setRatings((r) => ({ ...r, [recId]: rating }));
    try {
      await api.post(`/api/v1/recommend/${studentId}/${recId}/rate`, { rating });
    } catch {
      // Rating silently fails — optimistic update stays
    }
  }

  async function sendChatMessage() {
    if (!studentId || !chatInput.trim() || chatSending) return;
    const userMsg = chatInput.trim();
    setChatInput("");
    const updatedHistory = [...chatMessages, { role: "user" as const, content: userMsg }];
    setChatMessages(updatedHistory);
    setChatSending(true);
    try {
      const { data } = await api.post(`/api/v1/chat/${studentId}`, {
        message: userMsg,
        history: chatMessages,
        language: "en",
      });
      setChatMessages([...updatedHistory, { role: "assistant", content: data.reply }]);
    } catch {
      setChatMessages([...updatedHistory, { role: "assistant", content: "Sorry, I couldn't respond right now. Please try again." }]);
    } finally {
      setChatSending(false);
    }
  }

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatMessages]);

  const topRiasec = profile
    ? Object.entries(profile.riasec_scores)
        .sort(([, a], [, b]) => b - a)
        .slice(0, 3)
        .map(([k]) => k.toUpperCase())
        .join("")
    : null;

  const approvedRecs = recs.filter((r) => r.counselor_approved);
  const reportReady = approvedRecs.length > 0;

  const streamRecs = profile?.profile_vector?.stream_recommendation as StreamRecommendation[] | null;
  const classGrade = profile?.profile_vector?.class_grade as string | null;
  const gradeNum = classGrade ? parseInt(classGrade.replace(/\D/g, ""), 10) : null;
  const isLowerGrade = gradeNum !== null && gradeNum >= 8 && gradeNum <= 10;

  const needsRetake = profileStage === "needs_retake";

  return (
    <main className="mx-auto max-w-5xl px-6 py-10">
      <header className="flex flex-col gap-6 rounded-[2rem] border border-primary/10 bg-white/75 p-8 shadow-[0_24px_70px_rgba(90,52,28,0.08)] backdrop-blur lg:flex-row lg:items-start lg:justify-between">
        <div>
          <p className="text-sm font-semibold uppercase tracking-[0.28em] text-primary-dark/70">Career profile</p>
          <h1 className="font-display mt-3 text-5xl text-text-primary">
            {studentName ? `Hi, ${studentName.split(" ")[0]}` : "My Guidance"}
          </h1>
          {studentName && (
            <p className="mt-1 text-sm text-text-primary/50">{studentName}</p>
          )}
          <p className="mt-4 max-w-2xl text-base leading-8 text-text-primary/70">
            Your AI-generated career guidance and personalised recommendations.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {(!profileStage || ["invited", "consented", "intake_partial"].includes(profileStage)) && (
            <Link
              href="/intake"
              className="flex items-center gap-2 rounded-xl border border-primary/20 px-4 py-2 text-sm text-text-primary/70 transition hover:border-primary hover:text-primary"
            >
              <MessageSquare className="h-4 w-4" />
              {profileStage === "intake_partial" ? "Continue intake" : "Start intake"}
            </Link>
          )}
          {reportReady && (
            <button
              onClick={downloadReport}
              disabled={downloading}
              className="flex items-center gap-2 rounded-xl border border-primary/20 px-4 py-2 text-sm text-text-primary/70 transition hover:border-primary hover:text-primary disabled:opacity-50"
            >
              <Download className="h-4 w-4" /> {downloading ? "Preparing…" : "Download report"}
            </button>
          )}
          {recs.length > 0 && (
            <>
              <Link
                href="/survey?type=post"
                className="flex items-center gap-2 rounded-xl border border-primary/20 px-4 py-2 text-sm text-text-primary/70 transition hover:border-primary hover:text-primary"
              >
                <Sparkles className="h-4 w-4" /> Take post-survey
              </Link>
              <button
                onClick={() => setChatOpen(true)}
                className="flex items-center gap-2 rounded-xl border border-primary/20 bg-primary px-4 py-2 text-sm font-semibold text-white transition hover:bg-primary-dark"
              >
                <MessageSquare className="h-4 w-4" /> Ask Disha
              </button>
            </>
          )}
          <button
            onClick={signOut}
            className="flex items-center gap-2 rounded-xl border border-primary/20 px-4 py-2 text-sm text-text-primary/70 transition hover:border-red-300 hover:text-red-600"
          >
            <LogOut className="h-4 w-4" /> Sign out
          </button>
        </div>
      </header>

      {error && <p className="mt-4 rounded-xl bg-red-50 px-6 py-4 text-sm text-red-700">{error}</p>}

      {/* Retake banner */}
      {needsRetake && (
        <div className="mt-4 rounded-[1.5rem] border border-orange-200 bg-orange-50 p-5">
          <div className="flex items-start gap-3">
            <RefreshCw className="mt-0.5 h-5 w-5 shrink-0 text-orange-600" />
            <div>
              <p className="font-semibold text-orange-800">More information needed for a better match</p>
              <p className="mt-1 text-sm text-orange-700">
                Your profile confidence is below 80%, which means the recommendations may not be accurate enough yet.
                Please retake the psychometric quiz and redo the intake conversation so Disha can better understand your interests.
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                <Link
                  href="/quiz"
                  className="inline-flex items-center gap-1.5 rounded-full bg-orange-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-orange-700"
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Retake quiz
                </Link>
                <Link
                  href="/intake"
                  className="inline-flex items-center gap-1.5 rounded-full border border-orange-300 bg-white px-4 py-2 text-sm font-semibold text-orange-700 transition hover:bg-orange-50"
                >
                  <MessageSquare className="h-3.5 w-3.5" /> Redo intake conversation
                </Link>
              </div>
            </div>
          </div>
        </div>
      )}

      {!loading && (profileStage === "profiled" || profileStage === "recommended") && !reportReady && (
        <div className="mt-4 flex items-center gap-3 rounded-xl border border-amber-200 bg-amber-50 px-5 py-3.5 text-sm text-amber-800">
          <Clock3 className="h-4 w-4 shrink-0" />
          <span>Your career profile is ready. Waiting for your counselor to review and approve your recommendations.</span>
        </div>
      )}

      {loading ? (
        <div className="mt-8 rounded-[2rem] border border-primary/10 bg-white/80 py-16 text-center text-sm text-text-primary/50">
          Loading your profile…
        </div>
      ) : needsRetake ? null : recs.length === 0 ? (
        <div className="mt-8 rounded-[2rem] border border-primary/10 bg-white/80 p-10 text-center">
          <Sparkles className="mx-auto h-8 w-8 text-primary/40" />
          <p className="mt-4 text-base font-medium text-text-primary">
            {profileStage === "no_student"
              ? "Start your intake to get career recommendations"
              : profileStage === "intake_complete"
              ? "Your counselor is building your profile"
              : profileStage === "profiled"
              ? "Your profile is ready — awaiting counselor review"
              : "Your recommendations are being prepared"}
          </p>
          <p className="mt-2 text-sm text-text-primary/60">
            {profileStage === "no_student"
              ? "Complete the guided conversation with Disha and a counselor will generate your recommendations."
              : "Once your counselor reviews and approves your profile, your career recommendations will appear here."}
          </p>
          <Link
            href="/intake"
            className="mt-5 inline-flex items-center gap-2 rounded-full bg-primary px-6 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-dark"
          >
            {profileStage === "no_student" ? "Start intake conversation" : "Continue intake"} <ChevronRight className="h-4 w-4" />
          </Link>
        </div>
      ) : (
        <div className="mt-8 space-y-5">
          {/* RIASEC card */}
          {topRiasec && (
            <div className="rounded-[2rem] border border-primary/10 bg-white/80 p-6 shadow-[0_20px_50px_rgba(90,52,28,0.06)]">
              <p className="text-xs font-semibold uppercase tracking-[0.24em] text-primary-dark/70">Your Holland RIASEC profile</p>
              <div className="mt-4 flex flex-wrap items-center gap-5">
                <span className="text-6xl font-bold tracking-widest text-primary">{topRiasec}</span>
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {Object.entries(profile!.riasec_scores)
                    .sort(([, a], [, b]) => b - a)
                    .map(([key, score]) => (
                      <div key={key} className="flex items-center gap-2 rounded-full bg-bg-warm px-3 py-1.5">
                        <span className="text-xs font-bold text-primary-dark">{key}</span>
                        <span className="text-xs text-text-primary/60">{RIASEC_LABELS[key]}</span>
                        <span className="ml-auto text-xs font-semibold text-primary-dark">{(score * 100).toFixed(0)}%</span>
                      </div>
                    ))}
                </div>
              </div>
              <div className="mt-4 flex flex-wrap items-center gap-4 text-xs text-text-primary/50">
                <span>Profile confidence: <strong className="text-text-primary/70">{((profile!.confidence_score ?? 0) * 100).toFixed(0)}%</strong></span>
                {!reportReady && (
                  <span className="flex items-center gap-1.5 rounded-full bg-amber-50 px-3 py-1 text-amber-700">
                    <Clock3 className="h-3.5 w-3.5" /> Awaiting counselor approval
                  </span>
                )}
                {reportReady && (
                  <span className="flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-emerald-700">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Counselor approved
                  </span>
                )}
              </div>
            </div>
          )}

          {/* Stream recommendation card — only for grades 8-10 */}
          {isLowerGrade && streamRecs && streamRecs.length > 0 && (
            <div className="rounded-[2rem] border border-indigo-100 bg-indigo-50/60 p-6 shadow-[0_20px_50px_rgba(90,52,28,0.04)]">
              <p className="text-xs font-semibold uppercase tracking-[0.24em] text-indigo-700">
                Recommended stream for Class 11
              </p>
              <p className="mt-1 text-sm text-indigo-600/80">
                Based on your interests, aptitude, and academic performance, here is how each stream fits you:
              </p>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                {streamRecs.map((sr, idx) => (
                  <div
                    key={sr.value}
                    className={`rounded-2xl border p-4 ${
                      idx === 0
                        ? "border-indigo-300 bg-white shadow-sm"
                        : "border-indigo-100 bg-white/70"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className={`font-semibold ${idx === 0 ? "text-indigo-700" : "text-text-primary/70"}`}>
                        {idx === 0 && <span className="mr-1.5 rounded-full bg-indigo-100 px-2 py-0.5 text-xs text-indigo-700">Best fit</span>}
                        {sr.stream}
                      </span>
                      <span className="text-sm font-bold text-indigo-600">{(sr.score * 100).toFixed(0)}%</span>
                    </div>
                    <p className="mt-1.5 text-xs text-text-primary/60">{sr.rationale}</p>
                    <div className="mt-2 flex flex-wrap gap-1">
                      {sr.sample_paths.map((p) => (
                        <span key={p} className="rounded-full border border-indigo-100 bg-indigo-50 px-2 py-0.5 text-xs text-indigo-700">
                          {p}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Recommendation cards (top 3) */}
          {recs.map((rec) => (
            <article key={rec.id} className="rounded-[1.75rem] border border-primary/10 bg-white/80 p-6 shadow-[0_20px_50px_rgba(90,52,28,0.06)]">
              <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
                <div className="flex-1 space-y-4">
                  {/* Title row */}
                  <div className="flex flex-wrap items-center gap-3">
                    <span className="flex h-8 w-8 items-center justify-center rounded-full bg-primary/10 text-xs font-bold text-primary">
                      #{rec.rank}
                    </span>
                    <h2 className="text-2xl font-semibold text-text-primary">{rec.career_cluster}</h2>
                    {rec.counselor_approved ? (
                      <span className="flex items-center gap-1.5 rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                        <CheckCircle2 className="h-3.5 w-3.5" /> Approved
                      </span>
                    ) : (
                      <span className="flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-600">
                        <Clock3 className="h-3.5 w-3.5" /> Pending review
                      </span>
                    )}
                    <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${BAND_STYLES[rec.confidence_band] ?? "bg-gray-50 text-gray-600"}`}>
                      {rec.confidence_band} fit
                    </span>
                  </div>

                  {/* Score pills */}
                  <div className="flex flex-wrap gap-2 text-sm">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-bg-warm px-3 py-1.5 text-text-primary/70">
                      <TrendingUp className="h-3.5 w-3.5 text-primary-dark" />
                      Overall: {(rec.path_score * 100).toFixed(0)}%
                    </span>
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-bg-warm px-3 py-1.5 text-text-primary/70">
                      <Award className="h-3.5 w-3.5 text-primary-dark" />
                      Aptitude: {(rec.score_a * 100).toFixed(0)}%
                    </span>
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-bg-warm px-3 py-1.5 text-text-primary/70">
                      <BookOpen className="h-3.5 w-3.5 text-primary-dark" />
                      Interest fit: {(rec.score_b * 100).toFixed(0)}%
                    </span>
                  </div>

                  {/* AI explanation */}
                  {rec.explanation_contextual && (
                    <p className="text-sm leading-7 text-text-primary/70">{rec.explanation_contextual}</p>
                  )}

                  {/* Counselor note */}
                  {rec.counselor_notes && (
                    <div className="rounded-xl border border-primary/10 bg-[#fffaf5] px-4 py-3 text-sm text-text-primary/70">
                      <span className="font-semibold text-primary-dark">Counselor note: </span>
                      {rec.counselor_notes}
                    </div>
                  )}

                  {/* Sample roles */}
                  {rec.sample_roles.length > 0 && (
                    <div>
                      <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-text-primary/50">Sample roles</p>
                      <div className="flex flex-wrap gap-2">
                        {rec.sample_roles.map((role) => (
                          <span key={role} className="rounded-full border border-primary/10 px-3 py-1 text-xs text-text-primary/60">
                            {role}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Entry paths */}
                  {rec.entry_paths.length > 0 && (
                    <div>
                      <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-text-primary/50">How to get there</p>
                      <ul className="space-y-1.5">
                        {rec.entry_paths.map((path) => (
                          <li key={path} className="flex items-start gap-2 text-sm text-text-primary/70">
                            <ChevronRight className="mt-0.5 h-4 w-4 shrink-0 text-primary-dark/50" />
                            {path}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {/* Star rating */}
                  <div className="border-t border-primary/10 pt-3">
                    <p className="mb-2 text-xs text-text-primary/50">Was this recommendation helpful?</p>
                    <div className="flex gap-1">
                      {[1, 2, 3, 4, 5].map((star) => (
                        <button
                          key={star}
                          onClick={() => rateRecommendation(rec.id, star)}
                          className={`text-xl transition hover:scale-110 ${
                            (ratings[rec.id] ?? 0) >= star ? "text-amber-400" : "text-text-primary/20"
                          }`}
                          aria-label={`Rate ${star} stars`}
                        >
                          ★
                        </button>
                      ))}
                      {ratings[rec.id] && (
                        <span className="ml-2 self-center text-xs text-text-primary/50">
                          {ratings[rec.id] >= 4 ? "Great match!" : ratings[rec.id] >= 3 ? "Somewhat helpful" : "Needs improvement"}
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                {/* Path score box */}
                <div className="shrink-0 text-center lg:text-right">
                  <div className="inline-block rounded-[1.25rem] border border-primary/10 bg-[#fffaf5] px-6 py-4">
                    <p className="text-xs text-text-primary/60">Path score</p>
                    <p className="mt-1 text-3xl font-bold text-primary">
                      {(rec.path_score * 100).toFixed(0)}
                      <span className="text-base font-normal text-text-primary/40">%</span>
                    </p>
                  </div>
                </div>
              </div>
            </article>
          ))}

          {/* Dynamic "request more" footer */}
          {!needsRetake && recs.length > 0 && (() => {
            const hiddenCount = totalRecs !== null ? totalRecs - recs.length : null;
            const hasMore = hiddenCount !== null && hiddenCount > 0;

            if (moreRequested) {
              return (
                <div className="rounded-[1.75rem] border border-dashed border-emerald-200 bg-white/60 p-6 text-center">
                  <div className="flex flex-col items-center gap-2">
                    <CheckCircle2 className="h-6 w-6 text-emerald-500" />
                    <p className="text-sm font-medium text-text-primary">Request sent to your counselor!</p>
                    <p className="text-xs text-text-primary/60">
                      They will review your profile and share {hiddenCount !== null ? `${hiddenCount} more` : "additional"} recommendation{hiddenCount !== 1 ? "s" : ""}.
                    </p>
                  </div>
                </div>
              );
            }

            if (hasMore) {
              return (
                <div className="rounded-[1.75rem] border border-dashed border-primary/20 bg-white/60 p-6 text-center">
                  <p className="text-sm text-text-primary/60">
                    Showing <strong>{recs.length}</strong> of <strong>{totalRecs}</strong> recommendations.
                    {" "}Your counselor can share {hiddenCount} more option{hiddenCount !== 1 ? "s" : ""} with you.
                  </p>
                  <button
                    onClick={requestMoreRecs}
                    disabled={requestingMore}
                    className="mt-3 inline-flex items-center gap-2 rounded-full border border-primary/20 px-5 py-2 text-sm font-medium text-primary transition hover:border-primary hover:bg-primary/5 disabled:opacity-50"
                  >
                    <MessageSquare className="h-4 w-4" />
                    {requestingMore ? "Sending request…" : `Ask counselor for ${hiddenCount} more recommendation${hiddenCount !== 1 ? "s" : ""}`}
                  </button>
                </div>
              );
            }

            // All available recs are already visible — no prompt needed
            return null;
          })()}
        </div>
      )}
      {/* A18 — Ask Disha Chat Drawer */}
      {chatOpen && (
        <div className="fixed inset-0 z-50 flex items-end justify-end p-4 sm:items-center sm:justify-end">
          <div className="absolute inset-0 bg-black/30 backdrop-blur-sm" onClick={() => setChatOpen(false)} />
          <div className="relative flex h-[85vh] w-full max-w-md flex-col rounded-[2rem] border border-primary/10 bg-white shadow-[0_32px_80px_rgba(90,52,28,0.18)]">
            {/* Header */}
            <div className="flex items-center justify-between rounded-t-[2rem] bg-primary px-6 py-4">
              <div className="flex items-center gap-3">
                <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-white/20 text-base font-bold text-white">दि</div>
                <div>
                  <p className="text-sm font-semibold text-white">Ask Disha</p>
                  <p className="text-xs text-white/70">Your AI career counselor</p>
                </div>
              </div>
              <button onClick={() => setChatOpen(false)} className="rounded-full p-1.5 text-white/70 transition hover:bg-white/10 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* Messages */}
            <div className="flex-1 overflow-y-auto px-4 py-4 space-y-3">
              {chatMessages.length === 0 && (
                <div className="mt-6 text-center">
                  <Sparkles className="mx-auto h-8 w-8 text-primary/30" />
                  <p className="mt-3 text-sm font-medium text-text-primary">Hi! I&apos;m Disha.</p>
                  <p className="mt-1 text-xs text-text-primary/60">Ask me anything about your career recommendations — why they were chosen, how to prepare, what the path looks like, and more.</p>
                  <div className="mt-4 flex flex-col gap-2">
                    {["Why was my top career recommended?", "What subjects should I focus on?", "What does the salary look like?"].map((q) => (
                      <button
                        key={q}
                        onClick={() => { setChatInput(q); }}
                        className="rounded-xl border border-primary/15 bg-bg-warm px-3 py-2 text-left text-xs text-text-primary/70 transition hover:border-primary/30 hover:text-primary"
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {chatMessages.map((msg, i) => (
                <div key={i} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
                  <div className={`max-w-[80%] rounded-2xl px-4 py-2.5 text-sm leading-6 ${
                    msg.role === "user"
                      ? "bg-primary text-white"
                      : "border border-primary/10 bg-[#fffaf5] text-text-primary"
                  }`}>
                    {msg.content}
                  </div>
                </div>
              ))}
              {chatSending && (
                <div className="flex justify-start">
                  <div className="rounded-2xl border border-primary/10 bg-[#fffaf5] px-4 py-2.5 text-sm text-text-primary/50">
                    <span className="animate-pulse">Disha is thinking…</span>
                  </div>
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            {/* Input */}
            <div className="border-t border-primary/10 px-4 py-3">
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={chatInput}
                  maxLength={1000}
                  onChange={(e) => setChatInput(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChatMessage(); } }}
                  placeholder="Ask about your recommendations… (max 1000 chars)"
                  className="flex-1 rounded-xl border border-primary/20 bg-bg-warm px-4 py-2.5 text-sm outline-none transition focus:border-primary focus:ring-1 focus:ring-primary/20"
                />
                <button
                  onClick={sendChatMessage}
                  disabled={!chatInput.trim() || chatSending}
                  className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary text-white transition hover:bg-primary-dark disabled:opacity-40"
                >
                  <Send className="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
