// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useRef } from "react";
import { useLook } from "@/shared/look";
import { type Season, useSeason } from "@/shared/season";

interface Spec {
  /** liczba cząsteczek na 1000 px szerokości */
  density: number;
  colors: string[];
  size: [number, number];
  /** prędkość opadania w px/s, dryf poziomy w px/s */
  fall: [number, number];
  drift: number;
  shape: "dot" | "leaf" | "petal" | "bubble" | "sun" | "chick";
}

/** Delikatny, rzadki opad: ma tylko podkreślać nastrój, nie przeszkadzać w pracy. */
const SPECS: Record<Exclude<Season, "none">, Spec> = {
  winter: { density: 14, colors: ["#ffffff", "#e3f2fd"], size: [1.5, 3.5], fall: [18, 40], drift: 12, shape: "dot" },
  christmas: { density: 16, colors: ["#ffffff", "#e8f1ff", "#ffd7d7"], size: [1.5, 4], fall: [16, 36], drift: 14, shape: "dot" },
  autumn: { density: 7, colors: ["#d9822b", "#b5532a", "#e0a63a", "#8c4a1f"], size: [6, 11], fall: [22, 46], drift: 26, shape: "leaf" },
  spring: { density: 7, colors: ["#f8bbd0", "#fff3c4", "#c5e8a8"], size: [4, 8], fall: [14, 30], drift: 20, shape: "petal" },
  summer: { density: 6, colors: ["#fff3b0", "#ffe082", "#ffd180"], size: [2, 5], fall: [-22, -8], drift: 10, shape: "sun" },
  easter: { density: 2.2, colors: ["#ffe45e", "#ffd23f", "#fff0a0"], size: [11, 15], fall: [12, 24], drift: 14, shape: "chick" },
};

/** Po tylu ms bez ruchu myszy i klawiszy animacja wraca, znika płynnie w FADE_MS. */
const IDLE_MS = 5000;
const FADE_MS = 400;

interface P {
  x: number;
  y: number;
  r: number;
  vy: number;
  ph: number;
  sp: number;
  color: string;
  rot: number;
}

function draw(ctx: CanvasRenderingContext2D, spec: Spec, p: P, t: number) {
  ctx.save();
  ctx.translate(p.x, p.y);
  ctx.fillStyle = p.color;
  if (spec.shape === "dot") {
    ctx.globalAlpha = 0.75;
    ctx.beginPath();
    ctx.arc(0, 0, p.r, 0, Math.PI * 2);
    ctx.fill();
  } else if (spec.shape === "sun") {
    ctx.globalAlpha = 0.18 + 0.22 * Math.abs(Math.sin(t * 0.0009 + p.ph));
    ctx.beginPath();
    ctx.arc(0, 0, p.r, 0, Math.PI * 2);
    ctx.fill();
  } else if (spec.shape === "leaf" || spec.shape === "petal") {
    ctx.globalAlpha = 0.7;
    ctx.rotate(p.rot + Math.sin(t * 0.001 * p.sp + p.ph) * 0.9);
    ctx.beginPath();
    ctx.ellipse(0, 0, p.r, p.r * (spec.shape === "leaf" ? 0.5 : 0.65), 0, 0, Math.PI * 2);
    ctx.fill();
    if (spec.shape === "leaf") {
      ctx.strokeStyle = "rgba(60,30,10,0.35)";
      ctx.lineWidth = 0.8;
      ctx.beginPath();
      ctx.moveTo(-p.r, 0);
      ctx.lineTo(p.r, 0);
      ctx.stroke();
    }
  } else {
    // kurczaczek: żółta kulka z dziobem i okiem
    ctx.globalAlpha = 0.85;
    ctx.rotate(Math.sin(t * 0.0012 * p.sp + p.ph) * 0.25);
    ctx.beginPath();
    ctx.arc(0, 0, p.r, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#f08a24";
    ctx.beginPath();
    ctx.moveTo(p.r * 0.8, -p.r * 0.1);
    ctx.lineTo(p.r * 1.45, p.r * 0.1);
    ctx.lineTo(p.r * 0.8, p.r * 0.3);
    ctx.closePath();
    ctx.fill();
    ctx.fillStyle = "#3a2a10";
    ctx.beginPath();
    ctx.arc(p.r * 0.35, -p.r * 0.3, Math.max(1, p.r * 0.12), 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

/** Warstwa sezonowa na całym ekranie: nie łapie kliknięć, stoi pod oknami dialogowymi, w trybie „mniej ruchu” stoi w miejscu. */
export function SeasonLayer() {
  useLook();
  const season = useSeason();
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas || season === "none") return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const spec = SPECS[season];
    const calm = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let w = 0;
    let h = 0;
    let parts: P[] = [];
    const rand = (a: number, b: number) => a + Math.random() * (b - a);
    const make = (anywhere: boolean): P => {
      const up = spec.fall[0] < 0;
      return {
        x: rand(0, w),
        y: anywhere ? rand(0, h) : up ? h + 10 : -10,
        r: rand(spec.size[0], spec.size[1]),
        vy: rand(Math.min(...spec.fall), Math.max(...spec.fall)),
        ph: rand(0, 6.28),
        sp: rand(0.6, 1.4),
        color: spec.colors[Math.floor(Math.random() * spec.colors.length)] ?? "#fff",
        rot: rand(0, 6.28),
      };
    };
    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const count = Math.max(3, Math.round((spec.density * w) / 1000));
      parts = Array.from({ length: count }, () => make(true));
    };
    resize();
    window.addEventListener("resize", resize);
    let frame = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      ctx.clearRect(0, 0, w, h);
      for (const p of parts) {
        if (!calm) {
          p.y += p.vy * dt;
          p.x += Math.sin(now * 0.0006 * p.sp + p.ph) * spec.drift * dt;
          if (p.y > h + 14 || p.y < -14) Object.assign(p, make(false));
          if (p.x < -14) p.x = w + 10;
          if (p.x > w + 14) p.x = -10;
        }
        draw(ctx, spec, p, now);
      }
      if (!calm) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);

    // Ruch myszy albo pisanie wygaszają animację, wraca po chwili bezczynności.
    let running = true;
    let stopTimer: ReturnType<typeof setTimeout> | undefined;
    let idleTimer: ReturnType<typeof setTimeout> | undefined;
    const resume = () => {
      if (running) return;
      running = true;
      last = performance.now();
      canvas.style.opacity = "1";
      if (!calm) frame = requestAnimationFrame(tick);
    };
    const onActivity = () => {
      clearTimeout(idleTimer);
      idleTimer = setTimeout(resume, IDLE_MS);
      if (!running || stopTimer) return;
      canvas.style.opacity = "0";
      stopTimer = setTimeout(() => {
        stopTimer = undefined;
        running = false;
        cancelAnimationFrame(frame);
      }, FADE_MS);
    };
    const events = ["mousemove", "pointerdown", "keydown", "wheel", "touchstart"] as const;
    for (const e of events) window.addEventListener(e, onActivity, { passive: true });
    return () => {
      for (const e of events) window.removeEventListener(e, onActivity);
      clearTimeout(stopTimer);
      clearTimeout(idleTimer);
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", resize);
    };
  }, [season]);

  if (season === "none") return null;
  return <canvas ref={ref} aria-hidden data-season={season} style={{ transition: `opacity ${FADE_MS}ms ease` }} className="pointer-events-none fixed inset-0 z-[5] h-full w-full" />;
}
