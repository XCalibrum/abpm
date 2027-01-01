// SPDX-License-Identifier: LicenseRef-ABPM
/** Przykładowy proces obok ustawień schematu: ta sama kanwa co w procesach, tylko do oglądania. */
import { ProcessCanvas } from "@/modules/process_editor/ProcessCanvas";
import type { ProcessSpec } from "@/modules/process_editor/processApi";
import { useT } from "@/shared/i18n";

const nothing = () => undefined;

export function CanvasPreview() {
  const t = useT();
  const step = (id: string, kind: "task" | "gate" | "end") => ({ id, pool: "p1", kind, title: t(`process.kind.${kind}`), instructions: "-", max_rounds: 3 });
  const spec: ProcessSpec = {
    name: "",
    description: "",
    pools: [{ id: "p1", name: "", agent_id: "preview" }],
    steps: [step("g", "gate"), step("b", "task"), step("z", "end")],
    edges: [
      { id: "g-b", source: "g", target: "b", kind: "next", condition: "1" },
      { id: "g-z", source: "g", target: "z", kind: "next", condition: "2" },
      { id: "b-z", source: "b", target: "z", kind: "next", condition: "" },
    ],
    start: "g",
  };
  // kanwa mierzy swoje bloczki: bez tego interfejsu (np. w testach) przykładu nie ma
  if (typeof ResizeObserver === "undefined") return null;
  return (
    <div role="group" aria-label={t("pages.style.preview")} {...{ inert: "" }} className="pointer-events-none min-w-0 select-none">
      <ProcessCanvas readOnly preview processId="settings-preview" heightClass="h-80" spec={spec} pools={[{ id: "p1", name: "", agent_id: "preview", agent_name: null, avatar: { color: "blue", variant: 1 }, missing: false }]} issues={[]} onChange={nothing} onOpenStep={nothing} onOpenPool={nothing} onOpenStart={nothing} />
    </div>
  );
}
