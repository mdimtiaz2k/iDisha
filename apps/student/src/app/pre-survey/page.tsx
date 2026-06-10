"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Sparkles } from "lucide-react";
import api from "@/lib/api";

const STREAM_OPTIONS = [
  { value: "science_pcm", label: "Science (PCM)", desc: "Physics, Chemistry, Maths" },
  { value: "science_pcb", label: "Science (PCB)", desc: "Physics, Chemistry, Biology" },
  { value: "commerce",    label: "Commerce",       desc: "Accounts, Business Studies" },
  { value: "arts",        label: "Arts / Humanities", desc: "History, Geography, Literature" },
  { value: "undecided",   label: "Not yet decided", desc: "I'm still figuring it out" },
];

const INTEREST_TAGS = [
  "Technology & Coding",
  "Science & Research",
  "Arts & Design",
  "Music & Performing Arts",
  "Sports & Fitness",
  "Business & Commerce",
  "Healthcare & Medicine",
  "Social Work & NGOs",
  "Writing & Literature",
  "Environment & Nature",
  "Teaching & Education",
  "Law & Justice",
  "Cooking & Culinary",
  "Fashion & Lifestyle",
  "Engineering & Machines",
];

export default function PreSurveyPage() {
  const router = useRouter();
  const [studentId, setStudentId] = useState<string | null>(null);
  const [classGrade, setClassGrade] = useState<number>(11);
  const [stream, setStream] = useState<string>("");
  const [interests, setInterests] = useState<string[]>([]);
  const [hobbies, setHobbies] = useState<string>("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const token = localStorage.getItem("idisha_token");
    if (!token) { router.push("/login"); return; }

    api.get("/api/v1/auth/me").then(({ data }) => {
      if (!data.student_id) { router.push("/login"); return; }
      setStudentId(data.student_id);

      // If already past intake, skip to profile
      const PAST_INTAKE = new Set(["intake_complete", "profiled", "recommended", "report_sent"]);
      if (PAST_INTAKE.has(data.profile_stage)) { router.push("/profile"); return; }
    }).catch(() => router.push("/login"));

    // Try to load student record to pre-fill
    api.get("/api/v1/auth/me").then(({ data }) => {
      const grade = parseInt(data.class_grade ?? "11", 10);
      setClassGrade(isNaN(grade) ? 11 : grade);
    }).catch(() => {});
  }, [router]);

  function toggleInterest(tag: string) {
    setInterests((prev) =>
      prev.includes(tag) ? prev.filter((t) => t !== tag) : [...prev, tag]
    );
  }

  async function handleSubmit() {
    if (!studentId) return;
    setSaving(true);
    setError("");
    try {
      await api.patch(`/api/v1/students/${studentId}/pre-survey`, {
        stream: stream || null,
        interests,
        hobbies: hobbies.trim() || null,
      });
      router.push("/survey?type=pre");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Could not save. Please try again.");
    } finally {
      setSaving(false);
    }
  }

  const showStream = classGrade >= 11;

  return (
    <main className="flex min-h-screen items-center justify-center bg-bg-warm px-4 py-10">
      <div className="w-full max-w-xl rounded-[2rem] border border-primary/10 bg-white p-8 shadow-[0_24px_70px_rgba(90,52,28,0.1)]">

        {/* Header */}
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary text-xl font-semibold text-white">
            <Sparkles className="h-6 w-6" />
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.24em] text-primary-dark/70">Step 1 of 4</p>
            <h1 className="font-display text-2xl text-text-primary">Tell us about yourself</h1>
          </div>
        </div>
        <p className="mb-6 text-sm text-text-primary/60">
          This helps Disha prepare a quiz and conversation that's right for you — no right or wrong answers.
        </p>

        {error && <p className="mb-4 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}

        {/* Stream selector — only for Grade 11+ */}
        {showStream && (
          <div className="mb-6">
            <p className="mb-3 text-sm font-semibold text-text-primary">
              Which stream are you in (or thinking about)?
            </p>
            <div className="grid gap-2 sm:grid-cols-2">
              {STREAM_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setStream(stream === opt.value ? "" : opt.value)}
                  className={`rounded-[1.25rem] border px-4 py-3 text-left transition ${
                    stream === opt.value
                      ? "border-primary bg-primary/5 shadow-sm"
                      : "border-primary/15 hover:border-primary/30"
                  }`}
                >
                  <p className={`text-sm font-medium ${stream === opt.value ? "text-primary-dark" : "text-text-primary"}`}>
                    {opt.label}
                  </p>
                  <p className="mt-0.5 text-xs text-text-primary/50">{opt.desc}</p>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Interest tags */}
        <div className="mb-6">
          <p className="mb-1 text-sm font-semibold text-text-primary">
            What topics genuinely interest you? <span className="font-normal text-text-primary/50">(pick any)</span>
          </p>
          <p className="mb-3 text-xs text-text-primary/50">Select as many as you like — your quiz will be tailored to these.</p>
          <div className="flex flex-wrap gap-2">
            {INTEREST_TAGS.map((tag) => {
              const selected = interests.includes(tag);
              return (
                <button
                  key={tag}
                  type="button"
                  onClick={() => toggleInterest(tag)}
                  className={`rounded-full border px-3 py-1.5 text-xs font-medium transition ${
                    selected
                      ? "border-primary bg-primary text-white"
                      : "border-primary/20 text-text-primary/70 hover:border-primary/40 hover:text-text-primary"
                  }`}
                >
                  {tag}
                </button>
              );
            })}
          </div>
        </div>

        {/* Hobbies free text */}
        <div className="mb-8">
          <label className="mb-1 block text-sm font-semibold text-text-primary">
            Anything else you enjoy? <span className="font-normal text-text-primary/50">(optional)</span>
          </label>
          <p className="mb-2 text-xs text-text-primary/50">Hobbies, sports, side projects, creative things — write freely.</p>
          <textarea
            value={hobbies}
            onChange={(e) => setHobbies(e.target.value)}
            rows={3}
            placeholder="e.g. I love making YouTube videos, playing chess, and reading mythology…"
            className="w-full resize-none rounded-xl border border-primary/20 bg-bg-warm px-4 py-3 text-sm text-text-primary outline-none placeholder:text-text-primary/40 focus:border-primary"
          />
        </div>

        <button
          onClick={handleSubmit}
          disabled={saving}
          className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-primary py-3.5 text-sm font-semibold text-white transition hover:bg-primary-dark disabled:opacity-60"
        >
          {saving ? "Saving…" : "Continue"}
          <ArrowRight className="h-4 w-4" />
        </button>

        <p className="mt-4 text-center text-xs text-text-primary/40">
          You can skip any field — Disha will ask follow-up questions during the conversation.
        </p>
      </div>
    </main>
  );
}
