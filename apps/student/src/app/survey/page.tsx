"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowRight, CheckCircle2, Loader2 } from "lucide-react";
import api from "@/lib/api";

// 25-item CDMSE-SF (Betz, Klein & Taylor, 1996) adapted for Indian students
const CDMSE_ITEMS = [
  "Accurately assess what career you want most",
  "Choose a career that will fit your interests",
  "Find out about educational requirements for careers you are interested in",
  "Select one career from a list of possible careers",
  "Decide on a career even if stressed",
  "Make a plan of your goals for the next five years",
  "Talk to a person already in your career field",
  "Determine steps to take if having trouble with a career choice",
  "Successfully complete required courses for your chosen career",
  "Change your career if you are not satisfied with it",
  "Figure out what your ideal job would be",
  "Find information about schools or training programmes you need",
  "Determine the steps you need to take to successfully complete your chosen major",
  "Successfully manage your study time for your courses",
  "Change majors if you did not like your first choice",
  "Find information about career that interest you",
  "Define the type of lifestyle you want to live",
  "Find a way to overcome barriers to your career goals",
  "Persistently work at your major or career goal even when frustrated",
  "Determine what your dream career would be",
  "Group your interests into a general career area",
  "Identify employers, schools, or institutions relevant to your career goals",
  "Make a career decision and then not worry about whether it was right",
  "Develop a good resume or college application",
  "Identify careers you find interesting",
];

const LIKERT = [
  { label: "No confidence", value: 1 },
  { label: "Little confidence", value: 2 },
  { label: "Moderate confidence", value: 3 },
  { label: "Much confidence", value: 4 },
  { label: "Complete confidence", value: 5 },
];

export default function SurveyPage() {
  return (
    <Suspense fallback={
      <main className="flex min-h-screen items-center justify-center bg-bg-warm">
        <Loader2 className="h-8 w-8 animate-spin text-primary/50" />
      </main>
    }>
      <SurveyContent />
    </Suspense>
  );
}

function SurveyContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const surveyType = searchParams.get("type") === "post" ? "cdmse_post" : "cdmse_pre";

  const [studentId, setStudentId] = useState<string | null>(null);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState(false);
  const [score, setScore] = useState<{ total: number; percentage: number } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const token = localStorage.getItem("idisha_token");
    if (!token) { router.push("/login"); return; }
    api.get("/api/v1/auth/me").then(({ data }) => {
      if (!data.student_id) { router.push("/login"); return; }
      setStudentId(data.student_id);
    }).catch(() => router.push("/login"));
  }, [router]);

  const answered = Object.keys(answers).length;
  const total = CDMSE_ITEMS.length;
  const allAnswered = answered === total;

  async function handleSubmit() {
    if (!studentId || !allAnswered) return;
    setSubmitting(true);
    setError("");
    try {
      const responses: Record<string, number> = {};
      CDMSE_ITEMS.forEach((_, idx) => {
        responses[`item_${idx + 1}`] = answers[String(idx)];
      });
      const { data } = await api.post(`/api/v1/survey/${studentId}`, {
        survey_type: surveyType,
        responses,
      });
      setScore({ total: data.total_score, percentage: data.percentage });
      setDone(true);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Failed to submit. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  if (done && score) {
    const nextPath = surveyType === "cdmse_pre" ? "/quiz" : "/profile";
    const nextLabel = surveyType === "cdmse_pre" ? "Continue to quiz" : "Back to my profile";
    return (
      <main className="flex min-h-screen items-center justify-center bg-bg-warm px-4">
        <div className="w-full max-w-md rounded-[2rem] border border-primary/10 bg-white p-10 text-center shadow-[0_24px_70px_rgba(90,52,28,0.1)]">
          <CheckCircle2 className="mx-auto h-14 w-14 text-emerald-500" />
          <h1 className="mt-4 text-2xl font-semibold text-text-primary">Survey complete!</h1>
          <p className="mt-2 text-sm text-text-primary/60">
            Your career confidence score: <strong>{score.percentage}%</strong> ({score.total}/{total * 5})
          </p>
          <p className="mt-4 text-xs text-text-primary/40">
            This score helps researchers understand how the iDisha programme builds career decision-making confidence.
          </p>
          <button
            onClick={() => router.push(nextPath)}
            className="mt-6 inline-flex items-center gap-2 rounded-full bg-primary px-6 py-3 text-sm font-semibold text-white transition hover:bg-primary-dark"
          >
            {nextLabel} <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </main>
    );
  }

  const isPost = surveyType === "cdmse_post";

  return (
    <main className="mx-auto max-w-2xl px-4 py-10">
      <header className="rounded-[2rem] border border-primary/10 bg-white/75 p-8 shadow-[0_24px_70px_rgba(90,52,28,0.08)] backdrop-blur">
        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-primary/60">
          {isPost ? "Post-Assessment Survey" : "Step 2 of 4 — Pre-Assessment Survey"}
        </p>
        <h1 className="font-display mt-2 text-3xl text-text-primary">Career Confidence Survey</h1>
        <p className="mt-3 text-sm text-text-primary/70">
          {isPost
            ? "Now that you have seen your career recommendations, how confident are you about the following?"
            : "Before we begin, tell us how confident you are about making career decisions."
          }
          {" "}Rate each item from 1 (no confidence) to 5 (complete confidence).
        </p>
        <div className="mt-4">
          <div className="flex justify-between text-xs text-text-primary/50">
            <span>{answered} of {total} answered</span>
            <span>{Math.round((answered / total) * 100)}%</span>
          </div>
          <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-primary/10">
            <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${(answered / total) * 100}%` }} />
          </div>
        </div>
      </header>

      {error && <p className="mt-4 rounded-xl bg-red-50 px-6 py-4 text-sm text-red-700">{error}</p>}

      <div className="mt-6 space-y-4">
        {CDMSE_ITEMS.map((item, idx) => (
          <article key={idx} className="rounded-[1.75rem] border border-primary/10 bg-white/80 p-5 shadow-[0_8px_20px_rgba(90,52,28,0.04)]">
            <div className="flex gap-3">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-bold text-primary">
                {idx + 1}
              </span>
              <div className="flex-1">
                <p className="text-sm font-medium text-text-primary">
                  How confident are you that you could…<br />
                  <span className="font-normal text-text-primary/80">{item}?</span>
                </p>
                <div className="mt-3 grid grid-cols-5 gap-1.5">
                  {LIKERT.map((opt) => {
                    const selected = answers[String(idx)] === opt.value;
                    return (
                      <button
                        key={opt.value}
                        onClick={() => setAnswers((a) => ({ ...a, [String(idx)]: opt.value }))}
                        className={`flex flex-col items-center gap-1 rounded-xl border py-2 text-xs transition ${
                          selected
                            ? "border-primary bg-primary text-white"
                            : "border-primary/15 bg-bg-warm text-text-primary/60 hover:border-primary/30"
                        }`}
                      >
                        <span className="font-bold">{opt.value}</span>
                        <span className="hidden text-center text-[10px] leading-tight sm:block">{opt.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          </article>
        ))}
      </div>

      <div className="sticky bottom-6 mt-8 flex justify-end">
        <button
          onClick={handleSubmit}
          disabled={!allAnswered || submitting || !studentId}
          className="inline-flex items-center gap-2 rounded-full bg-primary px-8 py-4 text-sm font-semibold text-white shadow-lg shadow-primary/20 transition hover:bg-primary-dark disabled:cursor-not-allowed disabled:opacity-50"
        >
          {submitting ? <><Loader2 className="h-4 w-4 animate-spin" /> Submitting…</> : <>Submit survey <ArrowRight className="h-4 w-4" /></>}
        </button>
      </div>
    </main>
  );
}
