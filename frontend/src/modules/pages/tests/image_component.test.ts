// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { newComponent, problem } from "../pagesApi";

describe("komponent Grafika", () => {
  it("bez zdjęcia jest błędem, ze zdjęciem poprawny i nie wymaga obiektu", () => {
    const c = newComponent("image", []);
    expect(c).toMatchObject({ type: "image", image_id: "", crop: null, width: 0 });
    expect(problem(c)).toBe("image");
    expect(problem({ ...c, image_id: "i1" })).toBeNull();
  });
});
