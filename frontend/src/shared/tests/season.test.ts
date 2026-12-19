// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { isSeason, readSeason, setSeason } from "../season";

describe("season", () => {
  it("przyjmuje tylko znane sezony i pamięta wybór", () => {
    expect(isSeason("christmas")).toBe(true);
    expect(isSeason("lato")).toBe(false);
    setSeason("winter");
    expect(readSeason()).toBe("winter");
    expect(localStorage.getItem("abpm.season.cache")).toBe("winter");
    setSeason("none");
  });
});
