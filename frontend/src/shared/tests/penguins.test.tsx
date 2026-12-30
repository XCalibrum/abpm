// SPDX-License-Identifier: LicenseRef-ABPM
import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Octopus } from "@/modules/agents/Octopus";
import { ClipOctopus } from "@/modules/chat/ClipOctopus";
import { LoginOctopus } from "@/modules/shell/LoginOctopus";
import { StyledBackdrop } from "@/modules/shell/StyledBackdrop";
import { setLook } from "@/shared/look";

describe("styl pingwiny", () => {
  afterEach(() => act(() => setLook("sea")));

  it("agent jest pingwinem, który pokazuje konfigurację i zadania jako ryby", () => {
    act(() => setLook("penguins"));
    const { container, getByTestId } = render(<Octopus color="teal" skills={2} tools={1} knowledge={0} load={0.5} tasks={3} variant="ships" accessory="glasses" />);
    expect(container.querySelector("[data-penguin]")).not.toBeNull();
    expect(container.querySelector('[data-accessory="glasses"]')).not.toBeNull();
    expect(getByTestId("octo-ships").children).toHaveLength(3);
  });

  it("przy haśle pingwin zasłania oczy skrzydłami", () => {
    act(() => setLook("penguins"));
    const { queryByTestId, rerender } = render(<LoginOctopus mood="idle" />);
    expect(queryByTestId("penguin-hands")).toBeNull();
    rerender(<LoginOctopus mood="shy" />);
    expect(queryByTestId("penguin-hands")).not.toBeNull();
  });

  it("pingwin zastępuje ośmiornicę przy zadaniu, a w tle jest Antarktyda", () => {
    act(() => setLook("penguins"));
    const clip = render(<ClipOctopus busy />);
    expect(clip.container.querySelector('[data-penguin][data-mood="busy"]')).not.toBeNull();
    const back = render(<StyledBackdrop />);
    expect(back.getByTestId("antarctic")).toBeInTheDocument();
  });
});
