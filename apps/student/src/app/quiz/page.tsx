"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, CheckCircle2, Loader2, RefreshCw, Sparkles } from "lucide-react";
import api from "@/lib/api";

interface AIQuestion {
  id: string;
  text: string;
  dimension: string;
  section: "riasec" | "big5";
}

interface GeneratedQuiz {
  questions: AIQuestion[];
  class_grade: string;
  total: number;
}

const OPTIONS = [
  { label: "Not like me",       value: 0.3 },
  { label: "A little like me",  value: 0.5 },
  { label: "Mostly like me",    value: 0.7 },
  { label: "Very much like me", value: 1.0 },
];

// Map AI dimension codes → scoring keys
const RIASEC_DIMS = new Set(["R", "I", "A", "S", "E", "C"]);
const BIG5_MAP: Record<string, string> = { O: "O", Cs: "C", Ex: "E", Ag: "A", N: "N" };

function computeScores(questions: AIQuestion[], answers: Record<string, number>) {
  const riasec: Record<string, number[]> = { R: [], I: [], A: [], S: [], E: [], C: [] };
  const big5: Record<string, number[]> = { O: [], C: [], E: [], A: [], N: [] };

  for (const q of questions) {
    const val = answers[q.id];
    if (val === undefined) continue;
    const dim = q.dimension;
    if (RIASEC_DIMS.has(dim)) {
      riasec[dim]?.push(val);
    } else {
      const mapped = BIG5_MAP[dim];
      if (mapped) big5[mapped]?.push(val);
    }
  }

  const avg = (arr: number[], fallback: number) =>
    arr.length > 0 ? arr.reduce((a, b) => a + b, 0) / arr.length : fallback;

  const riasec_scores: Record<string, number> = {};
  for (const [k, vals] of Object.entries(riasec)) riasec_scores[k] = avg(vals, 0.3);

  const big5_scores: Record<string, number> = {};
  for (const [k, vals] of Object.entries(big5)) big5_scores[k] = avg(vals, 0.5);

  return { riasec_scores, big5_scores };
}

export default function QuizPage() {
  const router = useRouter();
  const [quiz, setQuiz] = useState<GeneratedQuiz | null>(null);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [generating, setGenerating] = useState(true);
  const [genError, setGenError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [done, setDone] = useState(false);

  async function loadQuiz() {
    setGenerating(true);
    setGenError("");
    try {
      const { data } = await api.get("/api/v1/quiz/generate");
      setQuiz(data as GeneratedQuiz);
      setAnswers({});
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      setGenError(typeof detail === "string" ? detail : "Could not generate quiz. Please try again.");
    } finally {
      setGenerating(false);
    }
  }

  useEffect(() => {
    const token = localStorage.getItem("idisha_token");
    if (!token) { router.push("/login"); return; }

    // If assessment already done, skip to intake
    api.get("/api/v1/psych/assess").then(({ data }) => {
      if (data.done) { router.push("/intake"); }
      else loadQuiz();
    }).catch(() => loadQuiz());
  }, [router]); // eslint-disable-line react-hooks/exhaustive-deps

  async function handleSubmit() {
    if (!quiz) return;
    const allAnswered = quiz.questions.every((q) => answers[q.id] !== undefined);
    if (!allAnswered) return;

    setSubmitting(true);
    setSubmitError("");
    try {
      const scores = computeScores(quiz.questions, answers);
      await api.post("/api/v1/psych/assess", scores);
      setDone(true);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      setSubmitError(typeof detail === "string" ? detail : "Failed to save. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  // Done screen
  if (done) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-bg-warm px-4">
        <div className="w-full max-w-md rounded-[2rem] border border-primary/10 bg-white p-10 text-center shadow-[0_24px_70px_rgba(90,52,28,0.1)]">
          <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-500" />
          <h1 className="mt-4 text-2xl font-semibold text-text-primary">Quiz complete!</h1>
          <p className="mt-2 text-sm text-text-primary/60">
            Great work! Disha will now have a personalised conversation with you based on your answers.
          </p>
          <button
            onClick={() => router.push("/intake")}
            className="mt-6 inline-flex items-center gap-2 rounded-full bg-primary px-6 py-3 text-sm font-semibold text-white transition hover:bg-primary-dark"
          >
            Start intake conversation <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </main>
    );
  }

  // Generating screen
  if (generating) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-bg-warm px-4">
        <div className="w-full max-w-md rounded-[2rem] border border-primary/10 bg-white p-10 text-center shadow-[0_24px_70px_rgba(90,52,28,0.1)]">
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-primary/10">
            <Sparkles className="h-8 w-8 animate-pulse text-primary" />
          </div>
          <h1 className="mt-5 text-xl font-semibold text-text-primary">Preparing your quiz…</h1>
          <p className="mt-2 text-sm text-text-primary/60">
            Disha is generating questions personalised for your grade and interests. This takes a few seconds.
          </p>
          <Loader2 className="mx-auto mt-5 h-6 w-6 animate-spin text-primary/50" />
        </div>
      </main>
    );
  }

  // Error screen
  if (genError) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-bg-warm px-4">
        <div className="w-full max-w-md rounded-[2rem] border border-primary/10 bg-white p-10 text-center shadow-[0_24px_70px_rgba(90,52,28,0.1)]">
          <p className="text-sm text-red-700">{genError}</p>
          <button
            onClick={loadQuiz}
            className="mt-4 inline-flex items-center gap-2 rounded-full border border-primary/20 px-5 py-2.5 text-sm font-semibold text-primary transition hover:bg-primary hover:text-white"
          >
            <RefreshCw className="h-4 w-4" /> Try again
          </button>
        </div>
      </main>
    );
  }

  if (!quiz) return null;

  const answered = Object.keys(answers).length;
  const total = quiz.questions.length;
  const allAnswered = answered === total;
  const riasecQs = quiz.questions.filter((q) => q.section === "riasec");
  const big5Qs = quiz.questions.filter((q) => q.section === "big5");

  return (
    <main className="mx-auto max-w-3xl px-4 py-10">
      <header className="rounded-[2rem] border border-primary/10 bg-white/75 p-8 shadow-[0_24px_70px_rgba(90,52,28,0.08)] backdrop-blur">
        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary text-xl font-semibold text-white">दि</div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.24em] text-primary-dark/70">Step 2 of 3</p>
            <h1 className="font-display mt-1 text-3xl text-text-primary">Your Personalised Quiz</h1>
          </div>
        </div>
        <p className="mt-3 text-sm text-text-primary/70">
          {total} questions tailored for Class {quiz.class_grade}. There are no right or wrong answers — be honest!
        </p>
        <div className="mt-5">
          <div className="flex justify-between text-xs text-text-primary/50">
            <span>{answered} of {total} answered</span>
            <span>{Math.round((answered / total) * 100)}%</span>
          </div>
          <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-primary/10">
            <div
              className="h-full rounded-full bg-primary transition-all duration-300"
              style={{ width: `${(answered / total) * 100}%` }}
            />
          </div>
        </div>
      </header>

      {submitError && <p className="mt-4 rounded-xl bg-red-50 px-6 py-4 text-sm text-red-700">{submitError}</p>}

      {/* Career Interests section */}
      {riasecQs.length > 0 && (
        <div className="mt-8">
          <SectionDivider label={`Part 1 — Career Interests (${riasecQs.filter(q => answers[q.id] !== undefined).length}/${riasecQs.length})`} />
          <div className="space-y-4">
            {riasecQs.map((q, idx) => (
              <QuestionCard key={q.id} q={q} idx={idx} answers={answers} setAnswer={(id, val) => setAnswers(prev => ({ ...prev, [id]: val }))} />
            ))}
          </div>
        </div>
      )}

      {/* Personality section */}
      {big5Qs.length > 0 && (
        <div className="mt-10">
          <SectionDivider label={`Part 2 — Personality (${big5Qs.filter(q => answers[q.id] !== undefined).length}/${big5Qs.length})`} />
          <div className="space-y-4">
            {big5Qs.map((q, idx) => (
              <QuestionCard key={q.id} q={q} idx={riasecQs.length + idx} answers={answers} setAnswer={(id, val) => setAnswers(prev => ({ ...prev, [id]: val }))} />
            ))}
          </div>
        </div>
      )}

      <div className="mt-8 flex items-center justify-between">
        <button
          onClick={loadQuiz}
          className="inline-flex items-center gap-2 rounded-full border border-primary/20 px-5 py-2.5 text-sm text-text-primary/60 transition hover:border-primary/40 hover:text-primary"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Regenerate questions
        </button>
        <button
          onClick={handleSubmit}
          disabled={!allAnswered || submitting}
          className="inline-flex items-center gap-2 rounded-full bg-primary px-8 py-3.5 text-sm font-semibold text-white shadow-lg shadow-primary/20 transition hover:bg-primary-dark disabled:cursor-not-allowed disabled:opacity-50"
        >
          {submitting ? "Saving…" : "Submit & continue"}
          <ArrowRight className="h-4 w-4" />
        </button>
      </div>
    </main>
  );
}

function SectionDivider({ label }: { label: string }) {
  return (
    <div className="mb-4 flex items-center gap-3">
      <div className="h-px flex-1 bg-primary/10" />
      <span className="rounded-full bg-primary/10 px-4 py-1 text-xs font-semibold uppercase tracking-widest text-primary">
        {label}
      </span>
      <div className="h-px flex-1 bg-primary/10" />
    </div>
  );
}

function QuestionCard({
  q, idx, answers, setAnswer,
}: {
  q: AIQuestion;
  idx: number;
  answers: Record<string, number>;
  setAnswer: (id: string, val: number) => void;
}) {
  return (
    <article className="rounded-[1.75rem] border border-primary/10 bg-white/80 p-6 shadow-[0_12px_30px_rgba(90,52,28,0.05)]">
      <div className="flex items-start gap-3">
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-bold text-primary">
          {idx + 1}
        </span>
        <div className="flex-1">
          <p className="text-sm font-medium leading-6 text-text-primary">{q.text}</p>
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {OPTIONS.map((opt) => {
              const selected = answers[q.id] === opt.value;
              return (
                <button
                  key={opt.label}
                  type="button"
                  onClick={() => setAnswer(q.id, opt.value)}
                  className={`rounded-xl border px-3 py-2.5 text-xs font-medium transition ${
                    selected
                      ? "border-primary bg-primary text-white shadow-sm"
                      : "border-primary/15 bg-bg-warm text-text-primary/70 hover:border-primary/40 hover:text-text-primary"
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </article>
  );
}
