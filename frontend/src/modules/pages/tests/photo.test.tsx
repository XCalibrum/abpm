// SPDX-License-Identifier: LicenseRef-ABPM
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { pagePhoto, setLook } from "@/shared/look";
import { StyledFrame } from "../PageStyle";

vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response("{}", { headers: { "Content-Type": "application/json" } }))));

const banner = (look: string) => {
  render(
    <StyledFrame scope="test" css="" look={look}>
      treść
    </StyledFrame>,
  );
  return screen.getByTestId("page-photo").getAttribute("src");
};

afterEach(() => {
  cleanup();
  pagePhoto.set(false);
  setLook("sea");
});

describe("zdjęcie na górze strony", () => {
  it("styl „Zwykły” bierze tło wybranego motywu, inne style mają własne", () => {
    act(() => {
      pagePhoto.set(true);
      setLook("cats");
    });
    expect(banner("plain")).toBe("/photo/cats/day.webp");
    cleanup();
    expect(banner("neon")).toBe("/photo/pages/neon.webp");
  });
});
