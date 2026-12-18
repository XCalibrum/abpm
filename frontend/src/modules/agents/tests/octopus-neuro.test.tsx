// SPDX-License-Identifier: LicenseRef-ABPM
import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { setLook } from "@/shared/look";
import { Octopus } from "../Octopus";

describe("Octopus w stylu neuro", () => {
  afterEach(() => act(() => setLook("sea")));

  it("w stylu morskim rysuje SVG, w neuro siatkę neuronową", () => {
    const { container } = render(<Octopus color="blue" skills={1} tools={1} knowledge={1} />);
    expect(container.querySelector("svg")).not.toBeNull();
    expect(container.querySelector("canvas")).toBeNull();
    act(() => setLook("neuro"));
    expect(container.querySelector("svg")).toBeNull();
    expect(container.querySelector("canvas")).not.toBeNull();
  });
});
