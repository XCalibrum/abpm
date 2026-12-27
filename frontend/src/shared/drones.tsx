// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Styl „drony” (Ustawienia, System): wieżyczka obronna w miejsce ośmiornicy agenta, dron w miejsce małych
 * ośmiornic i animacja obrony powietrznej na ekranie logowania. Sam rysunek wektorowy, bez obrazów.
 */
import { useEffect, useRef } from "react";
import { cn } from "./cn";
import { drawRadar } from "./radar";
import { drawTown } from "./town";

export type TowerState = "idle" | "aiming" | "hit";

/** Kąt spoczynkowy lufy (stopnie, 0 = w prawo, -90 = w górę). */
const REST_ANGLE = -55;

/**
 * Wieżyczka: cokół, kratownica i obrotowa głowica z lufą. `angle` kieruje lufę na cel, bez niego lufa powoli
 * przeczesuje niebo. `dead` to wieża zniszczona: przechylona, zgaszona.
 */
export function TowerIcon({ color, state = "idle", angle, shot = 0, dead = false, energy = 0.14, className }: { color: string; state?: TowerState; angle?: number; shot?: number; dead?: boolean; energy?: number; className?: string }) {
  const lit = dead ? "#4b5563" : state === "hit" ? "#ff5d52" : color;
  const scanning = angle === undefined && !dead;
  return (
    <svg viewBox="0 0 100 130" aria-hidden className={cn("tower pointer-events-none select-none overflow-visible", dead && "tower-dead", className)} data-state={dead ? "dead" : state}>
      <ellipse cx="50" cy="122" rx="40" ry="7" fill="#000" opacity="0.35" />
      {/* cokół */}
      <path d="M14 112 L30 102 H70 L86 112 L70 122 H30 Z" fill="#1c2531" stroke="#64748b" strokeWidth="1.5" />
      <path d="M14 112 V116 L30 126 H70 L86 116 V112" fill="#111822" stroke="#475569" strokeWidth="1.2" />
      {/* kratownica */}
      <path d="M34 106 L42 62 H58 L66 106 Z" fill="#0f1720" stroke="#94a3b8" strokeWidth="1.8" />
      <path d="M36 95 L60 74 M64 95 L40 74 M36 95 H64 M40 74 H60" fill="none" stroke="#64748b" strokeWidth="1.2" />
      {/* diody obciążenia */}
      {[0, 1, 2, 3].map((i) => (
        <rect key={i} x={38 + i * 6.5} y="110" width="4" height="3" fill={energy * 4 > i ? lit : "#334155"} />
      ))}
      <g>
        {/* radar */}
        <path d="M30 46 V30" stroke="#94a3b8" strokeWidth="1.6" />
        <g className={dead ? undefined : "tower-dish"}>
          <path d="M22 30 Q30 22 38 30 Z" fill="#1c2531" stroke={lit} strokeWidth="1.4" />
        </g>
        {/* lufa */}
        <g transform={`rotate(${dead ? 28 : (angle ?? REST_ANGLE)} 50 52)`}>
          <g className={scanning ? "tower-scan" : undefined}>
            <g key={shot} className={shot ? "tower-recoil" : undefined}>
              <rect x="58" y="46" width="34" height="4.5" fill="#334155" stroke="#94a3b8" strokeWidth="0.8" />
              <rect x="58" y="54" width="34" height="4.5" fill="#334155" stroke="#94a3b8" strokeWidth="0.8" />
              <rect x="88" y="45" width="7" height="6.5" fill="#0f1720" stroke={lit} strokeWidth="1" />
              <rect x="88" y="53" width="7" height="6.5" fill="#0f1720" stroke={lit} strokeWidth="1" />
            </g>
          </g>
        </g>
        {/* głowica */}
        <path d="M32 62 L36 42 L44 36 H60 L68 46 V62 Z" fill="#243041" stroke="#cbd5e1" strokeWidth="1.6" />
        <path d="M32 62 H68" stroke={lit} strokeWidth="2.5" />
        <circle cx="50" cy="52" r="7.5" fill="#0b1018" stroke="#94a3b8" strokeWidth="1.2" />
        <circle cx="50" cy="52" r="3.6" fill={lit} className={!dead && state !== "idle" ? "tower-blink" : undefined} />
      </g>
      {!dead && state === "aiming" && <circle cx="50" cy="52" r="30" fill="none" stroke={color} strokeWidth="1" strokeDasharray="6 9" className="tower-lock" />}
    </svg>
  );
}

/** Dron z czterema wirnikami widziany lekko z góry. `busy` kręci wirniki szybciej, `alert` przechyla i zapala na czerwono. */
export function DroneIcon({ color, busy = false, alert = false, className }: { color: string; busy?: boolean; alert?: boolean; className?: string }) {
  const lit = alert ? "#ff5d52" : color;
  const rotors: [number, number][] = [
    [18, 24],
    [82, 24],
    [10, 50],
    [90, 50],
  ];
  return (
    <svg viewBox="0 0 100 70" aria-hidden className={cn("drone select-none overflow-visible", busy && "drone-busy", alert && "drone-alert", className)}>
      <ellipse cx="50" cy="67" rx="22" ry="3" fill="#000" opacity="0.2" />
      <g className="drone-body">
        <path d="M50 40 L18 24 M50 40 L82 24 M50 40 L10 50 M50 40 L90 50" stroke="#64748b" strokeWidth="3.5" strokeLinecap="round" />
        {rotors.map(([x, y]) => (
          <g key={`${x}-${y}`}>
            <ellipse cx={x} cy={y - 4} rx="15" ry="4.5" fill={lit} opacity="0.18" />
            <ellipse className="drone-rotor" cx={x} cy={y - 4} rx="15" ry="1.4" fill="#94a3b8" />
            <rect x={x - 3} y={y - 4} width="6" height="8" rx="1.5" fill="#1c2531" stroke="#94a3b8" strokeWidth="1" />
          </g>
        ))}
        <path d="M33 34 L42 28 H58 L67 34 L63 48 H37 Z" fill="#243041" stroke="#cbd5e1" strokeWidth="1.6" />
        <path d="M40 35 H60" stroke={lit} strokeWidth="2.5" />
        <circle cx="50" cy="51" r="6" fill="#0b1018" stroke="#94a3b8" strokeWidth="1.2" />
        <circle cx="50" cy="51" r="2.4" fill={lit} className="tower-blink" />
      </g>
    </svg>
  );
}

interface Target {
  x: number;
  y: number;
  vx: number;
  phase: number;
  hp: number;
  dead: number;
}

/**
 * Obrona powietrzna w tle (logowanie, zgoda aplikacji): drony nadlatują, wieże śledzą je i zestrzeliwują.
 * Przy ograniczonym ruchu rysuje jedną nieruchomą klatkę. `town` dodaje scenerię logowania: miasteczko na horyzoncie i duży radar wokół wież.
 */
export function DroneBattle({ className, town = false }: { className?: string; town?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const el = ref.current;
    const ctx = el?.getContext("2d");
    if (!el || !ctx) return;
    const calm = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let w = 0;
    let h = 0;
    const spawn = (i: number, anywhere: boolean): Target => {
      const dir = i % 2 ? -1 : 1;
      return { x: anywhere ? 0.1 + ((i * 0.37) % 0.8) : dir === 1 ? -0.05 : 1.05, y: 0.14 + ((i * 0.23) % 0.42), vx: dir * (0.035 + ((i * 7) % 5) * 0.008), phase: i * 1.7, hp: 3, dead: 0 };
    };
    const targets = Array.from({ length: 6 }, (_, i) => spawn(i, true));
    const towers = [0.16, 0.5, 0.84].map((x, i) => ({ x, angle: -Math.PI / 2, cool: i * 0.6, flash: 0 }));
    let shots: { x: number; y: number; t: number; target: number; tower: number }[] = [];
    let serial = targets.length;
    let time = 0;

    const resize = () => {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      w = el.clientWidth;
      h = el.clientHeight;
      el.width = Math.round(w * dpr);
      el.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const step = (dt: number) => {
      time += dt;
      for (const [i, d] of targets.entries()) {
        if (d.dead > 0) {
          d.dead += dt;
          d.y += dt * d.dead * 0.25;
          if (d.dead > 1.4) targets[i] = spawn((serial += 1), false);
          continue;
        }
        d.x += d.vx * dt;
        if (d.x < -0.08 || d.x > 1.08) targets[i] = spawn((serial += 1), false);
      }
      for (const [n, tower] of towers.entries()) {
        let best = -1;
        let dist = Infinity;
        for (const [i, d] of targets.entries()) {
          const k = Math.abs(d.x - tower.x);
          if (d.dead === 0 && d.x > 0.02 && d.x < 0.98 && k < dist) {
            best = i;
            dist = k;
          }
        }
        tower.cool -= dt;
        tower.flash = Math.max(0, tower.flash - dt);
        const d = targets[best];
        if (!d) continue;
        const want = Math.atan2((d.y - 0.72) * h, (d.x - tower.x) * w);
        tower.angle += (want - tower.angle) * Math.min(1, dt * 5);
        if (tower.cool <= 0) {
          tower.cool = 0.9 + ((serial + n) % 3) * 0.35;
          tower.flash = 0.12;
          shots.push({ x: tower.x, y: 0.72, t: 0, target: best, tower: n });
        }
      }
      for (const s of shots) {
        s.t += dt;
        const d = targets[s.target];
        if (s.t >= 0.35 && d && d.dead === 0) {
          d.hp -= 1;
          if (d.hp <= 0) d.dead = 0.001;
        }
      }
      shots = shots.filter((s) => s.t < 0.35);
    };

    const paint = () => {
      if (!w || !h) return;
      const bg = ctx.createLinearGradient(0, 0, 0, h);
      bg.addColorStop(0, "#070b12");
      bg.addColorStop(1, "#122032");
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, w, h);
      if (town) {
        drawTown(ctx, w, h, h * 0.6, time);
        drawRadar(ctx, w / 2, h * 0.77, w * 0.47, h * 0.165, time);
      } else {
        ctx.strokeStyle = "rgba(94,234,212,0.08)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (let x = 0; x < w; x += 40) {
          ctx.moveTo(x, 0);
          ctx.lineTo(x, h);
        }
        for (let y = 0; y < h; y += 40) {
          ctx.moveTo(0, y);
          ctx.lineTo(w, y);
        }
        ctx.stroke();
      }
      for (const d of targets) {
        const x = d.x * w;
        const y = (d.y + Math.sin(time * 2 + d.phase) * 0.008) * h;
        ctx.save();
        ctx.translate(x, y);
        ctx.rotate(d.dead * 5);
        ctx.globalAlpha = d.dead ? Math.max(0, 1 - d.dead / 1.4) : 1;
        ctx.strokeStyle = "#cbd5e1";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(-16, -6);
        ctx.lineTo(16, 6);
        ctx.moveTo(-16, 6);
        ctx.lineTo(16, -6);
        ctx.stroke();
        ctx.fillStyle = "rgba(148,163,184,0.7)";
        for (const [rx, ry] of [[-16, -8], [16, -8], [-16, 4], [16, 4]] as const) ctx.fillRect(rx - 8 * Math.abs(Math.sin(time * 37 + rx)), ry, 16 * Math.abs(Math.sin(time * 37 + rx)), 1.5);
        ctx.fillStyle = d.dead ? "#ff7a29" : "#ff5d52";
        ctx.beginPath();
        ctx.arc(0, 0, d.dead ? 5 + d.dead * 14 : 3.5, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
        if (d.dead) continue;
        ctx.strokeStyle = "rgba(255,93,82,0.6)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]] as const) {
          ctx.moveTo(x + sx * 24, y + sy * 9);
          ctx.lineTo(x + sx * 24, y + sy * 16);
          ctx.lineTo(x + sx * 17, y + sy * 16);
        }
        ctx.stroke();
      }
      for (const s of shots) {
        const d = targets[s.target];
        if (!d) continue;
        const k = s.t / 0.35;
        const at = (q: number) => [(s.x + (d.x - s.x) * q) * w, (s.y + (d.y - s.y) * q) * h] as const;
        ctx.strokeStyle = "#5eead4";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(...at(Math.max(0, k - 0.18)));
        ctx.lineTo(...at(k));
        ctx.stroke();
      }
      for (const tower of towers) {
        const x = tower.x * w;
        const y = 0.72 * h;
        ctx.fillStyle = "#0f1720";
        ctx.strokeStyle = "#64748b";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(x - 24, y + 44);
        ctx.lineTo(x - 9, y);
        ctx.lineTo(x + 9, y);
        ctx.lineTo(x + 24, y + 44);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
        ctx.save();
        ctx.translate(x, y);
        ctx.rotate(tower.angle);
        ctx.fillStyle = "#475569";
        ctx.fillRect(8, -5, 24, 3.5);
        ctx.fillRect(8, 2, 24, 3.5);
        if (tower.flash > 0) {
          ctx.fillStyle = "#fde68a";
          ctx.beginPath();
          ctx.arc(35, 0, 7, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();
        ctx.fillStyle = "#243041";
        ctx.beginPath();
        ctx.arc(x, y, 13, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#5eead4";
        ctx.beginPath();
        ctx.arc(x, y, 4, 0, Math.PI * 2);
        ctx.fill();
      }
    };

    let raf = 0;
    let last = performance.now();
    const frame = (now: number) => {
      raf = requestAnimationFrame(frame);
      step(Math.min(0.05, (now - last) / 1000));
      last = now;
      paint();
    };
    const onResize = () => {
      resize();
      paint();
    };
    onResize();
    window.addEventListener("resize", onResize);
    if (!calm) raf = requestAnimationFrame(frame);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
    };
  }, [town]);

  return <canvas ref={ref} aria-hidden data-testid="drone-battle" className={className} style={{ width: "100%", height: "100%" }} />;
}
