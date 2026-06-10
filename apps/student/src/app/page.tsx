"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import api from "@/lib/api";

export default function HomePage() {
  const [name, setName] = useState<string | null>(null);

  useEffect(() => {
    const token = localStorage.getItem("idisha_token");
    if (!token) return;
    api.get("/api/v1/auth/me")
      .then(({ data }) => { if (data.name) setName(data.name); })
      .catch(() => {});
  }, []);

  return (
    <main className="relative isolate overflow-hidden">
      <div className="soft-grid absolute inset-0 opacity-40" />
      <div className="absolute inset-x-0 top-0 h-80 bg-[radial-gradient(circle_at_top,rgba(217,119,87,0.28),transparent_68%)]" />

      <section className="mx-auto flex min-h-screen max-w-6xl flex-col items-center justify-center px-6 py-20 text-center">
        <div className="inline-flex items-center gap-4 rounded-full border border-primary/15 bg-white/75 px-4 py-3 shadow-sm backdrop-blur">
          <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary text-xl font-semibold text-white shadow-lg shadow-primary/25">
            दि
          </span>
          <span className="text-xs font-semibold uppercase tracking-[0.28em] text-primary-dark">
            iDisha
          </span>
        </div>

        <p className="mt-10 text-sm uppercase tracking-[0.32em] text-primary-dark/70">
          Career guidance for Indian students
        </p>

        <h1 className="font-display mt-5 max-w-4xl text-5xl leading-none tracking-tight text-text-primary sm:text-6xl lg:text-7xl">
          {name ? `Welcome, ${name.split(" ")[0]}` : "Discover your path"}
        </h1>

        {name && (
          <p className="mt-2 text-base text-text-primary/50">{name}</p>
        )}

        <p className="mt-6 max-w-2xl text-lg leading-8 text-text-primary/75 sm:text-xl">
          AI-powered career guidance for students in India.
        </p>

        <div className="mt-10 flex flex-col items-center gap-4 sm:flex-row">
          <Link
            href="/login"
            className="inline-flex items-center justify-center gap-2 rounded-full bg-primary px-7 py-3 text-sm font-semibold text-white shadow-lg shadow-primary/20 transition hover:-translate-y-0.5 hover:bg-primary-dark"
          >
            Start your journey
            <ArrowRight className="h-4 w-4" />
          </Link>
          <Link
            href="/profile"
            className="inline-flex items-center justify-center rounded-full border border-primary/20 bg-white/85 px-7 py-3 text-sm font-semibold text-text-primary transition hover:-translate-y-0.5 hover:border-primary/35"
          >
            View my profile
          </Link>
        </div>

        <div className="mt-16 rounded-full border border-primary/10 bg-white/70 px-6 py-3 text-sm text-text-primary/70 shadow-sm backdrop-blur">
          Log in with your email or mobile number — no password needed
        </div>
      </section>
    </main>
  );
}
