"use client";
// The voice orb: a slowly turning sphere of points that breathes with the microphone level and changes colour with
// the agent's state. Pure canvas, no libraries; it pauses when the tab is hidden and respects reduced motion.
import { useEffect, useRef } from "react";

export type OrbState = "idle" | "listening" | "thinking" | "speaking";

const COLORS: Record<OrbState, [number, number, number]> = {
  idle: [15, 92, 140],
  listening: [31, 138, 76],
  thinking: [109, 74, 255],
  speaking: [232, 134, 42],
};

export default function Orb({ state = "idle", level = 0, size = 220 }: { state?: OrbState; level?: number; size?: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const live = useRef({ state, level });
  live.current = { state, level };

  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = size * dpr;
    canvas.height = size * dpr;
    ctx.scale(dpr, dpr);
    const N = 420;
    const pts = Array.from({ length: N }, (_, i) => {
      const y = 1 - (i / (N - 1)) * 2;
      const r = Math.sqrt(1 - y * y);
      const th = Math.PI * (3 - Math.sqrt(5)) * i;
      return [Math.cos(th) * r, y, Math.sin(th) * r];
    });
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0;
    let t = 0;
    let smooth = 0;
    const draw = () => {
      const { state: st, level: lv } = live.current;
      smooth += (lv - smooth) * 0.15;
      t += reduced ? 0 : st === "thinking" ? 0.02 : 0.008;
      ctx.clearRect(0, 0, size, size);
      const [r, g, b] = COLORS[st];
      const base = size * 0.34 * (1 + smooth * 0.25 + (st === "speaking" ? 0.04 * Math.sin(t * 9) : 0));
      const glow = ctx.createRadialGradient(size / 2, size / 2, base * 0.2, size / 2, size / 2, base * 1.45);
      glow.addColorStop(0, `rgba(${r},${g},${b},0.16)`);
      glow.addColorStop(1, `rgba(${r},${g},${b},0)`);
      ctx.fillStyle = glow;
      ctx.fillRect(0, 0, size, size);
      const cos = Math.cos(t), sin = Math.sin(t);
      for (const [x, y, z] of pts) {
        const xr = x * cos - z * sin;
        const zr = x * sin + z * cos;
        const wobble = st === "listening" ? 1 + smooth * 0.35 * Math.sin(y * 6 + t * 12) : 1;
        const px = size / 2 + xr * base * wobble;
        const py = size / 2 + y * base * wobble;
        const depth = (zr + 1) / 2;
        ctx.fillStyle = `rgba(${r},${g},${b},${0.15 + depth * 0.75})`;
        ctx.beginPath();
        ctx.arc(px, py, 0.6 + depth * 1.5, 0, Math.PI * 2);
        ctx.fill();
      }
      raf = requestAnimationFrame(draw);
    };
    draw();
    const onVis = () => { if (document.hidden) cancelAnimationFrame(raf); else draw(); };
    document.addEventListener("visibilitychange", onVis);
    return () => { cancelAnimationFrame(raf); document.removeEventListener("visibilitychange", onVis); };
  }, [size]);

  return <canvas ref={ref} style={{ width: size, height: size }} role="img" aria-label={`Assistant ${state}`} />;
}
