// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useRef } from "react";
import { useMediaQuery } from "@/shared/useMediaQuery";
import { DAY, DUSK, drawMarineSnow, drawSchools, drawShip, drawSky, drawUnderwater, drawWaterline, mixPalette, waterlinePath, type ShipKind } from "@/shared/ocean";

/** Linia wody (ułamek wysokości): nad nią niebo i statki na horyzoncie, pod nią toń z rybami. */
const WATERLINE = 0.44;
/** Czas przejścia dzień ↔ zmierzch, taki sam jak przejazd stron logowania. */
const FADE_MS = 1400;

interface Vessel {
  kind: ShipKind;
  /** długość jako ułamek szerokości ekranu (z dolną granicą w px) */
  size: number;
  min: number;
  speed: number;
  dir: 1 | -1;
  haze: number;
  offset: number;
  /** płynie blisko: widać też kadłub pod wodą */
  near?: boolean;
}

const VESSELS: Vessel[] = [
  { kind: "container", size: 0.2, min: 170, speed: 5, dir: -1, haze: 0.55, offset: 0.62 },
  { kind: "trawler", size: 0.07, min: 60, speed: 9, dir: 1, haze: 0.4, offset: 0.82 },
  { kind: "yacht", size: 0.1, min: 90, speed: 13, dir: 1, haze: 0, offset: 0.4, near: true },
];

function vesselX(v: Vessel, w: number, L: number, time: number): number {
  const span = w + L * 2;
  const along = (time * v.speed + v.offset * span) % span;
  return v.dir === 1 ? along - L : w + L - along;
}

/**
 * Tło ekranu logowania: kamera tuż przy powierzchni morza, pół nad wodą i pół pod wodą. Statki płyną po horyzoncie,
 * a pod wodą promienie światła, zawiesina i ławice ryb. ``dusk`` przechodzi płynnie w zmierzch (logowanie domenowe).
 * Animacja stoi w ukrytej karcie i przy ograniczonym ruchu (wtedy jedna nieruchoma klatka).
 */
export function OceanBackdrop({ dusk = false }: { dusk?: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const reduced = useMediaQuery("(prefers-reduced-motion: reduce)", false);
  const mood = useRef({ from: dusk ? 1 : 0, to: dusk ? 1 : 0, at: 0 });
  const redraw = useRef<() => void>(() => undefined);

  useEffect(() => {
    const m = mood.current;
    const now = performance.now();
    const current = m.from + (m.to - m.from) * Math.min(1, (now - m.at) / FADE_MS);
    mood.current = { from: current, to: dusk ? 1 : 0, at: now };
    redraw.current();
  }, [dusk]);

  useEffect(() => {
    const el = canvas.current;
    const ctx = el?.getContext("2d");
    if (!el || !ctx) return;
    let frame = 0;
    let w = 0;
    let h = 0;
    const start = performance.now();

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      w = el.clientWidth;
      h = el.clientHeight;
      el.width = Math.round(w * dpr);
      el.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const paint = (now: number) => {
      if (!w || !h) return;
      const m = mood.current;
      const k = m.from + (m.to - m.from) * Math.min(1, (now - m.at) / FADE_MS);
      const p = mixPalette(DAY, DUSK, k);
      // przy ograniczonym ruchu stała chwila, w której wszystko jest dobrze widoczne
      const time = reduced ? 42 : (now - start) / 1000 + 30;
      const line = h * WATERLINE;
      drawSky(ctx, w, line + 6, p, time);
      const above = waterlinePath(w, line, time, false, h);
      const below = waterlinePath(w, line, time, true, h);
      const ships = VESSELS.map((v) => {
        const L = Math.max(v.min, w * v.size);
        const roll = Math.sin(time * (v.near ? 0.9 : 0.5) + v.offset * 10) * (v.near ? 0.035 : 0.012);
        return { v, L, x: vesselX(v, w, L, time), y: line + (v.near ? 4 : 1), roll };
      });
      ctx.save();
      ctx.clip(above);
      for (const s of ships) drawShip(ctx, s.v.kind, s.x, s.y, s.L, { dir: s.v.dir, haze: s.v.haze, roll: s.roll, time });
      ctx.restore();
      ctx.save();
      ctx.clip(below);
      drawUnderwater(ctx, w, line, h, p, time);
      for (const s of ships) {
        if (!s.v.near) continue;
        ctx.globalAlpha = 0.5;
        drawShip(ctx, s.v.kind, s.x, s.y, s.L, { dir: s.v.dir, roll: s.roll, time });
        ctx.globalAlpha = 1;
      }
      drawSchools(ctx, w, line + 50, h - 70, time, p);
      drawMarineSnow(ctx, w, line, h, time);
      ctx.restore();
      drawWaterline(ctx, w, line, time, p);
    };

    const loop = (now: number) => {
      paint(now);
      frame = reduced || document.hidden ? 0 : requestAnimationFrame(loop);
    };
    redraw.current = () => {
      if (frame === 0) {
        // bez pętli (ograniczony ruch): kilka klatek, żeby przejście pory dnia też było widać
        const until = performance.now() + FADE_MS;
        const step = (now: number) => {
          paint(now);
          if (now < until) frame = requestAnimationFrame(step);
          else frame = reduced ? 0 : requestAnimationFrame(loop);
        };
        frame = requestAnimationFrame(step);
      }
    };
    const onVisible = () => {
      if (!document.hidden && frame === 0 && !reduced) frame = requestAnimationFrame(loop);
    };
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(() => {
      resize();
      paint(performance.now());
    });
    resize();
    observer?.observe(el);
    document.addEventListener("visibilitychange", onVisible);
    frame = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(frame);
      observer?.disconnect();
      document.removeEventListener("visibilitychange", onVisible);
      redraw.current = () => undefined;
    };
  }, [reduced]);

  return <canvas ref={canvas} aria-hidden className="login-ocean pointer-events-none absolute inset-0 h-full w-full" data-testid="login-ocean" />;
}
