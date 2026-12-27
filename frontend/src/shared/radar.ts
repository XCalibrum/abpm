// SPDX-License-Identifier: LicenseRef-ABPM
/** Radar obrony powietrznej (styl „drony”): okręgi w perspektywie z opisem odległości i obracający się snop. */
export function drawRadar(ctx: CanvasRenderingContext2D, cx: number, cy: number, rx: number, ry: number, time: number): void {
  ctx.lineWidth = 1;
  ctx.strokeStyle = "rgba(94,234,212,0.14)";
  for (const k of [0.33, 0.66, 1]) {
    ctx.beginPath();
    ctx.ellipse(cx, cy, rx * k, ry * k, 0, 0, Math.PI * 2);
    ctx.stroke();
  }
  const sweep = time * 0.9;
  for (let i = 0; i < 10; i += 1) {
    ctx.fillStyle = `rgba(94,234,212,${0.09 * (1 - i / 10)})`;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.ellipse(cx, cy, rx, ry, 0, sweep - (i + 1) * 0.07, sweep - i * 0.07);
    ctx.closePath();
    ctx.fill();
  }
  ctx.font = "10px ui-monospace, monospace";
  ctx.fillStyle = "rgba(94,234,212,0.45)";
  ctx.textAlign = "left";
  for (const k of [0.33, 0.66, 1]) ctx.fillText(`${Math.round(k * 1500)} m`, cx + rx * k * 0.71 + 3, cy + ry * k * 0.71);
}
