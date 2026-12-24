"use client";
// Sign in. Staff: username + password, then a one-time code (MFA). Citizen: phone number, then a one-time code.
// In the local demo (OTP_DELIVERY=screen) the API returns the code and it is shown here; in production it is sent by SMS.
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import Icon from "@/components/Icon";
import TopBar, { HOME } from "@/components/TopBar";
import { api, ApiError, DEMO_ACCOUNTS, setSession } from "@/lib/api";

function Login() {
  const params = useSearchParams();
  const router = useRouter();
  const [tab, setTab] = useState<"staff" | "citizen">(params.get("as") === "citizen" ? "citizen" : "staff");
  const [username, setUsername] = useState(params.get("u") ?? "");
  const [password, setPassword] = useState("");
  const [phone, setPhone] = useState("");
  const [challenge, setChallenge] = useState<{ challenge_id: string; demo_code?: string } | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const go = async (fn: () => Promise<void>) => {
    setBusy(true); setErr(null);
    try { await fn(); } catch (e) { setErr(e instanceof ApiError ? e.message : "Could not reach the server."); } finally { setBusy(false); }
  };
  const start = () => go(async () => {
    const ch = tab === "staff"
      ? await api("/auth/staff/login", { method: "POST", body: { username, password } })
      : await api("/auth/citizen/otp", { method: "POST", body: { phone } });
    setChallenge(ch); setCode("");
  });
  const verify = () => go(async () => {
    const r = await api(`/auth/${tab}/verify`, { method: "POST", body: { challenge_id: challenge!.challenge_id, code } });
    setSession({ token: r.token, role: r.role, name: r.name, department: r.department, username: r.username, expiresAt: r.expires_at });
    router.push(params.get("next") ?? HOME[r.role]);
  });

  return (
    <>
      <TopBar />
      <main className="col gap16" style={{ maxWidth: 420, margin: "0 auto", padding: "40px 16px" }}>
        <h1 className="t-h1">Sign in</h1>
        <div className="row gap8" role="tablist">
          {(["staff", "citizen"] as const).map((t) => (
            <button key={t} role="tab" aria-selected={tab === t} className={`btn sm ${tab === t ? "" : "secondary"}`}
              onClick={() => { setTab(t); setChallenge(null); setErr(null); }}>{t === "staff" ? "Staff" : "Citizen (phone)"}</button>
          ))}
        </div>
        <form className="card col gap12" onSubmit={(e) => { e.preventDefault(); challenge ? verify() : start(); }}>
          {!challenge && tab === "staff" && (
            <>
              <div className="field"><label htmlFor="u">Username</label>
                <input id="u" className="input" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} /></div>
              <div className="field"><label htmlFor="p">Password</label>
                <input id="p" className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></div>
            </>
          )}
          {!challenge && tab === "citizen" && (
            <div className="field"><label htmlFor="ph">Mobile number</label>
              <input id="ph" className="input" inputMode="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="98XXXXXXXX" maxLength={14} />
              <span className="t-caption muted">Stored only as a one-way hash.</span></div>
          )}
          {challenge && (
            <div className="field"><label htmlFor="c">6-digit code</label>
              <input id="c" className="input" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} autoFocus />
              {challenge.demo_code && <span className="notice brand t-caption"><Icon name="shield" size={14} />Demo mode: your code is <strong>{challenge.demo_code}</strong>. In production it arrives by SMS.</span>}
            </div>
          )}
          {err && <div className="notice danger"><Icon name="alert" size={16} />{err}</div>}
          <button className="btn block" type="submit" disabled={busy || (challenge ? code.length !== 6 : tab === "staff" ? !username || !password : phone.length < 10)}>
            {challenge ? "Verify and sign in" : tab === "staff" ? "Continue" : "Send code"}
          </button>
          {challenge && <button type="button" className="btn ghost sm" onClick={() => setChallenge(null)}>Start again</button>}
        </form>
        {tab === "staff" && !challenge && (
          <div className="card tight col gap8">
            <span className="t-caption-strong upper muted">Demo accounts</span>
            {DEMO_ACCOUNTS.map((a) => (
              <button key={a.username} className="btn ghost sm" style={{ justifyContent: "flex-start" }} onClick={() => setUsername(a.username)}>{a.username} <span className="muted">· {a.label}</span></button>
            ))}
            <span className="t-caption muted">Password: the DEMO_STAFF_PASSWORD value from .env (see PROJECT_LOG.md).</span>
          </div>
        )}
      </main>
    </>
  );
}

export default function LoginPage() {
  return <Suspense><Login /></Suspense>;
}
