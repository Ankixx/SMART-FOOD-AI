import { useEffect, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

export default function App() {
  const [apiStatus, setApiStatus] = useState("checking");

  useEffect(() => {
    fetch(`${API_BASE}/health`)
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`HTTP ${res.status}`))))
      .then((data) => setApiStatus(data.status || "ok"))
      .catch(() => setApiStatus("offline"));
  }, []);

  return (
    <main className="min-h-screen flex items-center justify-center p-6">
      <section className="max-w-xl w-full rounded-2xl border border-slate-800 bg-slate-900/70 p-8 shadow-xl">
        <span className="inline-flex items-center rounded-full bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300 border border-emerald-500/30">
          Phase 1 Initialized — Restricted Access
        </span>
        <h1 className="mt-4 text-2xl font-bold tracking-tight text-white">
          SmartFood AI Administrator Panel
        </h1>
        <p className="mt-2 text-sm text-slate-300">
          Separate admin authentication, RBAC permissions, audit logs, and management modules will be
          connected in Phase 6 after core food analysis and customer APIs are completed.
        </p>
        <div className="mt-6 rounded-xl bg-slate-950/80 border border-slate-800 p-4 text-sm flex items-center justify-between">
          <span className="text-slate-400">Backend API ({API_BASE})</span>
          <span
            className={`font-mono font-semibold ${
              apiStatus === "ok"
                ? "text-emerald-400"
                : apiStatus === "checking"
                ? "text-amber-300"
                : "text-rose-400"
            }`}
          >
            {apiStatus}
          </span>
        </div>
      </section>
    </main>
  );
}
