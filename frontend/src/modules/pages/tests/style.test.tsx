// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { newComponent, problem } from "../pagesApi";

const style = { ...newComponent("style", []), id: "s" };
const kpi = { ...newComponent("kpi", []), id: "k", title: "Klienci", object_id: "o1" };
const page = (components: unknown[], extra: object = {}) => ({ id: "p1", name: "Raport", description: "", version: 1, can_edit: true, components, ...extra });

describe("Strony: element „Style”", () => {
  it("opis słowami, podgląd, poprawka i cofnięcie; drugi element się nie tworzy", async () => {
    const user = userEvent.setup();
    let n = 0;
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => ({ json: page([kpi, style]) }),
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klient" }], total: 1 } }),
      "POST /pages/style/preview": (body) => ({ json: { css: `[data-xpage="preview"] { } /* ${(body as { css: string }).css} */`, dropped: 0 } }),
      "POST /pages/style/generate": () => ({ json: { css: `.xp-card { order: ${++n}; }`, dropped: n === 2 ? 3 : 0 } }),
    });
    renderApp(<App />, { route: "/config/pages/p1?element=s" });
    const prompt = await screen.findByLabelText("Jak ma wyglądać strona?");
    const preview = await screen.findByRole("group", { name: "Podgląd" });
    await waitFor(() => expect(within(preview).getByText("Klienci")).toBeInTheDocument());
    expect(preview.querySelector('[data-xpage="preview"] .xp-block[data-type="kpi"] .xp-card')).not.toBeNull();
    expect(screen.getByRole("button", { name: "Cofnij" })).toBeDisabled();

    await user.type(prompt, "okrągłe karty");
    await user.click(screen.getByRole("button", { name: "Stwórz wygląd" }));
    await waitFor(() => expect(preview.querySelector("style")?.textContent).toContain("order: 1"));
    expect(calls.find((c) => c.path === "/pages/style/generate")?.body).toEqual({ prompt: "okrągłe karty", css: "", elements: [{ id: "k", type: "kpi", title: "Klienci" }] });

    await user.type(screen.getByLabelText("Co poprawić?"), "ciemniej");
    await user.click(screen.getByRole("button", { name: "Popraw" }));
    expect(await screen.findByText(/Pominięto 3 fragmentów/)).toBeInTheDocument();
    await waitFor(() => expect(preview.querySelector("style")?.textContent).toContain("order: 2"));
    await user.click(screen.getByRole("button", { name: "Cofnij" }));
    await waitFor(() => expect(preview.querySelector("style")?.textContent).toContain("order: 1"));
    expect(screen.getByLabelText("Co poprawić?")).toHaveValue("ciemniej");

    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    await user.dblClick(await screen.findByRole("button", { name: "Dodaj: Style" }));
    expect(await screen.findByLabelText("Co poprawić?")).toBeInTheDocument();
    expect(problem(newComponent("style", []))).toBeNull();
  });

  it("gotowa strona nie pokazuje elementu, a style dostaje jej kontener", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => ({ json: page([{ ...newComponent("markdown", []), id: "t", text: "Witaj" }, style]) }),
      "GET /pages/p1/style": () => ({ json: { css: '[data-xpage="p1"] { color: red; }' } }),
    });
    const { container } = renderApp(<App />, { route: "/pages/p1" });
    expect(await screen.findByText("Witaj")).toBeInTheDocument();
    await waitFor(() => expect(container.querySelector(".xp-frame style")?.textContent).toContain("color: red"));
    expect(container.querySelector('.xp-frame [data-xpage="p1"] .xp-block[data-type="markdown"]')).not.toBeNull();
    expect(container.querySelector('[data-type="style"]')).toBeNull();
  });
});
