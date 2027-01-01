// SPDX-License-Identifier: LicenseRef-ABPM
import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Octopus } from "@/modules/agents/Octopus";
import { ClipOctopus } from "@/modules/chat/ClipOctopus";
import { SeaModel } from "@/modules/live/scene/model";
import { LoginOctopus } from "@/modules/shell/LoginOctopus";
import { StyledBackdrop } from "@/modules/shell/StyledBackdrop";
import { CRITTER_LOOKS, setLook } from "@/shared/look";
import { CRITTERS } from "@/shared/worlds";
import { SHOTS, TASKS, VARIANTS, variantOf, WORLD_IDS } from "@/shared/worlds/mascots";
import { AVATAR_HEX } from "@/modules/agents/AgentAvatar";

describe.each(WORLD_IDS)("styl %s", (world) => {
  afterEach(() => act(() => setLook("sea")));

  it("agent to postać stylu z dodatkami i zadaniami wokół", () => {
    act(() => setLook(world));
    const { container, getByTestId } = render(<Octopus color="teal" skills={2} tools={1} knowledge={0} load={0.5} tasks={3} variant="ships" accessory="glasses" />);
    expect(container.querySelector(`[data-mascot="${world}"]`)).not.toBeNull();
    expect(container.querySelector('[data-accessory="glasses"]')).not.toBeNull();
    expect(getByTestId("octo-ships").children).toHaveLength(3);
  });

  it("przy haśle zasłania oczy, przy zadaniu stoi ona, a w tle jest jej świat", () => {
    act(() => setLook(world));
    const login = render(<LoginOctopus mood="idle" />);
    expect(login.queryByTestId("mascot-hands")).toBeNull();
    login.rerender(<LoginOctopus mood="shy" />);
    expect(login.queryByTestId("mascot-hands")).not.toBeNull();
    const clip = render(<ClipOctopus busy />);
    expect(clip.container.querySelector(`[data-mascot="${world}"][data-mood="busy"]`)).not.toBeNull();
    expect(render(<StyledBackdrop />).getByTestId(`world-${world}`)).toBeInTheDocument();
  });

  it("w Zatoce udane zadanie kończy się jego zdobyciem, a agent nie przegrywa", () => {
    const model = new SeaModel({ look: world });
    const run = { t: "", run_id: "r1", agent_id: "a", agent_name: "Analityk", avatar: { color: "teal" }, status: "running" as const, parent_run_id: null, conversation_id: null };
    model.apply({ type: "snapshot", snapshot: { t: "", runs: [run], slots: { used: 1, limit: 8 }, queued: 0, last_hour: { runs: 0, failed: 0, avg_ms: 0, cost_usd: 0 } } });
    model.apply({ type: "event", event: { kind: "run.finished", run_id: "r1", agent_id: "a", status: "succeeded" } as never });
    expect(model.ships.get("r1")?.phase).toBe("eaten");
    expect(model.octopi.get("a")!.dying).toBeNull();
  });
});

describe("rejestr stylów z postacią", () => {
  it.each([["volcano", 4], ["elves", 4], ["dungeon", 6], ["cats", 6], ["dogs", 6], ["christmas", 6]] as const)("%s: kolory agentów dają wszystkie %i odmiany", (world, count) => {
    expect(new Set(Object.values(AVATAR_HEX).map((color) => variantOf(world, color))).size).toBe(count);
  });

  it("każdy styl ma postać i tło, a rysunki z danych są kompletne", () => {
    expect(Object.keys(CRITTERS).sort()).toEqual([...CRITTER_LOOKS].sort());
    for (const world of WORLD_IDS) {
      expect(TASKS[world].length).toBeGreaterThan(0);
      expect(SHOTS[world].length).toBeGreaterThan(0);
      for (const mascot of VARIANTS[world]) expect(mascot.shy.length).toBeGreaterThan(0);
    }
  });
});
