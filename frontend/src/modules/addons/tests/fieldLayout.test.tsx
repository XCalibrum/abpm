// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { FieldLayout } from "../FieldLayout";

const FIELDS = [
  { key: "a", label: "Imię", type: "text" as const },
  { key: "b", label: "Termin", type: "date" as const },
];

describe("FieldLayout", () => {
  it("bez sekcji zaczyna od jednej ze wszystkimi polami i oddaje same klucze", async () => {
    const changed = vi.fn();
    render(<FieldLayout fields={FIELDS} sections={[]} onChange={changed} />);
    expect(screen.getByText("Imię")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /grafik|image/i })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /(Usuń|Remove).*Termin/i }));
    expect(changed).toHaveBeenLastCalledWith([{ title: "", columns: 2, fields: ["a"] }]);
  });
});
