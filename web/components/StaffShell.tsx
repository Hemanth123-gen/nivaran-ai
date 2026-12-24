"use client";
// Layout for staff screens: sidebar with queue counts, header with the signed-in account, live ticker.
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import Icon from "./Icon";
import LiveTicker from "./LiveTicker";
import { AccountMenu, Logo, useSession } from "./TopBar";
import { api, isStaff } from "@/lib/api";

export function priorityTone(p?: string | null) {
  return p === "CRITICAL" || p === "HIGH" ? "danger" : p === "MEDIUM" ? "warning" : "neutral";
}
export function statusTone(s?: string) {
  return s === "Resolved" || s === "Closed" ? "success" : s === "Reopened" || s === "Under Review" ? "warning" : s === "Submitted" ? "neutral" : "info";
}

export default function StaffShell({ title, children }: { title: string; children: React.ReactNode }) {
  const s = useSession();
  const [k, setK] = useState<any>(null);
  const path = usePathname();
  const router = useRouter();
  const q = useSearchParams().get("queue") ?? "human_review";
  const staff = isStaff(s ?? null);
  useEffect(() => {
    if (s === undefined) return;
    if (!staff) { router.replace(`/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}`); return; }
    const load = () => api("/stats/dashboard").then((d) => setK(d.kpis)).catch(() => {});
    load();
    const id = setInterval(load, 10000);
    return () => clearInterval(id);
  }, [s, staff, router]);
  if (!staff) return <div className="skeleton" style={{ height: "100vh" }} />;
  const items = [
    { href: "/officer?queue=human_review", key: "human_review", label: "Needs review", icon: "users", n: k?.human_review },
    { href: "/officer?queue=ai_handled", key: "ai_handled", label: "AI-routed", icon: "spark", n: k?.ai_handled },
    { href: "/officer?queue=escalated", key: "escalated", label: "Escalated", icon: "alert", n: k?.escalated },
    { href: "/officer?queue=all", key: "all", label: "All cases", icon: "search", n: undefined },
  ];
  const onSup = path.startsWith("/supervisor");
  return (
    <div style={{ display: "grid", gridTemplateColumns: "212px minmax(0, 1fr)", minHeight: "100vh" }}>
      <aside className="col gap16" style={{ background: "var(--bg-surface)", borderRight: "1px solid var(--border)", padding: 16, position: "sticky", top: 0, height: "100vh" }}>
        <div style={{ padding: "6px 4px 10px" }}><Logo /></div>
        <nav className="col gap4" aria-label="Queues">
          {items.map((it) => {
            const active = path.startsWith("/officer") && q === it.key;
            return (
              <Link key={it.key} href={it.href} className="row between t-small" aria-current={active ? "page" : undefined}
                style={{ padding: "8px 10px", borderRadius: 8, background: active ? "var(--brand-primary-soft)" : "transparent", color: active ? "var(--brand-primary)" : "var(--text)", fontWeight: active ? 600 : 400 }}>
                <span className="row gap8"><Icon name={it.icon} size={18} />{it.label}</span>
                {it.n !== undefined && <span className={`badge ${it.key === "escalated" && it.n > 0 ? "danger" : "neutral"}`}>{it.n}</span>}
              </Link>
            );
          })}
          <Link href="/supervisor" className="row gap8 t-small" aria-current={onSup ? "page" : undefined}
            style={{ padding: "8px 10px", borderRadius: 8, background: onSup ? "var(--brand-primary-soft)" : "transparent", color: onSup ? "var(--brand-primary)" : "var(--text)", fontWeight: onSup ? 600 : 400 }}>
            <Icon name="clock" size={18} />SLA dashboard
          </Link>
          <Link href="/outbox" className="row gap8 t-small" aria-current={path.startsWith("/outbox") ? "page" : undefined}
            style={{ padding: "8px 10px", borderRadius: 8, background: path.startsWith("/outbox") ? "var(--brand-primary-soft)" : "transparent", color: path.startsWith("/outbox") ? "var(--brand-primary)" : "var(--text)", fontWeight: path.startsWith("/outbox") ? 600 : 400 }}>
            <Icon name="bell" size={18} />Message log
          </Link>
        </nav>
        <div className="grow" />
        {s && (
          <div className="col gap4 card tight">
            <span className="t-small-strong">{s.name}</span>
            <span className="t-caption muted">{s.role}{s.department ? ` · ${s.department}` : ""}</span>
          </div>
        )}
      </aside>
      <div className="col" style={{ gap: 0, minWidth: 0 }}>
        <header className="row between" style={{ height: 60, padding: "0 24px", background: "var(--bg-surface)", borderBottom: "1px solid var(--border)", position: "sticky", top: 0, zIndex: 5 }}>
          <h1 className="t-title">{title}</h1>
          <AccountMenu />
        </header>
        <main style={{ padding: 24, paddingBottom: 72 }}>{children}</main>
      </div>
      <LiveTicker />
    </div>
  );
}
