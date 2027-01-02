// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ElementRefsField } from "../ElementRefsField";
import type { ElementRef } from "../processApi";

const ROWS: Record<string, { id: string; name: string }[]> = {
  object: [{ id: "o1", name: "Klienci" }],
  page: [{ id: "p1", name: "Raport tygodniowy" }],
};

function Harness() {
  const [value, setValue] = useState<ElementRef[]>([]);
  return <ElementRefsField value={value} onChange={setValue} />;
}

describe("ElementRefsField", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("wskazuje element z wybranego rodzaju i usuwa go z listy", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        const kind = new URL(url, "http://x").searchParams.get("kind") ?? "";
        const items = ROWS[kind] ?? [];
        return new Response(JSON.stringify({ items, total: items.length }), { headers: { "Content-Type": "application/json" } });
      }),
    );
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(screen.getByRole("button", { name: "Wskaż element" }));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByRole("radio", { name: "Strona" }));
    await user.click(await within(dialog).findByRole("switch", { name: /Raport tygodniowy/ }));
    await user.keyboard("{Escape}");

    const list = screen.getByRole("list", { name: "Wskazane elementy XBPM" });
    expect(within(list).getByText("Raport tygodniowy")).toBeInTheDocument();
    await user.click(within(list).getByRole("button", { name: /Raport tygodniowy/ }));
    expect(screen.queryByRole("list", { name: "Wskazane elementy XBPM" })).not.toBeInTheDocument();
  });
});
