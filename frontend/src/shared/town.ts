// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Sceneria logowania w stylu „drony”: nocne miasteczko pod obroną. Księżyc, wzgórza, domy z oświetlonymi oknami,
 * reflektory przeszukujące niebo i siatka terenu przed zabudową. `hy` to wysokość horyzontu w pikselach.
 */
import { seeded } from "./ocean";

export function drawTown(ctx: CanvasRenderingContext2D, w: number, h: number, hy: number, time: number): void {
  // gwiazdy i księżyc
  ctx.fillStyle = "rgba(200,225,255,0.5)";
  for (let i = 0; i < 60; i += 1) ctx.fillRect(seeded(i + 11) * w, seeded(i + 71) * hy * 0.8, 1, 1);
  const mx = w * 0.8;
  const my = h * 0.13;
  ctx.fillStyle = "rgba(226,232,240,0.07)";
  ctx.beginPath();
  ctx.arc(mx, my, 46, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#cbd5e1";
  ctx.beginPath();
  ctx.arc(mx, my, 20, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "rgba(100,116,139,0.35)";
  for (const [dx, dy, r] of [[-6, -5, 4], [7, 3, 5], [-3, 9, 2.5]] as const) {
    ctx.beginPath();
    ctx.arc(mx + dx, my + dy, r, 0, Math.PI * 2);
    ctx.fill();
  }

  // reflektory: dwa snopy kołyszące się nad dachami
  for (const [i, at] of [0.3, 0.68].entries()) {
    const lean = Math.sin(time * 0.35 + i * 2.4) * 0.45;
    const x = w * at;
    const beam = ctx.createLinearGradient(0, hy, 0, hy * 0.15);
    beam.addColorStop(0, "rgba(190,230,255,0.13)");
    beam.addColorStop(1, "rgba(190,230,255,0)");
    ctx.fillStyle = beam;
    ctx.beginPath();
    ctx.moveTo(x - 3, hy);
    ctx.lineTo(x + Math.tan(lean - 0.07) * hy, 0);
    ctx.lineTo(x + Math.tan(lean + 0.07) * hy, 0);
    ctx.lineTo(x + 3, hy);
    ctx.closePath();
    ctx.fill();
  }

  // wzgórza
  ctx.fillStyle = "#0e1b29";
  ctx.beginPath();
  ctx.moveTo(0, hy);
  for (let x = 0; x <= w + 12; x += 12) ctx.lineTo(x, hy - h * (0.07 + 0.035 * Math.sin((x / w) * 7 + 1) + 0.018 * Math.sin((x / w) * 17)));
  ctx.lineTo(w, hy);
  ctx.closePath();
  ctx.fill();

  // domy: ze spadzistym dachem i kominem, czasem blok albo maszt z czerwoną lampką
  let x = -10;
  for (let i = 0; x < w; i += 1) {
    const block = i % 9 === 4;
    const width = block ? 30 : 26 + seeded(i + 31) * 30;
    const wall = block ? 62 + seeded(i + 41) * 26 : 18 + seeded(i + 41) * 18;
    const top = hy - wall;
    ctx.fillStyle = "#070d15";
    ctx.fillRect(x, top, width, wall);
    if (block) {
      ctx.fillRect(x + width / 2 - 1, top - 16, 2, 16);
      if (Math.sin(time * 2 + i) > 0.5) {
        ctx.fillStyle = "#ff5d52";
        ctx.fillRect(x + width / 2 - 2, top - 19, 4, 4);
      }
    } else {
      ctx.fillRect(x + width * 0.68, top - 14, 5, 14);
      ctx.beginPath();
      ctx.moveTo(x - 3, top);
      ctx.lineTo(x + width / 2, top - 10 - seeded(i + 51) * 9);
      ctx.lineTo(x + width + 3, top);
      ctx.closePath();
      ctx.fill();
    }
    ctx.fillStyle = "rgba(253,224,138,0.75)";
    for (let row = 0; row * 13 + 14 < wall; row += 1) {
      for (let col = 0; col * 11 + 11 < width; col += 1) {
        if (seeded(i * 97 + row * 13 + col + 5) > 0.68) ctx.fillRect(x + 5 + col * 11, top + 6 + row * 13, 4, 5);
      }
    }
    x += width + 4 + seeded(i + 61) * 14;
  }

  // teren przed miasteczkiem: linie zbiegają się na horyzoncie
  const ground = ctx.createLinearGradient(0, hy, 0, h);
  ground.addColorStop(0, "#0f2230");
  ground.addColorStop(1, "#0a121c");
  ctx.fillStyle = ground;
  ctx.fillRect(0, hy, w, h - hy);
  ctx.lineWidth = 1;
  ctx.strokeStyle = "rgba(94,234,212,0.1)";
  ctx.beginPath();
  for (let i = -8; i <= 8; i += 1) {
    ctx.moveTo(w / 2 + i * w * 0.03, hy);
    ctx.lineTo(w / 2 + i * w * 0.19, h);
  }
  for (let i = 1; i <= 7; i += 1) {
    const y = hy + (h - hy) * (i / 7) ** 1.7;
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
  }
  ctx.stroke();
  ctx.strokeStyle = "rgba(94,234,212,0.35)";
  ctx.beginPath();
  ctx.moveTo(0, hy);
  ctx.lineTo(w, hy);
  ctx.stroke();
}
