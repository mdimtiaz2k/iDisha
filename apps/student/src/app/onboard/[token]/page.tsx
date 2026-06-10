"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { CheckCircle2, XCircle } from "lucide-react";
import api from "@/lib/api";

export default function StudentOnboardPage() {
  const router = useRouter();
  const params = useParams();
  const token = params.token as string;

  const [status, setStatus] = useState<"loading" | "error" | "done">("loading");
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    if (!token) { setStatus("error"); setErrorMsg("Missing invite token."); return; }

    (async () => {
      try {
        const { data } = await api.get(`/api/v1/students/onboard/${token}`);
        // Clear any stale session data before storing the new one
        localStorage.removeItem("idisha_student_id");
        localStorage.setItem("idisha_token", data.access_token);
        localStorage.setItem("idisha_refresh_token", data.refresh_token);
        localStorage.setItem("idisha_role", data.role);

        // Check whether student has already consented
        const meRes = await api.get("/api/v1/auth/me", {
          headers: { Authorization: `Bearer ${data.access_token}` },
        });
        const me = meRes.data;
        if (me.student_id) {
          localStorage.setItem("idisha_student_id", me.student_id);
        }
        const stage = me.profile_stage as string | null;

        setStatus("done");

        const PAST_CONSENT = new Set(["intake_partial", "intake_complete", "profiled", "recommended", "report_sent"]);
        if (PAST_CONSENT.has(stage ?? "")) {
          setTimeout(() => router.push("/profile"), 1500);
        } else if (stage === "consented") {
          setTimeout(() => router.push("/pre-survey"), 1500);
        } else {
          setTimeout(() => router.push("/consent"), 1500);
        }
      } catch (err: unknown) {
        const status = (err as { response?: { status?: number } })?.response?.status;
        if (status === 404) {
          setErrorMsg("This invite link is invalid or has already been used.");
        } else {
          setErrorMsg("Something went wrong. Please try again or contact your school.");
        }
        setStatus("error");
      }
    })();
  }, [token, router]);

  if (status === "loading") {
    return (
      <main className="flex min-h-screen items-center justify-center bg-bg-warm">
        <div className="text-center">
          <div className="mx-auto h-10 w-10 animate-spin rounded-full border-4 border-primary border-t-transparent" />
          <p className="mt-4 text-sm text-text-primary/50">Verifying your invite link…</p>
        </div>
      </main>
    );
  }

  if (status === "error") {
    return (
      <main className="flex min-h-screen items-center justify-center bg-bg-warm px-4">
        <div className="w-full max-w-md rounded-[2rem] border border-red-100 bg-white p-10 text-center shadow-[0_24px_70px_rgba(90,52,28,0.1)]">
          <XCircle className="mx-auto h-12 w-12 text-red-400" />
          <h1 className="mt-4 text-2xl font-semibold text-text-primary">Link not valid</h1>
          <p className="mt-3 text-sm text-text-primary/60">{errorMsg}</p>
          <a
            href="/login"
            className="mt-6 inline-flex items-center gap-2 rounded-full bg-primary px-6 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-dark"
          >
            Go to login
          </a>
        </div>
      </main>
    );
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-bg-warm px-4">
      <div className="w-full max-w-md rounded-[2rem] border border-primary/10 bg-white p-10 text-center shadow-[0_24px_70px_rgba(90,52,28,0.1)]">
        <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-500" />
        <h1 className="mt-4 text-2xl font-semibold text-text-primary">You&apos;re in!</h1>
        <p className="mt-2 text-sm text-text-primary/60">Taking you to your next step…</p>
      </div>
    </main>
  );
}
