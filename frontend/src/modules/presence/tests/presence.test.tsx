// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { isTrackedSave } from "@/shared/saveStatus";
import { mockApi } from "@/test/utils";
import { PresenceMark } from "../PresenceMark";

describe("znacznik edytowania", () => {
  it("pokazuje innych, a przy wyjściu zgłasza zakończenie", async () => {
    const seen: string[] = [];
    mockApi({
      "PUT /presence/process/w1": () => {
        seen.push("PUT");
        return { json: { others: [{ user_id: "ola", name: "Ola", since: "" }] } };
      },
      "DELETE /presence/process/w1": () => {
        seen.push("DELETE");
        return { status: 204 };
      },
    });
    const view = render(<PresenceMark kind="process" id="w1" />);
    expect(await screen.findByRole("status")).toHaveTextContent("Ola edytuje");
    view.unmount();
    await waitFor(() => expect(seen).toEqual(["PUT", "DELETE"]));
  });

  it("puls nie jest zapisem widocznym dla użytkownika", () => {
    expect(isTrackedSave("PUT", "/presence/process/w1")).toBe(false);
    expect(isTrackedSave("POST", "/tasks/t1/claim/renew")).toBe(false);
    // sprawdzenie i próba zapytania niczego nie zapisują, a operacja usługi tak
    for (const path of ["/services/connectors/analyst.baza/check", "/services/s1/query", "/objects/external/preview"]) expect(isTrackedSave("POST", path)).toBe(false);
    expect(isTrackedSave("POST", "/services/s1/operations")).toBe(true);
    expect(isTrackedSave("POST", "/tasks/t1/claim")).toBe(true);
    expect(isTrackedSave("POST", "/auth/login")).toBe(false);
  });
});
