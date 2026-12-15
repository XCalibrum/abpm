// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { mockApi, renderApp } from "@/test/utils";
import { ShareButton, shareKindOf } from "../ShareDialog";

const SKILL = {
  name: "Analiza",
  visibility: "private",
  users: [],
  dependencies: [{ kind: "knowledge", id: "k1", name: "Regulamin", mine: true, blocked_by: [] }],
};

describe("okno udostępniania", () => {
  it("rodzaj zasobu wynika ze ścieżki", () => {
    expect(shareKindOf("/mcp/servers/x")).toBe("mcp");
    expect(shareKindOf("/form-templates/x")).toBe("form_template");
    expect(shareKindOf("/nieznane/x")).toBeNull();
  });

  it("publiczny dopiero po upublicznieniu zależności", async () => {
    const user = userEvent.setup();
    let published = false;
    const calls = mockApi({
      "GET /sharing/skill/s1": () => ({ json: published ? { ...SKILL, dependencies: [] } : SKILL }),
      "PUT /sharing/knowledge/k1/visibility": () => {
        published = true;
        return { json: {} };
      },
      "PUT /sharing/skill/s1/visibility": () => ({ json: { ...SKILL, visibility: "public", dependencies: [] } }),
    });
    renderApp(<ShareButton kind="skill" id="s1" name="Analiza" visibility="private" onChanged={() => undefined} />);
    await user.click(screen.getByRole("button", { name: "Udostępnianie: Analiza" }));
    await user.click(await screen.findByRole("radio", { name: "Publiczny" }));
    expect(await screen.findByText(/Najpierw upublicznij elementy/, { selector: "[role=alert], div, p" })).toBeInTheDocument();
    expect(calls.some((c) => c.method === "PUT" && c.path === "/sharing/skill/s1/visibility")).toBe(false);

    await user.click(screen.getByRole("button", { name: "Upublicznij: Regulamin" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Upublicznij: Regulamin" })).not.toBeInTheDocument());
    await user.click(screen.getByRole("radio", { name: "Publiczny" }));
    await waitFor(() => expect(calls.find((c) => c.path === "/sharing/skill/s1/visibility")?.body).toEqual({ visibility: "public" }));
  });

  it("dodaje osobę z okna wyboru i odbiera dostęp", async () => {
    const user = userEvent.setup();
    const jan = { id: "u2", username: "jan", display_name: "Jan Nowak" };
    let users: (typeof jan)[] = [];
    const calls = mockApi({
      "GET /sharing/agent/a1": () => ({ json: { name: "Analityk", visibility: "private", users, dependencies: [] } }),
      "GET /sharing/users": () => ({ json: { items: [jan], total: 1 } }),
      "PUT /sharing/agent/a1/users": (body) => {
        users = (body as { user_ids: string[] }).user_ids.map(() => jan);
        return { json: { name: "Analityk", visibility: "private", users, dependencies: [] } };
      },
    });
    renderApp(<ShareButton kind="agent" id="a1" name="Analityk" visibility="private" onChanged={() => undefined} />);
    await user.click(screen.getByRole("button", { name: "Udostępnianie: Analityk" }));
    await user.click(await screen.findByRole("button", { name: "Dodaj osobę" }));
    await user.click(await screen.findByRole("button", { name: "Dodaj osobę: Jan Nowak" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ user_ids: ["u2"] }));
    await user.click(await screen.findByRole("button", { name: "Odbierz dostęp: Jan Nowak" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT").at(-1)?.body).toEqual({ user_ids: [] }));
  });

  it("dodaje grupę z okna wyboru i odbiera jej dostęp", async () => {
    const user = userEvent.setup();
    const team = { id: "g1", name: "Księgowość" };
    let groups: (typeof team)[] = [];
    const info = () => ({ name: "Analityk", visibility: "private", users: [], groups, dependencies: [] });
    const calls = mockApi({
      "GET /sharing/agent/a1": () => ({ json: info() }),
      "GET /sharing/groups": () => ({ json: { items: [{ ...team, description: "", member_count: 2 }], total: 1 } }),
      "PUT /sharing/agent/a1/groups": (body) => {
        groups = (body as { group_ids: string[] }).group_ids.map(() => team);
        return { json: info() };
      },
    });
    renderApp(<ShareButton kind="agent" id="a1" name="Analityk" visibility="private" onChanged={() => undefined} />);
    await user.click(screen.getByRole("button", { name: "Udostępnianie: Analityk" }));
    await user.click(await screen.findByRole("button", { name: "Dodaj grupę" }));
    await user.click(await screen.findByRole("button", { name: "Dodaj grupę: Księgowość" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ group_ids: ["g1"] }));
    await user.click(await screen.findByRole("button", { name: "Odbierz dostęp: Księgowość" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT").at(-1)?.body).toEqual({ group_ids: [] }));
  });
});
