"use client";
import { useRouter } from "next/navigation";
import Icon from "@/components/Icon";
import TopBar from "@/components/TopBar";
import LiveTicker from "@/components/LiveTicker";

const CARDS = [
  { href: "/citizen", icon: "mic", title: "I am a citizen", sub: "Speak or type a complaint in मराठी, हिंदी or English and track it. No sign-in needed." },
  { href: "/login?u=reviewer.patil", icon: "users", title: "Grievance reviewer", sub: "Cases the rules sent to a person: sensitive, unclear or low confidence." },
  { href: "/login?u=officer.water", icon: "shield", title: "Department officer", sub: "Water Supply queue: start work, resolve." },
  { href: "/login?u=supervisor.water", icon: "alert", title: "Supervisor", sub: "SLA risk, escalations, hotspots across talukas." },
];

export default function Home() {
  const router = useRouter();
  return (
    <>
      <TopBar />
      <main className="col gap24" style={{ maxWidth: 960, margin: "0 auto", padding: "48px 20px 80px" }}>
        <div className="col gap8">
          <span className="badge brand" style={{ alignSelf: "flex-start" }}>Nanded district · MVP</span>
          <h1 className="t-display" style={{ margin: 0 }}>Every complaint heard, routed and tracked.</h1>
          <p className="t-body secondary" style={{ margin: 0, maxWidth: 640 }}>
            AI understands the complaint, finds duplicates and predicts SLA risk. Code rules decide what the AI may do;
            sensitive cases always go to a person. Every step is logged.
          </p>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 16 }}>
          {CARDS.map((c) => (
            <button key={c.href} className="card col gap12" style={{ textAlign: "left", cursor: "pointer" }}
              onClick={() => router.push(c.href)}>
              <span style={{ width: 40, height: 40, borderRadius: 10, background: "var(--brand-primary-soft)", color: "var(--brand-primary)", display: "grid", placeItems: "center" }}>
                <Icon name={c.icon} />
              </span>
              <span className="t-title">{c.title}</span>
              <span className="t-small secondary">{c.sub}</span>
            </button>
          ))}
        </div>
        <div className="notice brand"><Icon name="shield" size={16} />Staff sign in with a password and a one-time code; citizens can file without an account and track with a private link, or sign in with their phone. Demo build: one-time codes are shown on screen instead of SMS.</div>
      </main>
      <LiveTicker />
    </>
  );
}
