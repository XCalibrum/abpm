// SPDX-License-Identifier: LicenseRef-ABPM
import { act, waitFor } from "@testing-library/react";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { setCanvasStyle } from "@/shared/look";
import { mockApi, renderApp } from "@/test/utils";
import { ProcessCanvas } from "../ProcessCanvas";
import type { ProcessSpec } from "../processApi";
import { installFlowPolyfills } from "./flow-polyfills";

beforeAll(() => installFlowPolyfills());

const SPEC = {
  name: "Faktury",
  description: "",
  pools: [{ id: "p1", name: "", agent_id: "a1" }],
  steps: [
    { id: "a", pool: "p1", kind: "task", title: "A", instructions: "x", max_rounds: 3 },
    { id: "z", pool: "p1", kind: "end", title: "Z", instructions: "", max_rounds: 3 },
  ],
  edges: [{ id: "a-z", source: "a", target: "z", kind: "next", condition: "" }],
  start: "a",
} as unknown as ProcessSpec;

describe("Styl schematu procesu", () => {
  it("ustawienie przełącza styl kanwy, a impulsy na przewodach są w neurolink, lawie i wodzie", async () => {
    mockApi({ "GET /settings/public": () => ({ json: { canvas: "neutral" } }) });
    const noop = vi.fn();
    const { container } = renderApp(<ProcessCanvas processId="x" spec={SPEC} pools={[]} issues={[]} onChange={noop} onOpenStep={noop} onOpenPool={noop} onOpenStart={noop} />);
    await waitFor(() => expect(container.querySelector("[data-canvas-style]")?.getAttribute("data-canvas-style")).toBe("neutral"));
    expect(container.querySelector(".abpm-wire-spark")).toBeNull();
    act(() => setCanvasStyle("neurolink"));
    await waitFor(() => expect(container.querySelector(".abpm-wire-spark")).not.toBeNull());
    act(() => setCanvasStyle("standard"));
    await waitFor(() => expect(container.querySelector(".abpm-wire-spark")).toBeNull());
    for (const [style, spark] of [["volcano", true], ["water", true], ["earth", false]] as const) {
      act(() => setCanvasStyle(style));
      await waitFor(() => expect(container.querySelector("[data-canvas-style]")?.getAttribute("data-canvas-style")).toBe(style));
      expect(container.querySelector(".abpm-wire-spark") !== null).toBe(spark);
    }
  });
});
