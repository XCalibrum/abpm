// SPDX-License-Identifier: LicenseRef-ABPM
/** Polyfille jsdom potrzebne React Flow (pomiar elementów) — kopia z xbpm `editor/canvas/tests`, lokalnie dla testów kanwy. */
const SIZE = { width: 160, height: 90 };

class FakeResizeObserver {
  constructor(private readonly callback: ResizeObserverCallback) {}
  observe(target: Element) {
    this.callback([{ target, contentRect: { ...SIZE } } as unknown as ResizeObserverEntry], this as unknown as ResizeObserver);
  }
  unobserve() {}
  disconnect() {}
}

class FakeMatrix {
  m22 = 1;
  constructor(transform?: string) {
    const scale = /scale\(([\d.]+)\)/.exec(transform ?? "");
    if (scale) this.m22 = Number(scale[1]);
  }
}

/** jsdom nie ma `elementFromPoint`; zwracamy ostatni element, którego dotknął wskaźnik. */
let lastPointerTarget: Element | null = null;

class FakePointerEvent extends MouseEvent {
  pointerId: number;
  pointerType: string;
  constructor(type: string, init: PointerEventInit = {}) {
    super(type, init);
    this.pointerId = init.pointerId ?? 1;
    this.pointerType = init.pointerType ?? "mouse";
  }
}

export function installFlowPolyfills() {
  // jsdom nie ma PointerEvent — bez niego `clientX/clientY` w zdarzeniach wskaźnika są gubione
  if (typeof (globalThis as { PointerEvent?: unknown }).PointerEvent === "undefined") Object.assign(globalThis, { PointerEvent: FakePointerEvent });
  for (const type of ["pointerdown", "pointermove", "pointerup", "mousedown", "mousemove", "mouseup", "click"]) {
    document.addEventListener(type, (e) => (lastPointerTarget = e.target as Element), true);
  }
  Object.defineProperty(document, "elementFromPoint", { configurable: true, value: () => lastPointerTarget });
  // d3-drag/d3-zoom czytają `event.view.document`, a user-event ustawia `view: null` — zdarzenia bez okna
  // nie dochodzą do d3 (testy nie przeciągają myszą; przeciąganie sprawdzamy klawiaturą i zdarzeniami DnD)
  document.addEventListener("mousedown", (e) => (e as MouseEvent).view === null && e.stopImmediatePropagation(), true);
  Object.assign(globalThis, { ResizeObserver: FakeResizeObserver, DOMMatrixReadOnly: FakeMatrix });
  Object.defineProperty(SVGElement.prototype, "getBBox", { configurable: true, value: () => ({ x: 0, y: 0, width: 40, height: 14 }) });
  Object.defineProperty(HTMLElement.prototype, "offsetWidth", { configurable: true, get: () => SIZE.width });
  Object.defineProperty(HTMLElement.prototype, "offsetHeight", { configurable: true, get: () => SIZE.height });
}

/** Atrapa `dataTransfer` do zdarzeń przeciągania (jsdom jej nie udostępnia). */
export function fakeDataTransfer(initial: Record<string, string> = {}) {
  const data = new Map(Object.entries(initial));
  return {
    get types() {
      return [...data.keys()];
    },
    setData: (type: string, value: string) => void data.set(type, value),
    getData: (type: string) => data.get(type) ?? "",
    dropEffect: "none",
    effectAllowed: "all",
  };
}
