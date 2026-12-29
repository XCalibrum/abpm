// SPDX-License-Identifier: LicenseRef-ABPM
import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { mockApi, renderApp } from "@/test/utils";
import { AppShell } from "../AppShell";
import { AuthGate } from "../AuthGate";
import { requiredFor } from "../access";
import { Home } from "../NoAccess";

const me = (permissions: string[]) => ({ id: "u", username: "u", display_name: "Użytkownik", is_technical: false, permissions, auth_enabled: true });
const api = (permissions: string[]) => ({
  "GET /me": () => ({ json: me(permissions) }),
  "GET /tasks": () => ({ json: { items: [] } }),
  "GET /results": () => ({ json: { items: [] } }),
});

const app = (route: string) =>
  renderApp(
    <AuthGate>
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Home />} />
        <Route path="config/triggers" element={<p>Ekran wyzwalaczy</p>} />
        <Route path="tasks" element={<p>Ekran zadań</p>} />
      </Route>
    </Routes>
    </AuthGate>,
    { route },
  );

describe("dostęp do widoków", () => {
  it("adres wpisany ręcznie bez uprawnienia kończy się widokiem braku dostępu", async () => {
    mockApi(api(["task.work", "process.manage"]));
    app("/config/triggers");
    expect(await screen.findByText("Nie masz uprawnień do tego widoku.")).toBeInTheDocument();
    expect(screen.queryByText("Ekran wyzwalaczy")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Usługi wyzwalające" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Szablony" })).not.toBeInTheDocument();
  });

  it("start prowadzi do pierwszej dostępnej pozycji menu", async () => {
    mockApi(api(["task.work"]));
    app("/");
    expect(await screen.findByText("Ekran zadań")).toBeInTheDocument();
  });

  it("trasy z wyjątkami mają własne uprawnienie", () => {
    expect(requiredFor("/agents/a1/chat/c1")).toBe("agent.run");
    expect(requiredFor("/agents/a1")).toBe("agent.manage");
    expect(requiredFor("/config/knowledge/k/documents/d")).toBeUndefined();
    expect(requiredFor("/config/triggers/s1/events")).toEqual(["trigger.view", "object.manage"]);
    expect(requiredFor("/usage")).toBe("usage.view");
    expect(requiredFor("/config/sharing")).toBe("sharing.view");
    expect(requiredFor("/config/sharing/new")).toBe("sharing.manage");
    expect(requiredFor("/config/objects/o1/data/r1")).toBe("record.view");
    expect(requiredFor("/config/objects/o1")).toEqual(["object.view", "record.view"]);
    expect(requiredFor("/config/objects/new")).toBe("object.manage");
    expect(requiredFor("/forms/x")).toBe("form.use");
    expect(requiredFor("/pages/p")).toBe("page.use");
  });
});
