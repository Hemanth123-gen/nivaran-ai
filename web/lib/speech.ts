"use client";
// Voice in the browser, no keys needed: Web Speech API for speech-to-text (mr-IN, hi-IN, en-IN) and speechSynthesis
// for reading answers aloud. When Sarvam / Gemini keys arrive (step 8b) these two functions get a server-side fallback.
import { useCallback, useEffect, useRef, useState } from "react";

type Rec = any;

export function sttSupported(): boolean {
  if (typeof window === "undefined") return false;
  return Boolean((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition);
}

export function useSpeechInput(bcp47: string) {
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [level, setLevel] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const rec = useRef<Rec>(null);
  const audio = useRef<{ ctx: AudioContext; stream: MediaStream; raf: number } | null>(null);

  const stopMeter = () => {
    if (!audio.current) return;
    cancelAnimationFrame(audio.current.raf);
    audio.current.stream.getTracks().forEach((t) => t.stop());
    audio.current.ctx.close();
    audio.current = null;
    setLevel(0);
  };

  const startMeter = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new AudioContext();
      const an = ctx.createAnalyser();
      an.fftSize = 256;
      ctx.createMediaStreamSource(stream).connect(an);
      const buf = new Uint8Array(an.frequencyBinCount);
      const tick = () => {
        an.getByteFrequencyData(buf);
        setLevel(Math.min(1, buf.reduce((a, b) => a + b, 0) / buf.length / 80));
        if (audio.current) audio.current.raf = requestAnimationFrame(tick);
      };
      audio.current = { ctx, stream, raf: requestAnimationFrame(tick) };
    } catch {
      /* the orb just stays calm without a level meter */
    }
  };

  const start = useCallback((onFinal: (text: string) => void) => {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) { setError("Voice is not supported in this browser. Please type instead."); return; }
    setError(null);
    const r: Rec = new SR();
    r.lang = bcp47;
    r.interimResults = true;
    r.continuous = false;
    r.maxAlternatives = 1;
    let finalText = "";
    r.onresult = (e: any) => {
      let text = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        if (e.results[i].isFinal) finalText += e.results[i][0].transcript;
        else text += e.results[i][0].transcript;
      }
      setInterim(finalText + text);
    };
    r.onerror = (e: any) => setError(e.error === "not-allowed" ? "Microphone permission was denied." : e.error === "no-speech" ? "We did not hear anything. Try again." : `Voice error: ${e.error}`);
    r.onend = () => {
      setListening(false);
      stopMeter();
      setInterim("");
      if (finalText.trim()) onFinal(finalText.trim());
    };
    rec.current = r;
    r.start();
    setListening(true);
    startMeter();
  }, [bcp47]);

  const stop = useCallback(() => rec.current?.stop(), []);
  useEffect(() => () => { rec.current?.abort?.(); stopMeter(); }, []);
  return { listening, interim, level, error, start, stop };
}

export function speak(text: string, bcp47: string, onEnd?: () => void): boolean {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return false;
  const synth = window.speechSynthesis;
  synth.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = bcp47;
  const voice = synth.getVoices().find((v) => v.lang === bcp47) ?? synth.getVoices().find((v) => v.lang.startsWith(bcp47.slice(0, 2)));
  if (voice) u.voice = voice;
  else if (bcp47 === "mr-IN") {
    // Few systems ship a Marathi voice; Hindi voices read Devanagari acceptably.
    const hi = synth.getVoices().find((v) => v.lang.startsWith("hi"));
    if (hi) u.voice = hi;
  }
  u.rate = 0.95;
  u.onend = () => onEnd?.();
  u.onerror = () => onEnd?.();
  synth.speak(u);
  return true;
}

export function stopSpeaking() {
  if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.cancel();
}
