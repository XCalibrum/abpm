// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Styl „ołówek” dla dużego, animowanego płótna, liczony na karcie graficznej. To samo co filtr SVG `abpm-lines`
 * (`look.ts`): rozmycie, wykrycie krawędzi, grafitowa kreska, sklejenie odcinków. Filtr SVG na całym ekranie
 * przeglądarka liczyła od nowa w każdej klatce i komputer się przycinał, a tu są to trzy przebiegi shadera.
 */

export interface Pencil {
  /** Przerysowuje ``source`` (płótno 2D tej samej wielkości) ołówkiem na płótnie docelowym. */
  draw(source: HTMLCanvasElement): void;
  destroy(): void;
}

const VERTEX = `
attribute vec2 p;
uniform float flip;
varying vec2 uv;
void main() {
  uv = p * 0.5 + 0.5;
  gl_Position = vec4(p.x, p.y * flip, 0.0, 1.0);
}`;

const HEAD = `
precision mediump float;
uniform sampler2D tex;
uniform vec2 px;
varying vec2 uv;
vec4 at(float x, float y) { return texture2D(tex, uv + vec2(x, y) * px); }
`;

/** Rozmycie Gaussa 5×5 w dziewięciu próbkach: próbka między dwoma pikselami bierze od razu oba. */
function blur(sigma: number): { offset: string; side: string; mid: string } {
  const g = [0, 1, 2].map((i) => Math.exp(-(i * i) / (2 * sigma * sigma)));
  const total = g[0]! + 2 * (g[1]! + g[2]!);
  const side = (g[1]! + g[2]!) / total;
  return { offset: ((g[1]! + 2 * g[2]!) / (g[1]! + g[2]!)).toFixed(4), side: side.toFixed(4), mid: (g[0]! / total).toFixed(4) };
}

function nineTaps(sigma: number): string {
  const { offset: o, side: s, mid: m } = blur(sigma);
  return `at(0.0, 0.0) * ${m} * ${m}
    + (at(${o}, 0.0) + at(-${o}, 0.0) + at(0.0, ${o}) + at(0.0, -${o})) * ${m} * ${s}
    + (at(${o}, ${o}) + at(-${o}, ${o}) + at(${o}, -${o}) + at(-${o}, -${o})) * ${s} * ${s}`;
}

const SOFTEN = `${HEAD}
void main() { gl_FragColor = ${nineTaps(1.3)}; }`;

/** Siła krawędzi (Laplasjan w obie strony) jako gęstość grafitu. */
const EDGES = `${HEAD}
void main() {
  vec3 sum = at(-1.0, -1.0).rgb + at(0.0, -1.0).rgb + at(1.0, -1.0).rgb + at(-1.0, 0.0).rgb
    + at(1.0, 0.0).rgb + at(-1.0, 1.0).rgb + at(0.0, 1.0).rgb + at(1.0, 1.0).rgb;
  vec3 e = min(abs(sum - 8.0 * at(0.0, 0.0).rgb), 1.0);
  float a = clamp(2.4 * (e.r + e.g + e.b), 0.0, 1.0);
  gl_FragColor = vec4(clamp(3.0 * a - 0.6, 0.0, 1.0));
}`;

/** Lekkie rozmycie i wzmocnienie sklejają przerywane odcinki, potem kolor rysika (premultiplied alpha). */
const INK = `${HEAD}
void main() {
  vec4 v = ${nineTaps(1)};
  float a = clamp(1.7 * v.a - 0.05, 0.0, 1.0);
  gl_FragColor = vec4(vec3(0.16, 0.16, 0.19) * a, a);
}`;

/** ``null``, gdy przeglądarka nie daje WebGL: wtedy płótno rysuje się zwyczajnie, bez ołówka. */
export function createPencil(target: HTMLCanvasElement): Pencil | null {
  const gl = target.getContext("webgl", { antialias: false, depth: false, stencil: false }) as WebGLRenderingContext | null;
  if (!gl || typeof gl.createShader !== "function") return null;

  const build = (fragment: string) => {
    const program = gl.createProgram()!;
    for (const [type, code] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, fragment]] as const) {
      const shader = gl.createShader(type)!;
      gl.shaderSource(shader, code);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
      gl.deleteShader(shader);
    }
    gl.bindAttribLocation(program, 0, "p");
    gl.linkProgram(program);
    return { program, px: gl.getUniformLocation(program, "px"), flip: gl.getUniformLocation(program, "flip") };
  };
  const texture = () => {
    const t = gl.createTexture()!;
    gl.bindTexture(gl.TEXTURE_2D, t);
    for (const [name, value] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]] as const) {
      gl.texParameteri(gl.TEXTURE_2D, name, value);
    }
    return t;
  };

  const passes = [build(SOFTEN), build(EDGES), build(INK)];
  const input = texture();
  const steps = [0, 1].map(() => ({ tex: texture(), frame: gl.createFramebuffer()! }));
  const quad = gl.createBuffer()!;
  gl.bindBuffer(gl.ARRAY_BUFFER, quad);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  let width = 0;
  let height = 0;

  return {
    draw(source) {
      const w = source.width;
      const h = source.height;
      if (!w || !h) return;
      if (w !== width || h !== height) {
        [width, height] = [w, h];
        for (const s of steps) {
          gl.bindTexture(gl.TEXTURE_2D, s.tex);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
          gl.bindFramebuffer(gl.FRAMEBUFFER, s.frame);
          gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, s.tex, 0);
        }
      }
      gl.bindTexture(gl.TEXTURE_2D, input);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
      gl.viewport(0, 0, w, h);
      gl.bindBuffer(gl.ARRAY_BUFFER, quad);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      let from = input;
      passes.forEach((pass, i) => {
        const step = steps[i];
        gl.bindFramebuffer(gl.FRAMEBUFFER, step?.frame ?? null);
        gl.useProgram(pass.program);
        gl.uniform2f(pass.px, 1 / w, 1 / h);
        // w buforach pośrednich wiersze idą jak w źródle, odwracamy dopiero na ekranie
        gl.uniform1f(pass.flip, step ? 1 : -1);
        gl.bindTexture(gl.TEXTURE_2D, from);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        if (step) from = step.tex;
      });
    },
    destroy() {
      for (const p of passes) gl.deleteProgram(p.program);
      for (const s of steps) {
        gl.deleteTexture(s.tex);
        gl.deleteFramebuffer(s.frame);
      }
      gl.deleteTexture(input);
      gl.deleteBuffer(quad);
    },
  };
}
