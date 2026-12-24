"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import Icon from "@/components/Icon";
import StaffShell, { priorityTone, statusTone } from "@/components/StaffShell";
import { api, ApiError, dueIn, timeAgo } from "@/lib/api";

const TITLES: Record<string, string> = { human_review: "Needs review", ai_handled: "AI-routed cases", escalated: "Escalated cases", all: "All cases" };

function Queue() {
  const queue = useSearchParams().get("queue") ?? "human_review";
  const [rows, setRows] = useState<any[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    setRows(null);
    const load = () => api<any[]>(`/grievances?queue=${queue}&limit=100`).then((r) => { setRows(r); setErr(null); })
      .catch((e) => setErr(e instanceof ApiError ? e.message : "Could not load the queue."));
    load();
    const id = setInterval(load, 8000);
    return () => clearInterval(id);
  }, [queue]);

  return (
    <StaffShell title={TITLES[queue] ?? "Cases"}>
      {queue === "human_review" && (
        <div className="notice ai" style={{ marginBottom: 16 }}><Icon name="shield" size={16} />The policy gate sent these cases to a person: sensitive categories, low AI confidence, safety words, or AI unavailable. AI suggestions are shown but never applied.</div>
      )}
      {err && <div className="notice danger"><Icon name="alert" size={16} />{err}</div>}
      <div className="card" style={{ padding: 0, overflowX: "auto" }}>
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr className="t-caption-strong upper muted" style={{ textAlign: "left", background: "var(--bg-subtle)" }}>
              <th style={{ padding: "10px 16px", width: 128 }}>Reference</th>
              <th style={{ padding: "10px 16px", minWidth: 280 }}>Complaint</th>
              <th style={{ padding: "10px 16px", width: 96 }}>Priority</th>
              <th style={{ padding: "10px 16px", width: 120 }}>Status</th>
              <th style={{ padding: "10px 16px", width: 104 }}>SLA</th>
              <th style={{ padding: "10px 16px", width: 150 }}>Why here</th>
            </tr>
          </thead>
          <tbody>
            {rows === null && !err && [0, 1, 2].map((i) => <tr key={i}><td colSpan={6} style={{ padding: 16 }}><div className="skeleton" style={{ height: 20 }} /></td></tr>)}
            {rows?.length === 0 && <tr><td colSpan={6} className="t-small muted" style={{ padding: 32, textAlign: "center" }}>No cases in this queue.</td></tr>}
            {rows?.map((g) => (
              <tr key={g.id} style={{ borderTop: "1px solid var(--border)" }}>
                <td style={{ padding: "12px 16px", verticalAlign: "top" }}>
                  <Link href={`/officer/case/${g.id}`} className="t-small-strong">{g.citizen_ref}</Link>
                  <div className="t-caption muted">{timeAgo(g.created_at)} · {g.language ?? "?"} · {g.channel}</div>
                </td>
                <td style={{ padding: "12px 16px", verticalAlign: "top" }}>
                  <Link href={`/officer/case/${g.id}`} style={{ color: "var(--text)" }}>
                    <div className="t-small" style={{ display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>{g.text}</div>
                  </Link>
                  <div className="row gap8 t-caption muted wrap" style={{ marginTop: 4 }}>
                    {g.category && <span>{g.category_id} {g.subcategory}</span>}
                    {!g.category && g.draft?.suggested_category_id && <span className="badge ai">AI suggests {g.draft.suggested_category_id}</span>}
                    {(g.locality || g.taluka) && <span className="row gap4"><Icon name="pin" size={12} />{[g.locality, g.taluka].filter(Boolean).join(", ")}</span>}
                    {g.incident_ref && <span className="badge warning">{g.incident_ref} · {g.incident_size}</span>}
                    {g.sensitive && <span className="badge danger">Sensitive</span>}
                  </div>
                </td>
                <td style={{ padding: "12px 16px", verticalAlign: "top" }}>{g.priority_label && <span className={`badge ${priorityTone(g.priority_label)}`}>{g.priority_label}</span>}</td>
                <td style={{ padding: "12px 16px", verticalAlign: "top" }}>
                  <span className={`badge ${statusTone(g.status)}`}>{g.status}</span>
                  {g.escalated && <div style={{ marginTop: 4 }}><span className="badge danger">Escalated</span></div>}
                </td>
                <td style={{ padding: "12px 16px", verticalAlign: "top" }} className="t-small">
                  <div style={{ color: g.sla_due_at && new Date(g.sla_due_at) < new Date() ? "var(--danger)" : undefined }}>{g.sla_due_at ? dueIn(g.sla_due_at) : "Not routed"}</div>
                  {g.breach_risk != null && <div className="t-caption muted">risk {Math.round(g.breach_risk * 100)}%</div>}
                </td>
                <td style={{ padding: "12px 16px", verticalAlign: "top" }} className="t-caption secondary">
                  {g.gate_decision === "ai_path" ? <span className="badge ai">AI · {Math.round((g.classification_confidence ?? 0) * 100)}%</span>
                    : g.gate_reason ? <span title={g.gate_reason}>{g.gate_reason.length > 60 ? g.gate_reason.slice(0, 60) + "…" : g.gate_reason}</span> : <span className="muted">Waiting for AI</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </StaffShell>
  );
}

export default function OfficerPage() {
  return <Suspense><Queue /></Suspense>;
}
