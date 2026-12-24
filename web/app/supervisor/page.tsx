"use client";
// Supervisor dashboard: open load, SLA risk predicted by the SLA monitor, escalations, departments and hotspot talukas.
import Link from "next/link";
import { Suspense, useCallback, useEffect, useState } from "react";
import Icon from "@/components/Icon";
import StaffShell from "@/components/StaffShell";
import { api, ApiError, dueIn, getSession } from "@/lib/api";

function Dashboard() {
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const load = useCallback(() => api("/stats/dashboard").then((x) => { setD(x); setErr(null); })
    .catch((e) => setErr(e instanceof ApiError ? e.message : "Could not load the dashboard.")), []);
  useEffect(() => { load(); const id = setInterval(load, 10000); return () => clearInterval(id); }, [load]);

  const escalate = async (r: any) => {
    setBusy(r.id);
    try {
      await api(`/grievances/${r.id}/sla`, { method: "POST", body: { risk: r.breach_risk, drivers: `Escalated by supervisor. ${r.drivers ?? ""}`.trim(), escalate: true } });
      await load();
    } catch (e) { setErr(e instanceof ApiError ? `${e.rule ?? ""} ${e.message}` : "Escalation failed."); }
    finally { setBusy(null); }
  };

  const k = d?.kpis;
  const canEscalate = ["supervisor", "admin"].includes(getSession()?.role ?? "");
  const maxDept = Math.max(1, ...(d?.by_department ?? []).map((x: any) => x.open));
  const maxTal = Math.max(1, ...(d?.by_taluka ?? []).map((x: any) => x.open));
  return (
    <StaffShell title="SLA dashboard">
      {err && <div className="notice danger" style={{ marginBottom: 16 }}><Icon name="alert" size={16} />{err}</div>}
      {!d && !err && <div className="skeleton" style={{ height: 300 }} />}
      {d && (
        <div className="col gap20" style={{ gap: 20 }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 12 }}>
            <Kpi label="Open cases" value={k.open} />
            <Kpi label="At SLA risk (60%+)" value={k.at_risk} tone={k.at_risk ? "danger" : undefined} />
            <Kpi label="Escalated" value={k.escalated} tone={k.escalated ? "warning" : undefined} />
            <Kpi label="Past SLA" value={k.overdue} tone={k.overdue ? "danger" : undefined} />
            <Kpi label="Waiting for a person" value={k.human_review} />
            <Kpi label="Resolved, last 7 days" value={k.resolved_7d} tone="success" />
          </div>

          <section className="card col gap12">
            <div className="row between">
              <span className="t-title">Cases most likely to miss their SLA</span>
              <span className="t-caption muted">Risk from {d.history.resolved} past cases ({Math.round((d.history.breached / Math.max(1, d.history.resolved)) * 100)}% breached) and current load</span>
            </div>
            {d.at_risk.length === 0 && <span className="t-small muted">No open cases have been scored yet. The SLA monitor runs every 15 minutes.</span>}
            {d.at_risk.map((r: any) => (
              <div key={r.id} className="row gap16" style={{ padding: "10px 0", borderTop: "1px solid var(--border)", alignItems: "flex-start" }}>
                <div className="col" style={{ width: 70, gap: 2, alignItems: "center" }}>
                  <span className="t-h2" style={{ color: r.breach_risk >= 0.6 ? "var(--danger)" : r.breach_risk >= 0.4 ? "var(--warning)" : "var(--text)" }}>{Math.round(r.breach_risk * 100)}%</span>
                  <span className="t-caption muted">risk</span>
                </div>
                <div className="col grow" style={{ gap: 4 }}>
                  <span className="row gap8 wrap">
                    <Link href={`/officer/case/${r.id}`} className="t-small-strong">{r.citizen_ref}</Link>
                    <span className="badge neutral">{r.status}</span>
                    {r.escalated && <span className="badge danger">Escalated</span>}
                    <span className="t-caption muted">{r.department_name ?? "Unrouted"} · {[r.locality, r.taluka].filter(Boolean).join(", ")} · {dueIn(r.sla_due_at)}</span>
                  </span>
                  <span className="t-small secondary">{r.text}</span>
                  {r.drivers && <span className="t-caption" style={{ color: "var(--ai)" }}><Icon name="spark" size={12} /> {r.drivers}</span>}
                </div>
                {canEscalate && !r.escalated && <button className="btn sm secondary" disabled={busy === r.id} onClick={() => escalate(r)}>Escalate</button>}
              </div>
            ))}
          </section>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
            <Bars title="Open cases by department" rows={d.by_department.map((x: any) => ({ name: x.name, open: x.open, risk: x.at_risk }))} max={maxDept} />
            <Bars title="Hotspot talukas" rows={d.by_taluka.map((x: any) => ({ name: x.name, open: x.open, risk: x.at_risk }))} max={maxTal} />
          </div>
        </div>
      )}
    </StaffShell>
  );
}

function Kpi({ label, value, tone }: { label: string; value: number; tone?: "danger" | "warning" | "success" }) {
  return (
    <div className="card tight col gap4">
      <span className="t-caption muted">{label}</span>
      <span className="t-display" style={{ color: tone ? `var(--${tone})` : undefined }}>{value}</span>
    </div>
  );
}

function Bars({ title, rows, max }: { title: string; rows: { name: string; open: number; risk: number }[]; max: number }) {
  return (
    <section className="card col gap12">
      <span className="t-title">{title}</span>
      {rows.length === 0 && <span className="t-small muted">No open cases.</span>}
      {rows.map((r) => (
        <div key={r.name} className="col gap4">
          <div className="row between t-small"><span>{r.name}</span><span className="muted">{r.open} open{r.risk ? ` · ${r.risk} at risk` : ""}</span></div>
          <div className="track" style={{ display: "flex" }}>
            <span style={{ width: `${(r.risk / max) * 100}%`, background: "var(--danger)", borderRadius: 0 }} />
            <span style={{ width: `${((r.open - r.risk) / max) * 100}%`, background: "var(--brand-primary)", borderRadius: 0 }} />
          </div>
        </div>
      ))}
      <span className="row gap12 t-caption muted"><span className="row gap4"><span style={{ width: 10, height: 10, background: "var(--danger)", borderRadius: 2 }} />at SLA risk</span><span className="row gap4"><span style={{ width: 10, height: 10, background: "var(--brand-primary)", borderRadius: 2 }} />other open</span></span>
    </section>
  );
}

export default function SupervisorPage() {
  return <Suspense><Dashboard /></Suspense>;
}
