"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

interface OverviewKPIs {
  total_leads: number;
  qualified_leads: number;
  hot_leads: number;
  pending_approvals: number;
  active_campaigns: number;
  emails_sent: number;
  replies_received: number;
  conversion_rate: number;
}

export default function HomePage() {
  const [token, setToken] = useState("");
  const [workspaceId, setWorkspaceId] = useState("");
  const [kpis, setKpis] = useState<OverviewKPIs | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const saved = localStorage.getItem("lh_token") || "";
    const ws = localStorage.getItem("lh_workspace") || "";
    setToken(saved);
    setWorkspaceId(ws);
    if (saved) {
      apiFetch<{ kpis: OverviewKPIs }>("/analytics/overview", {}, saved, ws)
        .then((d) => setKpis(d.kpis))
        .catch((e: Error) => setError(e.message));
    }
  }, []);

  return (
    <main className="min-h-screen p-8 max-w-6xl mx-auto">
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">LeadHunter AI</h1>
          <p className="text-slate-400 mt-1 text-sm">
            Next.js SaaS frontend connected to FastAPI <code className="text-blue-400">/api/v1</code>
          </p>
        </div>
        <span className="px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/15 text-emerald-400">
          Human Approval Gate Enforced
        </span>
      </div>

      {!token && (
        <div className="rounded-xl border border-[#232d3f] bg-[#0f141d] p-6">
          <h2 className="text-lg font-semibold mb-2">Connect Your Session</h2>
          <p className="text-slate-400 text-sm mb-4">
            Start the FastAPI backend on port 8000 (or set <code className="text-blue-400">NEXT_PUBLIC_API_URL</code>) and sign in via the API or built-in workspace at <code className="text-blue-400">http://127.0.0.1:8000</code>.
          </p>
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-red-300 text-sm mb-6">
          {error}
        </div>
      )}

      {kpis && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[
            ["Total Leads", kpis.total_leads],
            ["Qualified Leads", kpis.qualified_leads],
            ["Hot Leads", kpis.hot_leads],
            ["Pending Approvals", kpis.pending_approvals],
            ["Active Campaigns", kpis.active_campaigns],
            ["Emails Sent", kpis.emails_sent],
            ["Replies Received", kpis.replies_received],
            ["Conversion Rate", `${kpis.conversion_rate}%`],
          ].map(([label, val]) => (
            <div key={String(label)} className="rounded-xl border border-[#232d3f] bg-[#0f141d] p-5">
              <div className="text-xs text-slate-400">{label}</div>
              <div className="text-2xl font-bold mt-2">{val}</div>
            </div>
          ))}
        </div>
      )}
    </main>
  );
}
