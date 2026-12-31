// SPDX-License-Identifier: LicenseRef-ABPM
import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { GuidesPage } from "@/modules/guides/GuidesPage";
import { mockApi, renderApp } from "@/test/utils";
import { AppShell } from "../AppShell";
import { AuthGate } from "../AuthGate";
import { writeRequiredFor } from "../access";

const guides = (permissions: string[]) => {
  mockApi({
    "GET /me": () => ({ json: { id: "u", username: "u", display_name: "Użytkownik", is_technical: false, permissions, auth_enabled: true } }),
    "GET /guides": () => ({ json: { items: [] } }),
    "GET /folders": () => ({ json: { items: [] } }),
  });
  renderApp(
    <AuthGate>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="guides" element={<GuidesPage />} />
        </Route>
      </Routes>
    </AuthGate>,
    { route: "/guides" },
  );
};

describe("ekran bez uprawnienia do zmiany", () => {
  it("nie ma przycisków dodawania ani importu", async () => {
    guides(["guide.use"]);
    expect(await screen.findByText("Nie ma tu jeszcze niczego.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Nowy przewodnik" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Nowy folder" })).not.toBeInTheDocument();
    expect(screen.queryByTestId("import-file")).not.toBeInTheDocument();
  });

  it("z uprawnieniem przyciski są", async () => {
    guides(["guide.use", "guide.manage"]);
    expect(await screen.findByRole("link", { name: "Nowy przewodnik" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Nowy folder" })).toBeInTheDocument();
    expect(screen.getByTestId("import-file")).toBeInTheDocument();
  });

  it("każdy zasób wymaga tego samego uprawnienia, które sprawdza serwer", () => {
    expect(writeRequiredFor("/config/skills")).toBe("skill.manage");
    expect(writeRequiredFor("/config/services/s1")).toBe("service.manage");
    expect(writeRequiredFor("/config/objects/o1")).toBe("object.manage");
    expect(writeRequiredFor("/config/objects/o1/data/r1")).toBe("record.manage");
    expect(writeRequiredFor("/config/knowledge/k/documents/d")).toBe("agent.run");
    expect(writeRequiredFor("/agents/a1/chat")).toBeUndefined();
    expect(writeRequiredFor("/tasks")).toBeUndefined();
  });
});
