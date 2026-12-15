// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

describe("Grupy użytkowników", () => {
  it("pokazuje listę grup z liczbą osób", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /groups": () => ({ json: { items: [{ id: "g1", name: "Księgowość", description: "Faktury", member_count: 3 }], total: 1 } }),
    });
    renderApp(<App />, { route: "/config/users?tab=groups" });
    expect(await screen.findByText("Księgowość")).toBeInTheDocument();
    expect(screen.getByText("Osób: 3")).toBeInTheDocument();
  });

  it("zakłada grupę z nazwą i wraca na listę", async () => {
    const user = userEvent.setup();
    let posted: unknown;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /groups": () => ({ json: { items: [], total: 0 } }),
      "GET /sharing/people": () => ({ json: { items: [], total: 0 } }),
      "POST /groups": (body) => ((posted = body), { status: 201, json: { id: "g2", name: "Sprzedaż", description: "", member_count: 0 } }),
    });
    renderApp(<App />, { route: "/config/users/groups/new" });
    const name = await screen.findByLabelText("Nazwa grupy");
    await user.type(name, "Sprzedaż");
    await user.tab();
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(posted).toEqual({ name: "Sprzedaż", description: "", user_ids: [] }));
  });
});
