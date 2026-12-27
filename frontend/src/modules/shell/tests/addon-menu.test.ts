// SPDX-License-Identifier: LicenseRef-ABPM
import { Cable, Gamepad2 } from "lucide-react";
import { NAV_GROUPS, withAddons } from "../nav";

const system = (menu: { label: string; after?: string; nested?: boolean; icon?: string }) => withAddons(NAV_GROUPS, [{ id: "x", menu }])[0]!.items;

describe("dodatek w menu", () => {
  it("domyślnie jest wcięty pod wskazaną pozycją i ma ikonę dodatku", () => {
    const item = system({ label: "X", after: "/tasks" }).at(-1)!;
    expect(item).toMatchObject({ to: "/addons/x", nested: true });
    expect(item.icon).toBe(Cable);
    expect(item.permission).toBeUndefined();
  });

  it("może stać na tym samym poziomie z własną ikoną", () => {
    const item = system({ label: "Pilot", after: "/tasks", nested: false, icon: "remote" }).at(-1)!;
    expect(item.nested).toBe(false);
    expect(item.icon).toBe(Gamepad2);
  });
});
