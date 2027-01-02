// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { EntryList } from "../EntryList";

const list = (props: { onInsert?: (after: number) => void; max?: number }) =>
  render(<EntryList label="Kroki" items={["Otwórz", "Zapisz"]} nameOf={(x) => x} render={(x) => x} onChange={() => {}} onAdd={() => {}} onEdit={() => {}} addLabel="Dodaj krok" {...props} />);

it("wstawia pozycję pod wybraną", () => {
  const onInsert = vi.fn();
  list({ onInsert });
  fireEvent.click(screen.getByRole("button", { name: "Wstaw pod: Otwórz" }));
  expect(onInsert).toHaveBeenCalledWith(0);
});

it("bez onInsert albo przy pełnej liście nie ma przycisku wstawiania", () => {
  list({}).unmount();
  list({ onInsert: () => {}, max: 2 });
  expect(screen.queryByRole("button", { name: /Wstaw pod/ })).toBeNull();
});
