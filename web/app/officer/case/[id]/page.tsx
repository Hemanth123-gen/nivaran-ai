"use client";
// Case detail for staff: complaint, AI assessment with its evidence, decision panel, audit trail and agent trace.
import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import Icon from "@/components/Icon";
import StaffShell, { priorityTone, statusTone } from "@/components/StaffShell";
import { api, ApiError, dueIn, fmtDate, getSession } from "@/lib/api";

const TRANSITIONS: Record<string, string[]> = {
  Submitted: ["Under Review", "Routed"], "Under Review": ["Routed", "In Progress"], Routed: ["In Progress", "Under Review"],
  "In Progress": ["Resolved", "Under Review"], Resolved: [], Reopened: ["In Progress", "Under Review"], Closed: [],
};
const ROLE_TARGETS: Record<string, string[]> = {
  reviewer: ["Under Review", "Routed", "In Progress", "Resolved"], officer: ["In Progress", "Resolved"],
  supervisor: ["Under Review", "Routed", "In Progress", "Resolved"], admin: ["Under Review", "Routed", "In Progress", "Resolved"],
};
const STEP_TITLES: Record<string, string> = {
  load: "Load case", privacy_shield: "Privacy shield", retrieve_similar_cases: "Case memory", intake_agent: "AI understanding",
  duplicate_detection: "Duplicate check", priority: "Priority", policy_gate: "Policy gate", action_agent: "Action", sla_score: "SLA risk",
};

function CaseView() {
  const { id } = useParams<{ id: string }>();
  const [c, setC] = useState<any>(null);
  const [audit, setAudit] = useState<any[]>([]);
  const [trace, setTrace] = useState<any>(null);
  const [cats, setCats] = useState<any[]>([]);
  const [depts, setDepts] = useState<any[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [categoryId, setCategoryId] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const role = (typeof window !== "undefined" ? getSession()?.role : undefined) ?? "officer";

  const load = useCallback(async () => {
    try {
      const g = await api(`/grievances/${id}`);
      setC(g);
      setCategoryId((v) => v || g.category_id || g.draft?.suggested_category_id || "");
      const [a, t] = await Promise.all([api<any[]>(`/audit?grievance_id=${id}`), api(`/grievances/${id}/trace`)]);
      setAudit(a); setTrace(t); setErr(null);
    } catch (e) {
      setErr(e instanceof ApiError ? `${e.rule ? e.rule + ": " : ""}${e.message}` : "Could not load the case.");
    }
  }, [id]);
  useEffect(() => {
    load();
    api<any[]>("/categories").then(setCats).catch(() => {});
    api<any[]>("/departments").then(setDepts).catch(() => {});
  }, [load]);

  const run = async (label: string, fn: () => Promise<any>) => {
    setBusy(true); setErr(null); setMsg(null);
    try { await fn(); setMsg(label); setNote(""); await load(); }
    catch (e) { setErr(e instanceof ApiError ? `${e.rule ? e.rule + ": " : ""}${e.message}` : "Action failed."); await load(); }
    finally { setBusy(false); }
  };

  const route = () => run("Case routed. The department and the citizen were notified.", async () => {
    const a = await api(`/grievances/${id}/assignment`, { method: "PATCH", body: { category_id: categoryId || null, department_id: departmentId || null, note: note || null, version: c.version } });
    await api(`/grievances/${id}/status`, { method: "PATCH", body: { status: "Routed", note: note || null, version: a.version } });
  });
  const setStatus = (status: string) => run(`Status set to ${status}.`, () =>
    api(`/grievances/${id}/status`, { method: "PATCH", body: { status, note: note || null, version: c.version } }));
  const link = (dupId: string, similarity: number) => run("Linked into one incident.", () =>
    api("/incidents/link", { method: "POST", body: { grievance_id: id, duplicate_of: dupId, similarity } }));

  if (!c) return <StaffShell title="Case">{err ? <div className="notice danger"><Icon name="alert" size={16} />{err}</div> : <div className="skeleton" style={{ height: 320 }} />}</StaffShell>;

  const cat = cats.find((x) => x.category_id === categoryId);
  const canRoute = ["reviewer", "supervisor", "admin"].includes(role) && ["Submitted", "Under Review", "Reopened"].includes(c.status);
  const nextStatuses = (TRANSITIONS[c.status] ?? []).filter((s) => (ROLE_TARGETS[role] ?? []).includes(s) && s !== "Routed");
  const run0 = (trace?.runs ?? []).filter((r: any) => r.kind === "pipeline").slice(-1)[0];
  // Weak matches are noise, not evidence. (Offline embeddings cannot match Marathi/Hindi text to the English history.)
  const allEvidence: any[] = c.draft?.evidence ?? [];
  const evidence = allEvidence.filter((e) => e.similarity >= 0.3);
  const dups: any[] = c.draft?.duplicate_suggestions ?? [];
  const flags: string[] = c.draft?.safety_flags ?? [];

  return (
    <StaffShell title={c.citizen_ref}>
      <Link href="/officer" className="row gap4 t-small" style={{ marginBottom: 12 }}><Icon name="chevL" size={16} />Back to queue</Link>
      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) 360px", gap: 20, alignItems: "start" }}>
        <div className="col gap16">
          <section className="card col gap12">
            <div className="row gap8 wrap">
              <span className={`badge ${statusTone(c.status)}`}>{c.status}</span>
              {c.priority_label && <span className={`badge ${priorityTone(c.priority_label)}`}>{c.priority_label}</span>}
              {c.escalated && <span className="badge danger">Escalated</span>}
              {c.sensitive && <span className="badge danger">Sensitive · human only</span>}
              {c.anonymous && <span className="badge neutral"><Icon name="eyeoff" size={12} />Identity hidden</span>}
              {c.incident_ref && <span className="badge warning">{c.incident_ref} · {c.incident_size} reports</span>}
              <span className="t-caption muted">{fmtDate(c.created_at)} · {c.channel} · {c.language}</span>
            </div>
            <p className="t-body" style={{ margin: 0 }}>{c.text}</p>
            {c.english_text && c.english_text !== c.text && <p className="t-small secondary" style={{ margin: 0 }}><span className="badge ai">English</span> {c.english_text}</p>}
            <div className="row gap16 wrap t-small secondary">
              {(c.locality || c.taluka) && <span className="row gap4"><Icon name="pin" size={16} />{[c.locality, c.taluka].filter(Boolean).join(", ")}</span>}
              {c.department && <span className="row gap4"><Icon name="users" size={16} />{c.department}</span>}
              {c.sla_due_at && <span className="row gap4"><Icon name="clock" size={16} />{dueIn(c.sla_due_at)}</span>}
            </div>
          </section>

          <section className="card col gap12" style={{ borderColor: "var(--ai-soft)" }}>
            <div className="row between"><span className="t-title row gap8"><Icon name="spark" color="var(--ai)" />AI assessment</span><span className="badge ai">AI-generated · verify</span></div>
            {c.gate_decision ? (
              <>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))", gap: 12 }}>
                  <Metric label="Suggested category" value={c.draft?.suggested_category_id ?? "—"} />
                  <Metric label="Confidence" value={c.classification_confidence != null ? `${Math.round(c.classification_confidence * 100)}%` : "—"} />
                  <Metric label="Priority score" value={c.priority_score != null ? c.priority_score.toFixed(2) : "—"} />
                  <Metric label="SLA breach risk" value={c.breach_risk != null ? `${Math.round(c.breach_risk * 100)}%` : "—"} />
                </div>
                <div className={`notice ${c.gate_decision === "ai_path" ? "ai" : "brand"}`}><Icon name="shield" size={16} />
                  <span><strong>Policy gate: {c.gate_decision === "ai_path" ? "AI may route" : "sent to a person"}.</strong> {c.gate_reason}</span></div>
                {c.draft?.sla_drivers && <div className="t-small secondary"><strong>SLA drivers:</strong> {c.draft.sla_drivers}</div>}
                {flags.length > 0 && <div className="row gap8 wrap">{flags.map((f) => <span key={f} className="badge danger">{f}</span>)}</div>}
                {evidence.length > 0 && (
                  <div className="col gap8">
                    <span className="t-caption-strong upper muted">Evidence: similar past cases</span>
                    {evidence.slice(0, 3).map((e) => (
                      <div key={e.id} className="row gap12 t-small" style={{ alignItems: "flex-start", padding: 10, background: "var(--bg-subtle)", borderRadius: 8 }}>
                        <span className="badge neutral">{Math.round(e.similarity * 100)}%</span>
                        <span className="col grow" style={{ gap: 2 }}>
                          <span><strong>{e.id}</strong> · {e.category_id}{e.days != null ? ` · resolved in ${e.days} d` : " · not resolved"}</span>
                          {e.resolution && <span className="secondary">{e.resolution}</span>}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
                {evidence.length === 0 && allEvidence.length > 0 && (
                  <span className="t-caption muted">No close past cases (best match {Math.round(Math.max(...allEvidence.map((e) => e.similarity)) * 100)}%). Past records are in English; cross-language matching needs the multilingual embedding model.</span>
                )}
                {dups.length > 0 && (
                  <div className="col gap8">
                    <span className="t-caption-strong upper muted">Possible duplicates (not linked automatically)</span>
                    {dups.map((d) => (
                      <div key={d.id} className="row between t-small" style={{ padding: 10, background: "var(--warning-soft)", borderRadius: 8 }}>
                        <span><Link href={`/officer/case/${d.id}`}>{d.ref}</Link> · similarity {Math.round(d.similarity * 100)}%</span>
                        {["reviewer", "supervisor", "admin"].includes(role) && <button className="btn sm secondary" disabled={busy} onClick={() => link(d.id, d.similarity)}>Link as one incident</button>}
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : <span className="t-small muted">The agents have not assessed this case yet.</span>}
          </section>

          <section className="card col gap12">
            <span className="t-title">Audit trail</span>
            <ol className="col gap8" style={{ listStyle: "none", padding: 0, margin: 0 }}>
              {audit.map((a) => (
                <li key={a.id} className="row gap12 t-small" style={{ alignItems: "flex-start", padding: "8px 0", borderTop: "1px solid var(--border)" }}>
                  <span className={`badge ${a.action === "change_refused" ? "danger" : a.actor_type === "AI_SYSTEM" ? "ai" : a.actor_type === "CITIZEN" ? "brand" : "neutral"}`} style={{ minWidth: 64, justifyContent: "center" }}>
                    {a.actor_type === "AI_SYSTEM" ? "AI" : a.actor_type === "CITIZEN" ? "Citizen" : "Officer"}
                  </span>
                  <span className="col grow" style={{ gap: 2 }}>
                    <span><strong>{a.action.replaceAll("_", " ")}</strong>{a.payload?.to_status ? ` → ${a.payload.to_status}` : ""}{a.rule ? <span className="muted"> · {a.rule}</span> : null}</span>
                    {a.reasoning && <span className="secondary">{a.reasoning}</span>}
                    <span className="t-caption muted">{fmtDate(a.created_at)} · {a.actor}{a.confidence != null ? ` · confidence ${Math.round(a.confidence * 100)}%` : ""}{a.model ? ` · ${a.model}` : ""} · #{a.row_hash?.slice(0, 8)}</span>
                  </span>
                </li>
              ))}
            </ol>
          </section>
        </div>

        <div className="col gap16" style={{ position: "sticky", top: 84 }}>
          <section className="card col gap12">
            <span className="t-title">Decision</span>
            {msg && <div className="notice info"><Icon name="check" size={16} />{msg}</div>}
            {err && <div className="notice danger"><Icon name="alert" size={16} />{err}</div>}
            {canRoute && (
              <>
                <div className="field">
                  <label htmlFor="cat">Category</label>
                  <select id="cat" className="select" value={categoryId} onChange={(e) => { setCategoryId(e.target.value); setDepartmentId(""); }}>
                    <option value="">Choose…</option>
                    {cats.map((x) => <option key={x.category_id} value={x.category_id}>{x.category_id} {x.category} — {x.subcategory}{x.sensitive ? " (sensitive)" : ""}</option>)}
                  </select>
                  {cat && <span className="t-caption muted">SLA {cat.sla_days} d · default {cat.default_priority}{c.draft?.suggested_category_id && categoryId !== c.draft.suggested_category_id ? " · overrides the AI suggestion" : ""}</span>}
                </div>
                <div className="field">
                  <label htmlFor="dep">Department</label>
                  <select id="dep" className="select" value={departmentId} onChange={(e) => setDepartmentId(e.target.value)}>
                    <option value="">{cat ? `From category: ${cat.responsible_department}` : "From category"}</option>
                    {depts.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_id} {d.department_name}</option>)}
                  </select>
                </div>
              </>
            )}
            <div className="field">
              <label htmlFor="note">Note (saved in the audit trail)</label>
              <textarea id="note" className="textarea" value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} />
            </div>
            {canRoute && <button className="btn block" disabled={busy || !categoryId} onClick={route}><Icon name="send" />Approve &amp; route</button>}
            {nextStatuses.map((s) => (
              <button key={s} className={`btn block ${s === "Resolved" ? "" : "secondary"}`} disabled={busy} onClick={() => setStatus(s)}>Mark {s}</button>
            ))}
            {!canRoute && nextStatuses.length === 0 && <span className="t-small muted">No action available for your role at status “{c.status}”.</span>}
          </section>

          {run0 && (
            <section className="card col gap8">
              <div className="row between"><span className="t-title">Agent trace</span><span className="t-caption muted">{run0.total_ms} ms</span></div>
              {(run0.spans as any[]).map((s, i) => (
                <details key={i} className="t-small" style={{ borderTop: "1px solid var(--border)", paddingTop: 6 }}>
                  <summary className="row between" style={{ cursor: "pointer" }}>
                    <span className="row gap8"><Icon name={s.error ? "alert" : "check"} size={14} color={s.error ? "var(--danger)" : "var(--success)"} />{STEP_TITLES[s.name] ?? s.name}</span>
                    <span className="t-caption muted">{s.ms} ms</span>
                  </summary>
                  <pre className="t-caption" style={{ whiteSpace: "pre-wrap", background: "var(--bg-subtle)", padding: 8, borderRadius: 6, margin: "6px 0" }}>{JSON.stringify(s.error ? { error: s.error } : s.output, null, 1)}</pre>
                </details>
              ))}
              <span className="t-caption muted">Trace {run0.trace_id.slice(0, 12)} · {run0.status}</span>
            </section>
          )}
        </div>
      </div>
    </StaffShell>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="col" style={{ gap: 2, padding: 10, background: "var(--bg-subtle)", borderRadius: 8 }}>
      <span className="t-caption muted">{label}</span>
      <span className="t-body-strong">{value}</span>
    </div>
  );
}

export default function CasePage() {
  return <Suspense><CaseView /></Suspense>;
}
