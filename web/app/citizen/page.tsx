"use client";
// Citizen journey: choose language → speak or type → up to 3 follow-up questions → check the AI draft → submit →
// watch the agents work ("Behind your words") → reference number to track.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import Icon from "@/components/Icon";
import LiveTicker from "@/components/LiveTicker";
import Orb, { OrbState } from "@/components/Orb";
import PipelinePanel, { StepState } from "@/components/PipelinePanel";
import TopBar from "@/components/TopBar";
import { api, ApiError, dueIn, getSession, saveTrack, setSession } from "@/lib/api";
import { LANGS, Lang, t } from "@/lib/i18n";
import { speak, sttSupported, stopSpeaking, useSpeechInput } from "@/lib/speech";

type Msg = { from: "you" | "ai"; text: string };
type Draft = {
  trace_id: string; language: Lang; category_id: string | null; category: string | null; subcategory: string | null;
  department: string | null; sla_days: number | null; identity_hiding: boolean; confidence: number; taluka: string | null;
  locality: string | null; urgency: string; follow_up: string | null; summary: string | null; masked_identifiers: Record<string, number>; ms: number;
};
type Category = { category_id: string; category: string; subcategory: string; responsible_department: string; sla_days: number; identity_hiding: boolean };
const TALUKAS = ["Nanded", "Ardhapur", "Bhokar", "Biloli", "Deglur", "Dharmabad", "Hadgaon", "Himayatnagar", "Kandhar", "Kinwat", "Loha", "Mahur", "Mudkhed", "Mukhed", "Naigaon", "Umri"];

export default function Citizen() {
  const [lang, setLang] = useState<Lang>("mr");
  const [stage, setStage] = useState<"welcome" | "chat" | "confirm" | "submitted">("welcome");
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [first, setFirst] = useState<string>("");
  const [answers, setAnswers] = useState<string[]>([]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [typed, setTyped] = useState("");
  const [usedVoice, setUsedVoice] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [voiceOn, setVoiceOn] = useState(true);
  const [ref, setRef] = useState<string | null>(null);
  const [trackTok, setTrackTok] = useState("");
  const bcp47 = LANGS.find((l) => l.code === lang)!.bcp47;
  const mic = useSpeechInput(bcp47);
  const [canVoice, setCanVoice] = useState(false);
  useEffect(() => setCanVoice(sttSupported()), []);
  const bottom = useRef<HTMLDivElement>(null);
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, busy]);

  const say = (text: string) => {
    if (!voiceOn) return;
    setSpeaking(speak(text, bcp47, () => setSpeaking(false)));
  };

  const send = async (text: string, viaVoice = false) => {
    text = text.trim();
    if (text.length < 3) return;
    stopSpeaking();
    if (viaVoice) setUsedVoice(true);
    const isFirst = !first;
    const nextAnswers = isFirst ? [] : [...answers, text];
    if (isFirst) setFirst(text); else setAnswers(nextAnswers);
    setMsgs((m) => [...m, { from: "you", text }]);
    setTyped("");
    setBusy(true);
    setErr(null);
    try {
      const d = await api<Draft>("/intake/draft", { method: "POST", citizen: true, body: { text: isFirst ? text : first, language: lang, answers: nextAnswers } });
      setDraft(d);
      if (d.follow_up) {
        setMsgs((m) => [...m, { from: "ai", text: d.follow_up! }]);
        say(d.follow_up);
      } else {
        setStage("confirm");
      }
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not reach the server. Please try again.");
    } finally {
      setBusy(false);
    }
  };

  const orbState: OrbState = mic.listening ? "listening" : busy ? "thinking" : speaking ? "speaking" : "idle";

  return (
    <>
      <TopBar />
      <main style={{ maxWidth: stage === "submitted" ? 880 : 560, margin: "0 auto", padding: "24px 16px 96px" }}>
        {stage === "welcome" && (
          <section className="col gap24" style={{ alignItems: "center", textAlign: "center" }}>
            <div className="row gap8" role="radiogroup" aria-label="Language">
              {LANGS.map((l) => (
                <button key={l.code} role="radio" aria-checked={lang === l.code} className={`btn sm ${lang === l.code ? "" : "secondary"}`} onClick={() => setLang(l.code)}>
                  {l.label}
                </button>
              ))}
            </div>
            <Orb state={orbState} level={mic.level} />
            <div className="col gap8">
              <h1 className="t-h1">{t("heroTitle", lang)}</h1>
              <p className="t-body secondary" style={{ margin: 0 }}>{t("heroSub", lang)}</p>
            </div>
            <div className="col gap12" style={{ width: "100%", maxWidth: 360 }}>
              {canVoice && (
                <button className="btn block" onClick={() => { setStage("chat"); setMsgs([{ from: "ai", text: t("hello", lang) }]); mic.start((x) => send(x, true)); }}>
                  <Icon name="mic" /> {t("tapToSpeak", lang)}
                </button>
              )}
              <button className={`btn block ${canVoice ? "secondary" : ""}`} onClick={() => { setStage("chat"); setMsgs([{ from: "ai", text: t("hello", lang) }]); }}>
                <Icon name="keyboard" /> {t("typeInstead", lang)}
              </button>
              <TrackBox lang={lang} />
            </div>
            <p className="notice brand t-caption" style={{ textAlign: "left", margin: 0 }}><Icon name="shield" size={16} />{t("consent", lang)}</p>
          </section>
        )}

        {stage === "chat" && (
          <section className="col gap16">
            <div className="row between">
              <button className="btn ghost sm" onClick={() => { stopSpeaking(); setStage("welcome"); setMsgs([]); setFirst(""); setAnswers([]); setDraft(null); }}>
                <Icon name="chevL" size={16} /> {LANGS.find((l) => l.code === lang)!.label}
              </button>
              <button className="btn ghost sm" aria-pressed={voiceOn} onClick={() => { stopSpeaking(); setVoiceOn(!voiceOn); }}>
                <Icon name="volume" size={16} /> {voiceOn ? "Voice replies on" : "Voice replies off"}
              </button>
            </div>
            <div className="row" style={{ justifyContent: "center" }}><Orb state={orbState} level={mic.level} size={140} /></div>
            <div className="col gap8" aria-live="polite">
              {msgs.map((m, i) => (
                <div key={i} className="t-body" style={{ alignSelf: m.from === "you" ? "flex-end" : "flex-start", maxWidth: "85%", padding: "10px 14px", borderRadius: 14,
                  background: m.from === "you" ? "var(--brand-primary)" : "var(--bg-surface)", color: m.from === "you" ? "#fff" : "var(--text)",
                  border: m.from === "you" ? "none" : "1px solid var(--border)" }}>{m.text}</div>
              ))}
              {mic.interim && <div className="t-body muted" style={{ alignSelf: "flex-end", fontStyle: "italic" }}>{mic.interim}…</div>}
              {busy && <div className="row gap8 t-small" style={{ color: "var(--ai)" }}><Icon name="spark" size={16} />{t("preparing", lang)}</div>}
              {err && <div className="notice danger"><Icon name="alert" size={16} />{err}</div>}
              {mic.error && <div className="notice danger"><Icon name="alert" size={16} />{mic.error}</div>}
              <div ref={bottom} />
            </div>
            {first && draft && !busy && (
              <button className="btn ghost sm" style={{ alignSelf: "center" }} onClick={() => setStage("confirm")}>Skip questions, review draft</button>
            )}
            <form className="row gap8" onSubmit={(e) => { e.preventDefault(); send(typed); }}
              style={{ position: "sticky", bottom: 44, background: "var(--bg-canvas)", paddingTop: 8 }}>
              <input className="input grow" style={{ padding: 12 }} value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={t("placeholder", lang)} aria-label="Your message" maxLength={2000} disabled={busy} />
              {canVoice && (
                <button type="button" className={`btn ${mic.listening ? "danger" : "secondary"}`} aria-label={mic.listening ? "Stop listening" : "Speak"}
                  onClick={() => mic.listening ? mic.stop() : (stopSpeaking(), mic.start((x) => send(x, true)))} disabled={busy}>
                  <Icon name={mic.listening ? "stop" : "mic"} />
                </button>
              )}
              <button className="btn" type="submit" disabled={busy || typed.trim().length < 3} aria-label={t("send", lang)}><Icon name="send" /></button>
            </form>
          </section>
        )}

        {stage === "confirm" && draft && (
          <ConfirmDraft lang={lang} draft={draft} text={[first, ...answers].join(" ")} channel={usedVoice ? "voice" : "web"}
            onBack={() => setStage("chat")} onDone={(r, tk) => { setStage("submitted"); setRef(r); setTrackTok(tk); }} />
        )}
        {stage === "submitted" && ref && <Submitted lang={lang} refNo={ref} track={trackTok} />}
      </main>
      <LiveTicker />
    </>
  );
}

function ConfirmDraft({ lang, draft, text, channel, onBack, onDone }: {
  lang: Lang; draft: Draft; text: string; channel: "web" | "voice"; onBack: () => void; onDone: (ref: string, track: string) => void;
}) {
  const [cats, setCats] = useState<Category[]>([]);
  const [categoryId, setCategoryId] = useState<string>(draft.category_id ?? "");
  const [taluka, setTaluka] = useState(draft.taluka ?? "");
  const [locality, setLocality] = useState(draft.locality ?? "");
  const [body, setBody] = useState(text);
  const [anon, setAnon] = useState(false);
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api<Category[]>("/categories", { citizen: true }).then(setCats).catch(() => {}); }, []);
  const cat = cats.find((c) => c.category_id === categoryId);
  const forcedAnon = Boolean(cat?.identity_hiding ?? draft.identity_hiding);
  const masked = Object.values(draft.masked_identifiers ?? {}).reduce((a, b) => a + b, 0);

  const submit = async () => {
    setBusy(true); setErr(null);
    try {
      const r = await api<{ citizen_ref: string; track_token: string }>("/grievances", { method: "POST", citizen: true, body: {
        text: body, language: lang, channel, category_id: categoryId || null, taluka: taluka || null, locality: locality || null,
        anonymous: anon || forcedAnon,
        draft: { intake_trace_id: draft.trace_id, ai_category_id: draft.category_id, ai_confidence: draft.confidence, summary: draft.summary },
      } });
      saveTrack(r.citizen_ref, r.track_token);
      onDone(r.citizen_ref, r.track_token);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not submit. Please try again.");
    } finally { setBusy(false); }
  };

  return (
    <section className="col gap16">
      <button className="btn ghost sm" style={{ alignSelf: "flex-start" }} onClick={onBack}><Icon name="chevL" size={16} /> {t("edit", lang)}</button>
      <h1 className="t-h1">{t("checkTitle", lang)}</h1>
      <div className="notice ai"><Icon name="spark" size={16} />{t("aiDraft", lang)}</div>
      <div className="card col gap16">
        <div className="field">
          <label htmlFor="text">Complaint</label>
          <textarea id="text" className="textarea" value={body} onChange={(e) => setBody(e.target.value)} maxLength={2000} />
          {masked > 0 && <span className="t-caption muted">{masked} personal detail(s) will be hidden from the AI.</span>}
        </div>
        <div className="field">
          <label htmlFor="cat">Problem type</label>
          <select id="cat" className="select" value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
            <option value="">Not sure — let officials decide</option>
            {cats.map((c) => <option key={c.category_id} value={c.category_id}>{c.category} — {c.subcategory}</option>)}
          </select>
          {cat && <span className="t-caption muted">Goes to {cat.responsible_department} · resolved within {cat.sla_days} days{categoryId === draft.category_id ? ` · AI ${Math.round(draft.confidence * 100)}% sure` : ""}</span>}
        </div>
        <div className="row gap12 wrap">
          <div className="field grow" style={{ minWidth: 160 }}>
            <label htmlFor="tal">Taluka</label>
            <select id="tal" className="select" value={taluka} onChange={(e) => setTaluka(e.target.value)}>
              <option value="">—</option>
              {TALUKAS.map((x) => <option key={x}>{x}</option>)}
            </select>
          </div>
          <div className="field grow" style={{ minWidth: 160 }}>
            <label htmlFor="loc">Place / landmark</label>
            <input id="loc" className="input" value={locality} onChange={(e) => setLocality(e.target.value)} maxLength={120} />
          </div>
        </div>
        <div className="row gap8"><span className="t-caption secondary">Urgency</span><span className={`badge ${draft.urgency === "CRITICAL" || draft.urgency === "HIGH" ? "danger" : draft.urgency === "MEDIUM" ? "warning" : "neutral"}`}>{draft.urgency}</span></div>
        <hr className="divider" />
        <label className="row gap12" style={{ cursor: forcedAnon ? "default" : "pointer" }}>
          <input type="checkbox" checked={anon || forcedAnon} disabled={forcedAnon} onChange={(e) => setAnon(e.target.checked)} style={{ width: 20, height: 20 }} />
          <span className="col" style={{ gap: 0 }}>
            <span className="t-small-strong"><Icon name="eyeoff" size={16} /> {t("anonymous", lang)}</span>
            <span className="t-caption muted">{forcedAnon ? "Always anonymous for this type of complaint." : t("anonymousSub", lang)}</span>
          </span>
        </label>
        {!(anon || forcedAnon) && (
          <PhoneVerify lang={lang} phone={phone} setPhone={setPhone} />
        )}
      </div>
      {err && <div className="notice danger"><Icon name="alert" size={16} />{err}</div>}
      <button className="btn block" onClick={submit} disabled={busy || body.trim().length < 3}>{busy ? "…" : t("confirm", lang)}</button>
    </section>
  );
}

function Submitted({ lang, refNo, track }: { lang: Lang; refNo: string; track: string }) {
  const [steps, setSteps] = useState<StepState[]>([]);
  const [shown, setShown] = useState(0);
  const [caseView, setCaseView] = useState<any>(null);
  useEffect(() => {
    let stop = false;
    const poll = async (n: number) => {
      if (stop || n > 40) return;
      try {
        const tr = await api<{ steps: StepState[] }>(`/grievances/${refNo}/trace`, { citizen: true, track });
        if (tr.steps.length) {
          setSteps(tr.steps.filter((s) => s.name !== "load"));
          setCaseView(await api(`/grievances/${refNo}`, { citizen: true, track }));
          return;
        }
      } catch { /* keep polling */ }
      setTimeout(() => poll(n + 1), 500);
    };
    poll(0);
    return () => { stop = true; };
  }, [refNo]);
  // reveal the finished steps one by one so people can follow what happened
  useEffect(() => {
    if (shown >= steps.length) return;
    const id = setTimeout(() => setShown((s) => s + 1), 380);
    return () => clearTimeout(id);
  }, [steps, shown]);
  const finished = steps.length > 0 && shown >= steps.length;

  return (
    <section className="row gap24 wrap" style={{ alignItems: "flex-start" }}>
      <div className="col gap16 grow" style={{ minWidth: 300 }}>
        <span style={{ width: 56, height: 56, borderRadius: 99, background: "var(--success-soft)", color: "var(--success)", display: "grid", placeItems: "center" }}><Icon name="check" size={28} /></span>
        <h1 className="t-h1">{t("submitted", lang)}</h1>
        <div className="card col gap8">
          <span className="t-caption muted upper">Reference</span>
          <span className="t-h2" style={{ letterSpacing: ".02em" }}>{refNo}</span>
          <span className="t-caption muted">Save this number to track your complaint.</span>
        </div>
        {finished && caseView && (
          <div className="card col gap8">
            <span className="row gap8"><span className="badge info">{caseView.status}</span>{caseView.incident_ref && <span className="badge warning">Part of {caseView.incident_ref} ({caseView.incident_size} reports)</span>}</span>
            {caseView.department ? <span className="t-small">Sent to <strong>{caseView.department}</strong>{caseView.sla_due_at ? ` · ${dueIn(caseView.sla_due_at)}` : ""}</span>
              : <span className="t-small">An official is reviewing your complaint and will route it.</span>}
          </div>
        )}
        <div className="notice brand t-caption"><Icon name="shield" size={14} />Your private tracking link (works on this phone; save it to open elsewhere): /track/{refNo}?t={track}</div>
        <Link className="btn secondary" href={`/track/${refNo}?t=${track}`}>{t("track", lang)}</Link>
      </div>
      <div style={{ width: 340, maxWidth: "100%" }}>
        <PipelinePanel steps={steps.slice(0, shown)} active={!finished} />
      </div>
    </section>
  );
}

// Updates on WhatsApp/SMS need a verified number: one-time code → citizen sign-in. Unverified numbers are ignored
// by the API so nobody can make the system message a stranger.
function PhoneVerify({ lang, phone, setPhone }: { lang: Lang; phone: string; setPhone: (v: string) => void }) {
  const [verified, setVerified] = useState(false);
  const [ch, setCh] = useState<{ challenge_id: string; demo_code?: string } | null>(null);
  const [code, setCode] = useState("");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => setVerified(getSession()?.role === "citizen"), []);
  if (verified) return <div className="notice info"><Icon name="check" size={16} />Your number is verified. You will get updates on it.</div>;
  const send = async () => {
    setErr(null);
    try { setCh(await api("/auth/citizen/otp", { method: "POST", body: { phone } })); }
    catch (e) { setErr(e instanceof ApiError ? e.message : "Could not send the code."); }
  };
  const check = async () => {
    setErr(null);
    try {
      const r = await api("/auth/citizen/verify", { method: "POST", body: { challenge_id: ch!.challenge_id, code } });
      setSession({ token: r.token, role: "citizen", name: r.name, expiresAt: r.expires_at });
      setVerified(true);
    } catch (e) { setErr(e instanceof ApiError ? e.message : "Could not verify."); }
  };
  return (
    <div className="field">
      <label htmlFor="ph">{t("phone", lang)}</label>
      <div className="row gap8">
        <input id="ph" className="input grow" inputMode="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="98XXXXXXXX" maxLength={14} disabled={!!ch} />
        {!ch && <button type="button" className="btn secondary sm" disabled={phone.replace(/\D/g, "").length < 10} onClick={send}>Send code</button>}
      </div>
      {ch && (
        <div className="row gap8">
          <input className="input grow" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} aria-label="6-digit code" placeholder="6-digit code" />
          <button type="button" className="btn sm" disabled={code.length !== 6} onClick={check}>Verify</button>
        </div>
      )}
      {ch?.demo_code && <span className="t-caption" style={{ color: "var(--brand-primary)" }}>Demo mode: code {ch.demo_code} (sent by SMS in production)</span>}
      {err && <span className="t-caption" style={{ color: "var(--danger)" }}>{err}</span>}
      <span className="t-caption muted">Optional. Stored only as a one-way hash; officers never see it.</span>
    </div>
  );
}

function TrackBox({ lang }: { lang: Lang }) {
  const router = useRouter();
  const [v, setV] = useState("");
  return (
    <form className="row gap8" onSubmit={(e) => { e.preventDefault(); if (v.trim()) router.push(`/track/${v.trim().toUpperCase()}`); }}>
      <input className="input grow" value={v} onChange={(e) => setV(e.target.value)} placeholder="GRV-2026-00001" aria-label={t("track", lang)} />
      <button className="btn secondary sm" type="submit">{t("track", lang)}</button>
    </form>
  );
}
