"use client";
// "Behind your words": the agent steps for a complaint, lighting up as they finish, with timings.
import Icon from "./Icon";

export const STEPS: { key: string; title: string; sub: string }[] = [
  { key: "entry", title: "Entry", sub: "Complaint received" },
  { key: "privacy_shield", title: "Privacy shield", sub: "Phone, Aadhaar, email masked" },
  { key: "retrieve_similar_cases", title: "Case memory", sub: "Similar past cases found" },
  { key: "intake_agent", title: "AI understanding", sub: "Category, place, urgency" },
  { key: "duplicate_detection", title: "Duplicate check", sub: "Same issue nearby, last 72 h" },
  { key: "priority", title: "Priority", sub: "Severity, urgency, people affected, SLA risk" },
  { key: "policy_gate", title: "Policy gate", sub: "Rules decide: AI or a person" },
  { key: "action_agent", title: "Action", sub: "Routed, work order, message sent" },
];

export type StepState = { name: string; ms?: number; output?: Record<string, any> };

export default function PipelinePanel({ steps, active, compact = false }: { steps: StepState[]; active: boolean; compact?: boolean }) {
  const done = new Map(steps.map((s) => [s.name, s]));
  const allDone = done.has("action_agent");
  const firstPending = STEPS.find((s) => s.key !== "entry" && !done.has(s.key))?.key;
  return (
    <section className="card tight col gap12" aria-label="Behind your words">
      <div className="row between">
        <span className="t-caption-strong upper muted">Behind your words</span>
        {allDone && <span className="t-caption muted">{Math.round(steps.reduce((a, s) => a + (s.ms ?? 0), 0))} ms</span>}
      </div>
      <ol className="col gap4" style={{ listStyle: "none", margin: 0, padding: 0 }}>
        {STEPS.map((s, i) => {
          const d = s.key === "entry" ? (active || steps.length > 0) : done.has(s.key);
          const now = active && !d && s.key === firstPending;
          const out = done.get(s.key)?.output;
          return (
            <li key={s.key} className="row gap12" style={{ padding: "6px 8px", borderRadius: 8, background: now ? "var(--warning-soft)" : d ? "var(--success-soft)" : "transparent" }}>
              <span style={{ width: 22, height: 22, borderRadius: 999, display: "grid", placeItems: "center", flex: "none",
                background: d ? "var(--success)" : now ? "var(--warning)" : "var(--bg-subtle)", color: d || now ? "#fff" : "var(--text-muted)", fontSize: 12, fontWeight: 600 }}>
                {d ? <Icon name="check" size={14} /> : i + 1}
              </span>
              <span className="col grow" style={{ gap: 0 }}>
                <span className="t-small-strong">{s.title}</span>
                {!compact && <span className="t-caption muted">{detail(s.key, out) ?? s.sub}</span>}
              </span>
              {done.get(s.key)?.ms !== undefined && <span className="t-caption muted">{done.get(s.key)!.ms} ms</span>}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function detail(key: string, out?: Record<string, any>): string | null {
  if (!out) return null;
  if (key === "privacy_shield") {
    const n = Object.values(out.masked ?? {}).reduce((a: number, b: any) => a + Number(b), 0);
    return n ? `${n} personal detail(s) masked before AI` : "Nothing personal to mask";
  }
  if (key === "intake_agent" && out.category_id) return `${out.category_id} · confidence ${Math.round(out.confidence * 100)}%`;
  if (key === "duplicate_detection") return out.found?.length ? `${out.found.length} similar open complaint(s)` : "No duplicate nearby";
  if (key === "priority" && out.label) return `${out.label} · score ${out.score}`;
  if (key === "policy_gate" && out.decision) return out.decision === "ai_path" ? "AI may route this case" : `Sent to a person: ${out.reason}`;
  if (key === "action_agent" && out.status) return `${out.status}${out.department ? ` → ${out.department}` : ""}`;
  return null;
}
