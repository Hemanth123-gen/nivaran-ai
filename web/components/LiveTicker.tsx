"use client";
// Live feed along the bottom of every screen: each action in the system, as it happens (server-sent events).
import { useEffect, useState } from "react";
import { API } from "@/lib/api";

type Ev = { id: number; action: string; actor_type: string; status?: string; citizen_ref?: string; department_id?: string; sensitive?: boolean };

const WORDS: Record<string, string> = {
  submitted: "New complaint", ai_assessed: "AI assessed", status_changed: "Status", assignment_changed: "Assigned",
  incident_linked: "Linked to incident", escalated: "Escalated to supervisor", disputed: "Citizen disputed",
  confirmed_fixed: "Citizen confirmed fix", change_refused: "Blocked by rules", auto_closed: "Auto-closed",
};

export default function LiveTicker() {
  const [events, setEvents] = useState<Ev[]>([]);
  const [online, setOnline] = useState(false);
  useEffect(() => {
    const es = new EventSource(`${API}/events`);
    es.onopen = () => setOnline(true);
    es.onerror = () => setOnline(false);
    es.onmessage = (m) => setEvents((prev) => [JSON.parse(m.data) as Ev, ...prev].slice(0, 8));
    return () => es.close();
  }, []);
  return (
    <footer className="row gap16" style={{ position: "fixed", bottom: 0, left: 0, right: 0, height: 36, padding: "0 16px", background: "var(--bg-surface)",
      borderTop: "1px solid var(--border)", overflow: "hidden", zIndex: 20 }} aria-live="polite">
      <span className="row gap4 t-caption-strong" style={{ color: online ? "var(--success)" : "var(--text-muted)", flex: "none" }}>
        <span style={{ width: 8, height: 8, borderRadius: 99, background: online ? "var(--success)" : "var(--border)" }} />
        LIVE
      </span>
      <div className="row gap16" style={{ whiteSpace: "nowrap", overflow: "hidden" }}>
        {events.length === 0 && <span className="t-caption muted">Waiting for activity…</span>}
        {events.map((e) => (
          <span key={e.id} className="row gap4 t-caption">
            <span className={`badge ${e.actor_type === "AI_SYSTEM" ? "ai" : e.action === "change_refused" ? "danger" : "neutral"}`}>{e.actor_type === "AI_SYSTEM" ? "AI" : e.actor_type.toLowerCase()}</span>
            <strong>{e.citizen_ref ?? ""}</strong>
            <span className="secondary">{WORDS[e.action] ?? e.action}{e.status ? `: ${e.status}` : ""}</span>
          </span>
        ))}
      </div>
    </footer>
  );
}
