"use client";
// Track a complaint by its reference: status steps, timeline, and — once resolved — confirm the fix or dispute it.
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import Icon from "@/components/Icon";
import LiveTicker from "@/components/LiveTicker";
import TopBar from "@/components/TopBar";
import { api, ApiError, dueIn, fmtDate, getTrack, saveTrack } from "@/lib/api";
import { Lang, t } from "@/lib/i18n";

const FLOW = ["Submitted", "Routed", "In Progress", "Resolved", "Closed"];
const EVENT_WORDS: Record<string, string> = {
  submitted: "Complaint received", ai_assessed: "Checked by AI", status_changed: "Status changed", assignment_changed: "Assigned to department",
  incident_linked: "Grouped with similar reports", escalated: "Raised to a senior officer", disputed: "You said it is not fixed",
  confirmed_fixed: "You confirmed the fix", auto_closed: "Closed automatically after 7 days",
};

function TrackView() {
  const { ref } = useParams<{ ref: string }>();
  const linkToken = useSearchParams().get("t");
  const refNo = decodeURIComponent(ref).toUpperCase();
  const [track, setTrack] = useState<string | null>(null);
  useEffect(() => { const tok = linkToken ?? getTrack(refNo); if (tok) { saveTrack(refNo, tok); } setTrack(tok ?? ""); }, [linkToken, refNo]);
  const [c, setC] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [disputing, setDisputing] = useState(false);
  const [busy, setBusy] = useState(false);
  const lang: Lang = (c?.language as Lang) ?? "en";

  const load = useCallback(() => {
    if (track === null) return;
    api(`/grievances/${refNo}`, { citizen: true, track }).then(setC).catch((e) => setErr(e instanceof ApiError && e.status === 404 ? "We could not open this complaint. Use the tracking link from your confirmation screen, or sign in with the phone number you used." : "Could not load the complaint."));
  }, [refNo, track]);
  useEffect(() => { load(); const id = setInterval(load, 5000); return () => clearInterval(id); }, [load]);

  const act = async (path: string, body?: unknown) => {
    setBusy(true);
    try { setC({ ...(await api(path, { method: "POST", citizen: true, track, body })), timeline: c.timeline }); load(); setDisputing(false); }
    catch (e) { setErr(e instanceof ApiError ? e.message : "Something went wrong."); }
    finally { setBusy(false); }
  };

  const stepIndex = c ? (c.status === "Under Review" ? 0 : c.status === "Reopened" ? 2 : FLOW.indexOf(c.status)) : -1;

  return (
    <>
      <TopBar />
      <main className="col gap16" style={{ maxWidth: 640, margin: "0 auto", padding: "24px 16px 96px" }}>
        {err && <div className="notice danger"><Icon name="alert" size={16} />{err}</div>}
        {!c && !err && <div className="skeleton" style={{ height: 240 }} />}
        {c && (
          <>
            <div className="col gap4">
              <span className="t-caption muted upper">Complaint</span>
              <h1 className="t-h1">{c.citizen_ref}</h1>
              <span className="row gap8 wrap">
                <span className={`badge ${c.status === "Closed" || c.status === "Resolved" ? "success" : c.status === "Reopened" ? "warning" : "info"}`}>{c.status}</span>
                {c.escalated && <span className="badge danger">Escalated</span>}
                {c.incident_ref && <span className="badge warning">{c.incident_ref} · {c.incident_size} reports</span>}
                {c.anonymous && <span className="badge neutral"><Icon name="eyeoff" size={12} /> Anonymous</span>}
              </span>
            </div>

            <div className="card col gap16">
              <ol className="row" style={{ listStyle: "none", padding: 0, margin: 0, gap: 0 }} aria-label="Progress">
                {FLOW.map((s, i) => (
                  <li key={s} className="col grow" style={{ alignItems: "center", gap: 6 }}>
                    <span style={{ width: 24, height: 24, borderRadius: 99, display: "grid", placeItems: "center", background: i <= stepIndex ? "var(--success)" : "var(--bg-subtle)", color: i <= stepIndex ? "#fff" : "var(--text-muted)", fontSize: 12, fontWeight: 600 }}>
                      {i <= stepIndex ? <Icon name="check" size={14} /> : i + 1}
                    </span>
                    <span className="t-caption" style={{ textAlign: "center", fontWeight: i === stepIndex ? 600 : 400 }}>{s === "Submitted" && c.status === "Under Review" ? "Under review" : s}</span>
                  </li>
                ))}
              </ol>
              <hr className="divider" />
              <p className="t-body" style={{ margin: 0 }}>{c.text}</p>
              <div className="row gap16 wrap t-small secondary">
                {c.department && <span className="row gap4"><Icon name="users" size={16} />{c.department}</span>}
                {(c.taluka || c.locality) && <span className="row gap4"><Icon name="pin" size={16} />{[c.locality, c.taluka].filter(Boolean).join(", ")}</span>}
                {c.sla_due_at && !["Resolved", "Closed"].includes(c.status) && <span className="row gap4"><Icon name="clock" size={16} />{dueIn(c.sla_due_at)}</span>}
              </div>
            </div>

            {c.status === "Resolved" && (
              <div className="card col gap12" style={{ borderColor: "var(--success)" }}>
                <span className="t-title">{t("fixedQ", lang)}</span>
                {!disputing ? (
                  <div className="row gap8">
                    <button className="btn" disabled={busy} onClick={() => act(`/grievances/${c.citizen_ref}/confirm`)}><Icon name="check" />{t("confirmFix", lang)}</button>
                    <button className="btn secondary" disabled={busy} onClick={() => setDisputing(true)}>{t("dispute", lang)}</button>
                  </div>
                ) : (
                  <div className="col gap8">
                    <span className="t-caption muted">{t("disputeSub", lang)}</span>
                    <textarea className="textarea" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={1000} aria-label="Reason" />
                    <div className="row gap8">
                      <button className="btn danger" disabled={busy || reason.trim().length < 3} onClick={() => act(`/grievances/${c.citizen_ref}/dispute`, { reason })}>{t("send", lang)}</button>
                      <button className="btn ghost" onClick={() => setDisputing(false)}>Cancel</button>
                    </div>
                  </div>
                )}
              </div>
            )}

            <div className="card col gap12">
              <span className="t-caption-strong upper muted">Timeline</span>
              <ol className="col gap12" style={{ listStyle: "none", padding: 0, margin: 0 }}>
                {(c.timeline ?? []).slice().reverse().map((e: any, i: number) => (
                  <li key={i} className="row gap12" style={{ alignItems: "flex-start" }}>
                    <span style={{ width: 8, height: 8, marginTop: 6, borderRadius: 99, background: e.by === "AI_SYSTEM" ? "var(--ai)" : "var(--brand-primary)", flex: "none" }} />
                    <span className="col grow" style={{ gap: 0 }}>
                      <span className="t-small-strong">{EVENT_WORDS[e.action] ?? e.action}{e.status ? `: ${e.status}` : ""}</span>
                      <span className="t-caption muted">{fmtDate(e.at)} · {e.by === "AI_SYSTEM" ? "AI assistant" : e.by === "CITIZEN" ? "You" : "Official"}</span>
                    </span>
                  </li>
                ))}
              </ol>
            </div>
          </>
        )}
      </main>
      <LiveTicker />
    </>
  );
}

export default function Track() {
  return <Suspense><TrackView /></Suspense>;
}
