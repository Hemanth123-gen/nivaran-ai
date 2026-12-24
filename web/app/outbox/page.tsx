"use client";
// Message log: every notification (WhatsApp / SMS / email, simulated until provider keys exist) and every signed
// department webhook, with delivery status and retries.
import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import Icon from "@/components/Icon";
import StaffShell from "@/components/StaffShell";
import { api, ApiError, fmtDate } from "@/lib/api";

const TONE: Record<string, string> = { sent: "success", pending: "neutral", failed: "warning", dead: "danger" };
const TYPE_ICON: Record<string, string> = { webhook: "external", email: "bell", whatsapp: "send", sms: "send" };

function Log() {
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    const load = () => api("/outbox?limit=100").then(setD).catch((e) => setErr(e instanceof ApiError ? e.message : "Could not load."));
    load();
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, []);
  return (
    <StaffShell title="Message log">
      {err && <div className="notice danger" style={{ marginBottom: 16 }}><Icon name="alert" size={16} />{err}</div>}
      {d && (
        <div className="col gap16">
          <div className="row gap8 wrap">
            {["sent", "pending", "failed", "dead"].map((s) => <span key={s} className={`badge ${TONE[s]}`}>{s}: {d.counts[s] ?? 0}</span>)}
            <span className="badge brand">webhooks received by departments: {d.webhook_receipts}</span>
          </div>
          <div className="notice brand"><Icon name="shield" size={16} />Webhooks are signed (HMAC-SHA256 over timestamp and body) and rejected after 5 minutes. WhatsApp, SMS and email are simulated until provider keys are added. Citizen identities are never shown here.</div>
          <div className="card" style={{ padding: 0, overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr className="t-caption-strong upper muted" style={{ textAlign: "left", background: "var(--bg-subtle)" }}>
                  <th style={{ padding: "10px 16px", width: 120 }}>Channel</th>
                  <th style={{ padding: "10px 16px", width: 150 }}>Case</th>
                  <th style={{ padding: "10px 16px" }}>Message</th>
                  <th style={{ padding: "10px 16px", width: 170 }}>To</th>
                  <th style={{ padding: "10px 16px", width: 150 }}>Status</th>
                </tr>
              </thead>
              <tbody>
                {d.items.length === 0 && <tr><td colSpan={5} className="t-small muted" style={{ padding: 32, textAlign: "center" }}>Nothing sent yet.</td></tr>}
                {d.items.map((a: any) => (
                  <tr key={a.id} style={{ borderTop: "1px solid var(--border)" }} className="t-small">
                    <td style={{ padding: "10px 16px" }}><span className="row gap8"><Icon name={TYPE_ICON[a.type] ?? "send"} size={16} />{a.type}</span></td>
                    <td style={{ padding: "10px 16px" }}>{a.citizen_ref ? <Link href={`/officer/case/${a.citizen_ref}`}>{a.citizen_ref}</Link> : "—"}</td>
                    <td style={{ padding: "10px 16px" }}>
                      <div>{a.message ?? a.event}</div>
                      {a.last_error && <div className="t-caption" style={{ color: "var(--danger)" }}>{a.last_error}</div>}
                    </td>
                    <td style={{ padding: "10px 16px" }} className="secondary">{a.target}</td>
                    <td style={{ padding: "10px 16px" }}>
                      <span className={`badge ${TONE[a.status]}`}>{a.status}</span>
                      <div className="t-caption muted">{a.sent_at ? fmtDate(a.sent_at) : fmtDate(a.created_at)}{a.attempts > 1 ? ` · ${a.attempts} tries` : ""}</div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </StaffShell>
  );
}

export default function OutboxPage() {
  return <Suspense><Log /></Suspense>;
}
