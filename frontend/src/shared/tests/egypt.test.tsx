// SPDX-License-Identifier: LicenseRef-ABPM
import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Octopus } from "@/modules/agents/Octopus";
import { ClipOctopus } from "@/modules/chat/ClipOctopus";
import { SeaModel } from "@/modules/live/scene/model";
import { LoginOctopus } from "@/modules/shell/LoginOctopus";
import { StyledBackdrop } from "@/modules/shell/StyledBackdrop";
import { setLook } from "@/shared/look";

describe("styl Egipt", () => {
  afterEach(() => act(() => setLook("sea")));

  it("agent jest wielbłądem, który pokazuje konfigurację i zadania jako skarabeusze", () => {
    act(() => setLook("egypt"));
    const { container, getByTestId } = render(<Octopus color="teal" skills={2} tools={1} knowledge={0} load={0.5} tasks={3} variant="ships" accessory="glasses" />);
    expect(container.querySelector("[data-camel]")).not.toBeNull();
    expect(container.querySelector('[data-accessory="glasses"]')).not.toBeNull();
    expect(getByTestId("octo-ships").children).toHaveLength(3);
  });

  it("przy haśle wielbłąd zasłania oczy nogami", () => {
    act(() => setLook("egypt"));
    const { queryByTestId, rerender } = render(<LoginOctopus mood="idle" />);
    expect(queryByTestId("camel-hands")).toBeNull();
    rerender(<LoginOctopus mood="shy" />);
    expect(queryByTestId("camel-hands")).not.toBeNull();
  });

  it("wielbłąd zastępuje ośmiornicę przy zadaniu, a w tle jest Egipt", () => {
    act(() => setLook("egypt"));
    const clip = render(<ClipOctopus busy />);
    expect(clip.container.querySelector('[data-camel][data-mood="busy"]')).not.toBeNull();
    const back = render(<StyledBackdrop />);
    expect(back.getByTestId("egypt")).toBeInTheDocument();
    expect(back.getByTestId("egypt-crocodile")).toBeInTheDocument();
  });

  it("w Zatoce to wielbłąd atakuje, a udane zadanie kończy zjedzeniem skarabeusza", () => {
    const model = new SeaModel({ look: "egypt" });
    const run = { t: "", run_id: "r1", agent_id: "a", agent_name: "Analityk", avatar: { color: "teal" }, status: "running" as const, parent_run_id: null, conversation_id: null };
    model.apply({ type: "snapshot", snapshot: { t: "", runs: [run], slots: { used: 1, limit: 8 }, queued: 0, last_hour: { runs: 0, failed: 0, avg_ms: 0, cost_usd: 0 } } });
    model.apply({ type: "event", event: { kind: "run.finished", run_id: "r1", agent_id: "a", status: "succeeded" } as never });
    expect(model.ships.get("r1")?.phase).toBe("eaten");
    expect(model.octopi.get("a")!.dying).toBeNull();
  });
});
