// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Diagram przejść wartości w stylu schematu procesu: wartości przeciąga się z listy na płótno i łączy strzałkami
 *.
 * Kierunek to kierunek ciągnięcia, obojętnie z której kropki. Klik w strzałkę pokazuje krzyżyk do usunięcia.
 * Bez myszy: klik w wartość dodaje ją, klik w dwa uchwyty po kolei łączy.
 */
import { Background, BackgroundVariant, BaseEdge, ConnectionMode, Controls, EdgeLabelRenderer, Handle, MarkerType, Panel, Position, ReactFlow, ReactFlowProvider, useConnection, useInternalNode, useNodesState, useReactFlow, type Connection, type Edge, type EdgeProps, type FinalConnectionState, type Node, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import "@/modules/process_editor/canvas.css";
import { Flag, GripVertical, LayoutGrid, X } from "lucide-react";
import { createContext, memo, useContext, useEffect, useMemo, useState } from "react";
import { Button } from "@/modules/design_system/Button";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { useCanvasDirection } from "@/shared/look";
import { useTheme } from "@/shared/theme";
import { arrange, STEP } from "./flowLayout";
import type { ObjectOption, Transitions } from "./ObjectsPage";
import { usePointerDrag } from "./usePointerDrag";

export const NO_FLOW: Transitions = { edges: [], start: [], positions: {} };

/** „Układaj automatycznie” to wybór użytkownika w tej przeglądarce, wspólny dla wszystkich diagramów. */
const AUTO_KEY = "abpm.flow.auto";

type ValueNode = Node<{ label: string; start: boolean; onlyStarts: boolean }, "value">;

const Board = createContext<{ readOnly: boolean; horizontal: boolean; toggleStart: (key: string) => void; remove: (key: string) => void; disconnect: (source: string, target: string) => void } | null>(null);

const ValueCard = memo(function ValueCard({ id, data }: NodeProps<ValueNode>) {
  const t = useT();
  const board = useContext(Board)!;
  const dot = "!h-4 !w-4 !border-2 !border-surface !bg-accent";
  // trwa ciągnięcie strzałki z innego kafelka: ten można wskazać w całości, nie tylko jego kropkę
  const aimable = useConnection((c) => c.inProgress && c.fromNode.id !== id);
  return (
    <div className={cn("flex w-44 items-stretch overflow-hidden rounded-xl border bg-surface shadow-md", data.start ? "border-accent" : "border-border", aimable && "hover:border-accent hover:ring-2 hover:ring-accent")}>
      <span aria-hidden className="w-1.5 shrink-0 bg-accent" />
      <Handle type="source" id="in" position={board.horizontal ? Position.Left : Position.Top} className={dot} aria-label={t("obj.flow.into", { name: data.label })} />
      <div className="flex min-w-0 flex-1 items-center gap-1 py-2 pl-2 pr-1">
        <span className="min-w-0 flex-1">
          <span className="block break-words text-sm font-medium">{data.label}</span>
          {data.start && <span className="block text-xs text-accent">{t("obj.flow.start")}</span>}
        </span>
        {!board.readOnly && (
          <span className="nodrag flex flex-col">
            <button type="button" aria-pressed={data.start} aria-label={t("obj.flow.start_toggle", { name: data.label })} title={t("obj.flow.start_toggle", { name: data.label })} onClick={() => board.toggleStart(id)} className={cn("grid h-6 w-6 place-items-center rounded hover:bg-raised", data.start ? "text-accent" : "text-muted")}>
              <Flag size={13} aria-hidden />
            </button>
            <button type="button" aria-label={t("obj.flow.remove_value", { name: data.label })} title={t("obj.flow.remove_value", { name: data.label })} onClick={() => board.remove(id)} className="grid h-6 w-6 place-items-center rounded text-muted hover:bg-raised hover:text-danger">
              <X size={13} aria-hidden />
            </button>
          </span>
        )}
      </div>
      <Handle type="source" id="out" position={board.horizontal ? Position.Right : Position.Bottom} className={dot} aria-label={t("obj.flow.from", { name: data.label })} />
    </div>
  );
});

const NODE_TYPES = { value: ValueCard };

/** Punkt na brzegu kafelka w stronę drugiego końca strzałki. */
function border(at: { x: number; y: number }, size: { w: number; h: number }, to: { x: number; y: number }) {
  const dx = to.x - at.x;
  const dy = to.y - at.y;
  const scale = Math.min(size.w / 2 / Math.abs(dx || 1e-6), size.h / 2 / Math.abs(dy || 1e-6), 1);
  return { x: at.x + dx * scale, y: at.y + dy * scale };
}

/** Prosta strzałka od brzegu do brzegu, niezależnie od tego, gdzie leży cel. Para w obie strony to dwie linie. */
const StraightLink = memo(function StraightLink({ id, source, target, style, markerEnd, data, selected }: EdgeProps<Edge<{ both: boolean; from: string; to: string }>>) {
  const t = useT();
  const board = useContext(Board)!;
  const ends = [useInternalNode(source), useInternalNode(target)].map((node) => {
    if (!node) return null;
    const size = { w: node.measured?.width ?? 176, h: node.measured?.height ?? 52 };
    return { size, at: { x: node.internals.positionAbsolute.x + size.w / 2, y: node.internals.positionAbsolute.y + size.h / 2 } };
  });
  const [from, to] = ends;
  if (!from || !to) return null;
  const length = Math.hypot(to.at.x - from.at.x, to.at.y - from.at.y) || 1;
  const shift = data?.both ? 9 : 0;
  const side = { x: (-(to.at.y - from.at.y) / length) * shift, y: ((to.at.x - from.at.x) / length) * shift };
  const a = border(from.at, from.size, to.at);
  const b = border(to.at, to.size, from.at);
  const names = { from: data?.from ?? source, to: data?.to ?? target };
  return (
    <>
      <BaseEdge id={id} path={`M ${a.x + side.x} ${a.y + side.y} L ${b.x + side.x} ${b.y + side.y}`} style={style} markerEnd={markerEnd} interactionWidth={18} />
      {selected && !board.readOnly && (
        <EdgeLabelRenderer>
          <button type="button" aria-label={t("obj.flow.delete_picked", names)} title={t("obj.flow.delete_picked", names)} onClick={() => board.disconnect(source, target)} className="nodrag nopan pointer-events-auto absolute z-10 grid h-6 w-6 place-items-center rounded-full border border-danger bg-surface text-danger shadow-md hover:bg-danger/10" style={{ transform: `translate(-50%, -50%) translate(${(a.x + b.x) / 2 + side.x}px, ${(a.y + b.y) / 2 + side.y}px)` }}>
            <X size={13} aria-hidden />
          </button>
        </EdgeLabelRenderer>
      )}
    </>
  );
});

const EDGE_TYPES = { link: StraightLink };

/** Wartości na płótnie: te z położeniem albo w strzałkach. Bez położenia układają się same. */
function placed(options: ObjectOption[], flow: Transitions, horizontal: boolean): Record<string, { x: number; y: number }> {
  const out = { ...flow.positions };
  const used = new Set(flow.edges.flatMap((e) => [e.source, e.target]));
  const keys = options.map((o) => o.key).filter((k) => used.has(k));
  if (keys.every((k) => out[k])) return out;
  const auto = arrange(keys, flow, horizontal);
  for (const key of keys) out[key] ??= auto[key]!;
  return out;
}

function Canvas({ options, flow, onChange, readOnly }: { options: ObjectOption[]; flow: Transitions; onChange: (next: Transitions) => void; readOnly: boolean }) {
  const t = useT();
  const theme = useTheme();
  const horizontal = useCanvasDirection() === "horizontal";
  const rf = useReactFlow();
  const [picked, setPicked] = useState<string | null>(null);
  const [auto, setAuto] = useState(() => localStorage.getItem(AUTO_KEY) === "1");
  const positions = useMemo(() => placed(options, flow, horizontal), [options, flow, horizontal]);
  const label = (key: string) => options.find((o) => o.key === key)?.label ?? key;
  const shown = useMemo(
    (): ValueNode[] => options.filter((o) => positions[o.key]).map((o) => ({ id: o.key, type: "value", position: positions[o.key]!, data: { label: o.label, start: flow.start.includes(o.key), onlyStarts: flow.start.length > 0 } })),
    [options, positions, flow.start],
  );
  const [nodes, setNodes, onNodesChange] = useNodesState<ValueNode>(shown);
  useEffect(() => setNodes(shown), [shown, setNodes]);
  const edges = useMemo(
    (): Edge[] =>
      flow.edges.map((e) => {
        const id = `${e.source} ${e.target}`;
        const color = id === picked ? "rgb(var(--danger))" : "rgb(var(--accent))";
        const both = flow.edges.some((o) => o.source === e.target && o.target === e.source);
        return { id, source: e.source, target: e.target, type: "link", data: { both, from: label(e.source), to: label(e.target) }, selected: id === picked, style: { stroke: color, strokeWidth: 2 }, markerEnd: { type: MarkerType.ArrowClosed, color, width: 18, height: 18 }, ariaLabel: t("obj.flow.edge", { from: label(e.source), to: label(e.target) }) };
      }),
    // etykiety bierze z `options`
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [flow.edges, picked, options, t],
  );

  // dopasowanie po przerysowaniu kafelków w nowych miejscach
  const fit = () => setTimeout(() => void rf.fitView({ maxZoom: 1, padding: 0.2 }), 50);
  const arranged = (next: Transitions) => arrange(options.map((o) => o.key).filter((k) => next.positions[k]), next, horizontal);
  /** `moved` to ręczne przesunięcie: zostaje do następnej zmiany strzałek albo wartości. */
  const change = (next: Partial<Transitions>, moved = false) => {
    const merged = { ...flow, positions, ...next };
    if (!auto || moved) return onChange(merged);
    onChange({ ...merged, positions: arranged(merged) });
    fit();
  };
  const place = (key: string, at?: { x: number; y: number }) => {
    if (positions[key]) return;
    const n = Object.keys(positions).length;
    const free = horizontal ? { x: Math.floor(n / 3) * STEP.x, y: (n % 3) * STEP.y } : { x: (n % 3) * STEP.x, y: Math.floor(n / 3) * STEP.y };
    change({ positions: { ...positions, [key]: at ?? free } });
  };
  const connect = (c: Connection) => {
    if (!c.source || !c.target || c.source === c.target || flow.edges.some((e) => e.source === c.source && e.target === c.target)) return;
    change({ edges: [...flow.edges, { source: c.source, target: c.target }] });
  };
  // Delete i Backspace usuwają wskazaną strzałkę
  useEffect(() => {
    if (!picked || readOnly) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Delete" && event.key !== "Backspace") return;
      const edge = flow.edges.find((e) => `${e.source} ${e.target}` === picked);
      if (edge) disconnect(edge.source, edge.target);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  /** Strzałka puszczona na kafelku obok kropki też łączy. */
  const connectOnCard = (event: MouseEvent | TouchEvent, state: FinalConnectionState) => {
    if (state.isValid || !state.fromNode) return;
    const at = "changedTouches" in event ? event.changedTouches[0]! : event;
    const over = document.elementFromPoint(at.clientX, at.clientY)?.closest(".react-flow__node")?.getAttribute("data-id");
    if (!over) return;
    connect({ source: state.fromNode.id, target: over, sourceHandle: null, targetHandle: null });
  };
  const disconnect = (source: string, target: string) => {
    setPicked(null);
    change({ edges: flow.edges.filter((e) => e.source !== source || e.target !== target) });
  };
  const remove = (key: string) => {
    const rest = { ...positions };
    delete rest[key];
    change({ positions: rest, edges: flow.edges.filter((e) => e.source !== key && e.target !== key), start: flow.start.filter((k) => k !== key) });
  };
  const toggleStart = (key: string) => change({ start: flow.start.includes(key) ? flow.start.filter((k) => k !== key) : [...flow.start, key] });
  const drag = usePointerDrag<string>("[data-flow-canvas]", (key, _target, at) => {
    const point = rf.screenToFlowPosition(at);
    place(key, { x: Math.round(point.x - 88), y: Math.round(point.y - 25) });
  });
  const waiting = options.filter((o) => !positions[o.key]);
  const autoLayout = () => {
    onChange({ ...flow, positions: arranged({ ...flow, positions }) });
    fit();
  };
  const toggleAuto = (on: boolean) => {
    setAuto(on);
    localStorage.setItem(AUTO_KEY, on ? "1" : "0");
    if (on) autoLayout();
  };

  return (
    <div className="space-y-3">
      {!readOnly && (
        <section aria-label={t("obj.flow.values")} className="space-y-1.5">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">{t("obj.flow.values")}</h3>
          {waiting.length === 0 ? (
            <p className="text-sm text-muted">{t("obj.flow.all_placed")}</p>
          ) : (
            <ul className="flex flex-wrap gap-1.5">
              {waiting.map((o) => (
                <li key={o.key}>
                  <button type="button" aria-label={t("obj.flow.place", { name: o.label })} onPointerDown={(e) => drag.arm(e, o.key, o.label)} onClick={() => place(o.key)} className="flex touch-none cursor-grab select-none items-center gap-1.5 rounded-md border border-border bg-raised px-2 py-1.5 text-sm shadow-sm hover:border-accent">
                    <GripVertical size={14} aria-hidden className="text-muted" />
                    <span className="break-words">{o.label}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
      <div data-flow-canvas="board" className={cn("abpm-canvas h-[30rem] overflow-hidden rounded-lg border-2", drag.dragging && drag.over ? "border-accent" : "border-border")}>
        <Board.Provider value={{ readOnly, horizontal, toggleStart, remove, disconnect }}>
          <ReactFlow
            key={horizontal ? "h" : "v"}
            nodes={nodes}
            edges={edges}
            nodeTypes={NODE_TYPES}
            edgeTypes={EDGE_TYPES}
            colorMode={theme.resolved}
            onNodesChange={onNodesChange}
            onNodeDragStop={(_e, node) => change({ positions: { ...positions, [node.id]: { x: Math.round(node.position.x), y: Math.round(node.position.y) } } }, true)}
            onConnect={connect}
            onConnectEnd={connectOnCard}
            connectionRadius={40}
            connectionMode={ConnectionMode.Loose}
            onEdgeClick={(_e, edge) => setPicked(edge.id)}
            onPaneClick={() => setPicked(null)}
            nodesDraggable={!readOnly}
            nodesConnectable={!readOnly}
            deleteKeyCode={null}
            fitView
            fitViewOptions={{ maxZoom: 1, padding: 0.2 }}
            minZoom={0.3}
          >
            <Background variant={BackgroundVariant.Dots} gap={28} size={1.5} />
            <Controls showInteractive={false} />
            {!readOnly && (
              <Panel position="top-right" className="flex items-center gap-2">
                <label className="flex cursor-pointer items-center gap-1.5 rounded-md border border-border bg-surface px-2.5 py-1.5 text-sm shadow-md">
                  <input type="checkbox" checked={auto} onChange={(e) => toggleAuto(e.target.checked)} />
                  {t("obj.flow.arrange_auto")}
                </label>
                <Button type="button" variant="secondary" className="shadow-md" onClick={autoLayout}>
                  <LayoutGrid size={14} aria-hidden /> {t("obj.flow.arrange")}
                </Button>
              </Panel>
            )}
          </ReactFlow>
        </Board.Provider>
      </div>
      <section aria-label={t("obj.flow.links")} className="space-y-1.5">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">{t("obj.flow.links")}</h3>
        {flow.edges.length === 0 ? (
          <p className="text-sm text-muted">{t("obj.flow.no_links")}</p>
        ) : (
          <ul className="flex flex-wrap gap-1.5">
            {flow.edges.map((e) => {
              const id = `${e.source} ${e.target}`;
              return (
                <li key={id} className={cn("flex items-center gap-1 rounded-full border py-0.5 pl-2.5 pr-1 text-sm", id === picked ? "border-danger bg-danger/10" : "border-border")}>
                  <span className="break-words">
                    {label(e.source)} → {label(e.target)}
                  </span>
                  {!readOnly && (
                    <button type="button" aria-label={t("obj.flow.remove_link", { from: label(e.source), to: label(e.target) })} onClick={() => disconnect(e.source, e.target)} className="grid h-5 w-5 place-items-center rounded-full text-muted hover:bg-raised hover:text-danger">
                      <X size={12} aria-hidden />
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>
      {drag.ghost}
    </div>
  );
}

export function FlowBoard(props: { options: ObjectOption[]; flow: Transitions; onChange: (next: Transitions) => void; readOnly?: boolean }) {
  return (
    <ReactFlowProvider>
      <Canvas {...props} readOnly={!!props.readOnly} />
    </ReactFlowProvider>
  );
}
