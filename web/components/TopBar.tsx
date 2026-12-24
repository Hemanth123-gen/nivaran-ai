"use client";
// Header with the product name and the signed-in account (or a sign-in link).
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Session, getSession, isStaff, setSession } from "@/lib/api";

export const HOME: Record<string, string> = { citizen: "/citizen", reviewer: "/officer", officer: "/officer", supervisor: "/supervisor", admin: "/supervisor" };

export function Logo() {
  return (
    <Link href="/" className="row gap8" style={{ color: "var(--text)" }}>
      <span style={{ width: 28, height: 28, borderRadius: 8, background: "var(--brand-primary)", display: "grid", placeItems: "center", color: "#fff", fontWeight: 700 }}>न</span>
      <span className="t-body-strong">Nivaran AI</span>
    </Link>
  );
}

export function useSession(): Session | null | undefined {
  const [s, setS] = useState<Session | null | undefined>(undefined); // undefined = not read yet
  useEffect(() => {
    const read = () => setS(getSession());
    read();
    window.addEventListener("nivaran-session", read);
    window.addEventListener("storage", read);
    return () => { window.removeEventListener("nivaran-session", read); window.removeEventListener("storage", read); };
  }, []);
  return s;
}

export function AccountMenu() {
  const router = useRouter();
  const s = useSession();
  if (s === undefined) return null;
  if (!s) return <Link className="btn secondary sm" href="/login">Staff sign in</Link>;
  return (
    <div className="row gap12">
      <span className="col" style={{ gap: 0, textAlign: "right" }}>
        <span className="t-small-strong">{s.name}</span>
        <span className="t-caption muted">{isStaff(s) ? `${s.role}${s.department ? ` · ${s.department}` : ""}` : "signed in with phone"}</span>
      </span>
      <button className="btn ghost sm" onClick={() => { setSession(null); router.push("/"); }}>Sign out</button>
    </div>
  );
}

export default function TopBar({ right }: { right?: React.ReactNode }) {
  return (
    <header className="row between" style={{ height: 60, padding: "0 20px", background: "var(--bg-surface)", borderBottom: "1px solid var(--border)", position: "sticky", top: 0, zIndex: 10 }}>
      <Logo />
      <div className="row gap16">{right}<AccountMenu /></div>
    </header>
  );
}
