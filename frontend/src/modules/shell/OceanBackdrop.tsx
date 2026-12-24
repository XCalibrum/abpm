// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useRef } from "react";
import { useLook } from "@/shared/look";
import { createPencil } from "@/shared/pencil";
import { useMediaQuery } from "@/shared/useMediaQuery";
import { drawSinkingShip, type SunkShip } from "./sinkingShip";
import { DAY, DUSK, drawMarineSnow, drawSchools, drawShip, drawSky, drawUnderwater, drawWaterline, mixPalette, waterlinePath, type FishSpot, type Scare, type ShipKind } from "@/shared/ocean";

/** Linia wody (ułamek wysokości): nad nią niebo i statki na horyzoncie, pod nią toń z rybami. */
const WATERLINE = 0.2;
/** Czas przejścia dzień ↔ zmierzch, taki sam jak przejazd stron logowania. */
const FADE_MS = 1400;
const NO_SHIPS: SunkShip[] = [];
/** Woda rusza się wolno, więc 30 klatek na sekundę wystarcza, a karta graficzna ma o połowę mniej pracy. */
const FRAME_MS = 1000 / 30;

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
 * a pod wodą promienie światła, zawiesina i ławice ryb. ``dusk`` przechodzi płynnie w zmierzch (logowanie domenowe),
 * ``ships={false}`` chowa statki na horyzoncie (np. strona hasła w module users).
 * ``sunk`` to statki zatopione błędnym hasłem (`sinkingShip.ts`), rysowane też przy schowanych statkach.
 * W stylu `sea` całość rysuje się na płótnie w pamięci, a na ekran trafia ołówkiem (`shared/pencil.ts`).
 * Animacja stoi w ukrytej karcie i przy ograniczonym ruchu (wtedy jedna nieruchoma klatka).
 */
export function OceanBackdrop({ dusk = false, ships: showShips = true, sunk = NO_SHIPS }: { dusk?: boolean; ships?: boolean; sunk?: SunkShip[] }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const reduced = useMediaQuery("(prefers-reduced-motion: reduce)", false);
  const mood = useRef({ from: dusk ? 1 : 0, to: dusk ? 1 : 0, at: 0 });
  const redraw = useRef<() => void>(() => undefined);
  /** ryby narysowane w ostatniej klatce i te, które uciekają po kliknięciu */
  const spots = useRef<FishSpot[]>([]);
  const scared = useRef(new Map<string, Scare>());
  const clock = useRef(0);
  const sinking = useRef(sunk);
  sinking.current = sunk;
  /** chwila pierwszej klatki każdego tonącego statku */
  const sinkStart = useRef(new Map<number, number>());
  const look = useLook();

  useEffect(() => {
    const m = mood.current;
    const now = performance.now();
    const current = m.from + (m.to - m.from) * Math.min(1, (now - m.at) / FADE_MS);
    mood.current = { from: current, to: dusk ? 1 : 0, at: now };
    redraw.current();
  }, [dusk]);

  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const pencil = look === "sea" ? createPencil(el) : null;
    const sheet = pencil ? document.createElement("canvas") : el;
    const ctx = sheet.getContext("2d");
    if (!ctx) return;
    let frame = 0;
    let w = 0;
    let h = 0;
    const start = performance.now();

    const resize = () => {
      // kreska ołówka i tak jest miękka, więc pod nią wystarcza jeden piksel na piksel CSS
      const dpr = pencil ? 1 : Math.min(window.devicePixelRatio || 1, 1.5);
      w = el.clientWidth;
      h = el.clientHeight;
      for (const c of [el, sheet]) {
        c.width = Math.round(w * dpr);
        c.height = Math.round(h * dpr);
      }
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
      const ships = showShips
        ? VESSELS.map((v) => {
            const L = Math.max(v.min, w * v.size);
            const roll = Math.sin(time * (v.near ? 0.9 : 0.5) + v.offset * 10) * (v.near ? 0.035 : 0.012);
            return { v, L, x: vesselX(v, w, L, time), y: line + (v.near ? 4 : 1), roll };
          })
        : [];
      ctx.save();
      ctx.clip(above);
      for (const s of ships) drawShip(ctx, s.v.kind, s.x, s.y, s.L, { dir: s.v.dir, haze: s.v.haze, roll: s.roll, time });
      ctx.restore();
      ctx.save();
      ctx.clip(below);
      drawUnderwater(ctx, w, line, h, p, time, h * 0.09);
      for (const s of ships) {
        if (!s.v.near) continue;
        ctx.globalAlpha = 0.5;
        drawShip(ctx, s.v.kind, s.x, s.y, s.L, { dir: s.v.dir, roll: s.roll, time });
        ctx.globalAlpha = 1;
      }
      clock.current = time;
      spots.current = drawSchools(ctx, w, line + 50, h - 70, time, p, scared.current);
      drawMarineSnow(ctx, w, line, h, time);
      ctx.restore();
      drawWaterline(ctx, w, line, time, p);
      // przy ograniczonym ruchu nie ma sceny tonięcia
      for (const ship of reduced ? NO_SHIPS : sinking.current) {
        const from = sinkStart.current.get(ship.key) ?? now;
        sinkStart.current.set(ship.key, from);
        const progress = (now - from) / (ship.dur * 1000);
        if (progress < 1) drawSinkingShip(ctx, ship, Math.max(0, progress), { w, line, time, above, below });
      }
      pencil?.draw(sheet);
    };

    let painted = 0;
    const loop = (now: number) => {
      // zapas 2 ms: na ekranie 60 Hz ma wypaść co druga klatka, nie co trzecia
      if (now - painted >= FRAME_MS - 2) {
        painted = now;
        paint(now);
      }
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
      pencil?.destroy();
    };
  }, [reduced, showShips, look]);

  /** Ryba pod kursorem (najbliższa w obrębie swojej długości). */
  const fishAt = (e: { clientX: number; clientY: number }): FishSpot | undefined => {
    const rect = canvas.current?.getBoundingClientRect();
    if (!rect) return undefined;
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    let best: FishSpot | undefined;
    let bestD = Infinity;
    for (const f of spots.current) {
      const d = Math.hypot((x - f.x) / (f.len * 0.55), (y - f.y) / Math.max(10, f.len * 0.3));
      if (d < 1 && d < bestD) [best, bestD] = [f, d];
    }
    return best;
  };

  /** Kliknięta ryba i ryby obok płoszą się: obracają się i uciekają w stronę, w którą ich ominął kursor. */
  const scare = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const hit = fishAt(e);
    if (!hit || reduced) return;
    const rect = canvas.current?.getBoundingClientRect();
    const cx = e.clientX - (rect?.left ?? 0);
    for (const f of spots.current) {
      if (f.id !== hit.id && Math.hypot(f.x - hit.x, f.y - hit.y) > 110) continue;
      scared.current.set(f.id, { at: clock.current, x0: f.x, y0: f.y, dir: f.x >= cx ? 1 : -1 });
    }
  };

  return (
    <canvas
      // płótno ma jeden rodzaj kontekstu na całe życie, więc zmiana stylu daje nowe
      key={look}
      ref={canvas}
      aria-hidden
      className="login-ocean absolute inset-0 h-full w-full"
      data-testid="login-ocean"
      data-sinking={sunk.length}
      onClick={scare}
      onMouseMove={(e) => {
        e.currentTarget.style.cursor = fishAt(e) ? "pointer" : "";
      }}
    />
  );
}
