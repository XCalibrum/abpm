// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { mockApi } from "@/test/utils";
import { TextField } from "../TextField";

describe("wartości pól w innych językach", () => {
  it("okno pomija język widoku, tłumaczy na żądanie i zapisuje wartość", async () => {
    const calls = mockApi({
      "GET /translations/fields": () => ({ json: {} }),
      "POST /translations/fields/translate": () => ({ json: { text: "Assistant" } }),
      "PUT /translations/fields/en": () => ({ status: 204 }),
    });
    const user = userEvent.setup();
    render(<TextField label="Nazwa" value="Asystent" translateRef="agent:a1:name" onCommit={() => undefined} />);
    await user.click(screen.getByRole("button", { name: "Wartości w innych językach: Nazwa" }));
    expect(screen.getByRole("dialog", { name: "Pole „Nazwa” w innym języku" })).toBeInTheDocument();
    // widok jest po polsku, więc na liście zostaje tylko angielski
    expect(screen.queryByRole("radio", { name: /Polski/ })).not.toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /English/ })).toBeChecked();
    await user.click(screen.getByRole("button", { name: "Przetłumacz automatycznie" }));
    await waitFor(() => expect(screen.getByLabelText("Wartość w tym języku")).toHaveValue("Assistant"));
    expect(calls.find((c) => c.path.includes("/translate"))?.body).toEqual({ text: "Asystent", locale: "en", format: "plain" });
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT" && c.path.includes("ref=agent%3Aa1%3Aname"))).toBe(true));
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ value: "Assistant" });
  });
});
