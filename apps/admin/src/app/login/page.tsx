"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import api from "@/lib/api";

export default function AdminLoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const { data } = await api.post("/api/v1/auth/admin/login", { email, password });
      localStorage.setItem("idisha_token", data.access_token);
      localStorage.setItem("idisha_role", data.role);
      router.push(data.role === "school_admin" ? "/school" : "/");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      const msg = Array.isArray(detail)
        ? detail.map((e: { msg?: string }) => e.msg ?? String(e)).join(". ")
        : (typeof detail === "string" ? detail : "Invalid credentials");
      setError(msg);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-bg-warm px-4">
      <div className="w-full max-w-md rounded-[2rem] border border-primary/10 bg-white p-10 shadow-[0_24px_70px_rgba(90,52,28,0.1)]">
        <div className="mb-8 flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary text-xl font-semibold text-white">
            दि
          </div>
          <div>
            <p className="font-semibold text-text-primary">iDisha Admin</p>
            <p className="text-sm text-text-primary/60">Platform portal</p>
          </div>
        </div>

        <h1 className="text-2xl font-semibold text-text-primary">Sign in</h1>
        <p className="mt-1 text-sm text-text-primary/60">Platform or school admin access</p>

        <form onSubmit={handleSubmit} className="mt-8 space-y-4">
          <div>
            <label className="mb-1.5 block text-sm font-medium text-text-primary">
              Email
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-primary/20 bg-bg-warm px-4 py-3 text-sm text-text-primary outline-none focus:border-primary"
              placeholder="admin@school.edu"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-sm font-medium text-text-primary">
              Password
            </label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-xl border border-primary/20 bg-bg-warm px-4 py-3 text-sm text-text-primary outline-none focus:border-primary"
              placeholder="••••••••"
            />
          </div>

          {error && (
            <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-primary py-3 text-sm font-semibold text-white transition hover:bg-primary-dark disabled:opacity-60"
          >
            {loading ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </div>
    </main>
  );
}
