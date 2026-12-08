// SPDX-License-Identifier: LicenseRef-ABPM
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { buildArgs, tryFields, valuesFromArgs } from "../tryArgs";

const SCHEMA = {
  type: "object",
  properties: {
    id: { type: "integer", description: "Identyfikator zadania" },
    verbose: { type: "boolean", description: "verbose" },
    body: { type: "object", properties: { title: { type: "string" }, state: { enum: ["open", "done"] } }, required: ["title"] },
  },
  required: ["id", "body"],
};

const SERVICE = {
  id: "s1",
  name: "Zadania",
  base_url: "https://tasks.example.com/api",
  operations: [{ name: "update_task", title: "Zmień zadanie", method: "PUT", path: "/tasks/{id}", protocol: "rest", read_only: false, description: "", enabled: true, input_schema: SCHEMA }],
};

describe("tryArgs", () => {
  it("parametr ścieżki i pola treści z typami", () => {
    const fields = tryFields(SCHEMA);
    expect(fields.map((f) => [f.key, f.kind, f.required])).toEqual([
      ["id", "integer", true],
      ["verbose", "boolean", false],
      ["body.title", "text", true],
      ["body.state", "enum", false],
    ]);
    const args = buildArgs(fields, { id: "7", "body.title": "Nowy", verbose: "" });
    expect(args).toEqual({ id: 7, body: { title: "Nowy" } });
    expect(valuesFromArgs(fields, args)).toEqual({ id: "7", "body.title": "Nowy" });
  });
});

describe("Wypróbuj operację", () => {
  it("formularz zamiast JSON: {id} i treść trafiają do wywołania", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /services/s1": () => ({ json: SERVICE }),
      "POST /services/s1/operations/update_task/call": () => ({ json: { status: 200, body: { ok: true } } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/services/s1/operations/update_task" });
    await user.click(await screen.findByRole("radio", { name: "JSON" }));
    expect(screen.getByLabelText("Argumenty (JSON)")).toHaveValue("{}");
    await user.click(screen.getByRole("radio", { name: "Formularz" }));
    await user.click(screen.getByRole("button", { name: "Wywołaj" }));
    expect(await screen.findByText("Uzupełnij pole id.")).toBeInTheDocument();

    expect(screen.getAllByText("verbose")).toHaveLength(1); // opis równy nazwie nie dubluje etykiety
    await user.type(screen.getByLabelText(/^id/), "7");
    await user.type(screen.getByLabelText(/^title/), "Nowy");
    await user.click(screen.getByRole("button", { name: "Wywołaj" }));
    expect(await screen.findByTestId("call-result")).toHaveTextContent("200");
    const call = calls.find((c) => c.method === "POST");
    expect(call?.body).toEqual({ args: { id: 7, body: { title: "Nowy" } } });

    await user.click(screen.getByRole("radio", { name: "JSON" }));
    expect(screen.getByLabelText("Argumenty (JSON)")).toHaveValue(JSON.stringify({ id: 7, body: { title: "Nowy" } }, null, 2));
  });
});
