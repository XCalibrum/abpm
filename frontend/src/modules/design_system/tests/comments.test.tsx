// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { mockApi, renderApp } from "@/test/utils";
import { ExportLink } from "../TransferButtons";
import { Page } from "../Page";

const ROWS = [
  { id: "c1", author: "Ola", body: "<p>Mój <b>wpis</b></p>", created_at: "2026-12-15T10:00:00Z", edited_at: null, mine: true },
  { id: "c2", author: "Jan", body: "<p>Cudzy wpis</p>", created_at: "2026-12-15T11:00:00Z", edited_at: null, mine: false },
];

describe("komentarze elementu", () => {
  beforeEach(() => localStorage.clear());

  it("ikona otwiera kolumnę, zmieniać i usuwać można tylko własne", async () => {
    const user = userEvent.setup();
    let rows = ROWS;
    const calls = mockApi({
      "GET /comments/agent/a1": () => ({ json: rows }),
      "DELETE /comments/agent/a1/c1": () => {
        rows = rows.filter((r) => r.id !== "c1");
        return { status: 204, json: null };
      },
    });
    renderApp(
      <Page title="Agent" comments={{ kind: "agent", id: "a1" }}>
        treść
      </Page>,
    );
    await user.click(await screen.findByRole("button", { name: "Komentarze" }));
    expect(await screen.findByText("Cudzy wpis")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Usuń komentarz" })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: "Zmień komentarz" })).toHaveLength(1);

    await user.click(screen.getByRole("button", { name: "Usuń komentarz" }));
    // w oknie potwierdzenia przycisk o tej samej nazwie jest ostatni
    await user.click(screen.getAllByRole("button", { name: "Usuń komentarz" }).at(-1)!);
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/comments/agent/a1/c1")).toBe(true));
    await waitFor(() => expect(screen.queryByText("Mój")).not.toBeInTheDocument());
  });

  it("bez elementu ekran nie ma ikony komentarzy", () => {
    mockApi({});
    renderApp(<Page title="Lista">treść</Page>);
    expect(screen.queryByRole("button", { name: "Komentarze" })).not.toBeInTheDocument();
  });

  it("eksport pyta o komentarze i prowadzi do właściwego adresu", async () => {
    const user = userEvent.setup();
    mockApi({});
    renderApp(<ExportLink kind="agent" id="a1" name="Analityk" />);
    await user.click(screen.getByRole("button", { name: "Eksport" }));
    expect(screen.getByRole("link", { name: "Bez komentarzy" })).toHaveAttribute("href", "/api/transfer/agent/a1/export");
    expect(screen.getByRole("link", { name: "Z komentarzami" })).toHaveAttribute("href", "/api/transfer/agent/a1/export?comments=true");
  });
});
