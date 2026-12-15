// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { AlphaBar, Pagination, SavedViewsBar } from "../ListControls";
import { letterCounts, letterOf, pageWindow } from "../listState";

beforeEach(() => localStorage.clear());

describe("listState", () => {
  it("litera bez ogonków, cyfry i znaki jako #", () => {
    expect(letterOf("Łódź")).toBe("L");
    expect(letterOf("ąbc")).toBe("A");
    expect(letterOf("42 zadania")).toBe("#");
    expect(letterCounts(["Beta", "alfa", "Ala", "1x"])).toEqual([["A", 2], ["B", 1], ["#", 1]]);
  });
  it("okno stron z przerwami", () => {
    expect(pageWindow(1, 3)).toEqual([1, 2, 3]);
    expect(pageWindow(5, 10)).toEqual([1, null, 4, 5, 6, null, 10]);
  });
});

describe("Pagination", () => {
  it("znika przy małej liście, a przy dużej przełącza strony", () => {
    const { rerender } = render(<Pagination page={1} size={12} total={10} onPage={() => undefined} onSize={() => undefined} />);
    expect(screen.queryByRole("navigation")).toBeNull();
    const pages: number[] = [];
    rerender(<Pagination page={1} size={12} total={100} onPage={(p) => pages.push(p)} onSize={() => undefined} />);
    fireEvent.click(screen.getByLabelText("Następna strona"));
    expect(pages).toEqual([2]);
    expect(screen.getByLabelText("Poprzednia strona")).toBeDisabled();
  });
});

describe("AlphaBar", () => {
  it("wybór litery i powrót do wszystkich", () => {
    const picked: string[] = [];
    render(<AlphaBar letters={[["A", 2], ["B", 1]]} value="" onChange={(l) => picked.push(l)} />);
    fireEvent.click(screen.getByRole("button", { name: "B" }));
    expect(picked).toEqual(["B"]);
  });
  it("jedna litera nie pokazuje paska", () => {
    const { container } = render(<AlphaBar letters={[["A", 2]]} value="" onChange={() => undefined} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("SavedViewsBar", () => {
  it("zapisuje bieżące ustawienia pod nazwą", () => {
    const saved: string[] = [];
    render(<SavedViewsBar views={[]} activeId="" dirty onApply={() => undefined} onSave={(n) => saved.push(n)} onRemove={() => undefined} />);
    fireEvent.click(screen.getByRole("button", { name: /Zapisz jako widok/ }));
    fireEvent.change(screen.getByLabelText("Nazwa widoku"), { target: { value: "Moje" } });
    fireEvent.click(screen.getByRole("button", { name: "Zapisz" }));
    expect(saved).toEqual(["Moje"]);
  });
});
