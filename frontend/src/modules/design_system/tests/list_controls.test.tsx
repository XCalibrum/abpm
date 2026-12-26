// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { AlphaBar, Pagination, SavedViewsMenu } from "../ListControls";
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

describe("SavedViewsMenu", () => {
  const nothing = () => undefined;

  it("nie ma przycisku, gdy nie ma widoków ani czego zapisać", () => {
    const { container } = render(<SavedViewsMenu views={[]} activeId="" dirty={false} onApply={nothing} onSave={nothing} onRemove={nothing} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("zapisuje bieżące ustawienia pod nazwą i zamyka menu", () => {
    const saved: string[] = [];
    render(<SavedViewsMenu views={[]} activeId="" dirty onApply={nothing} onSave={(n) => saved.push(n)} onRemove={nothing} />);
    fireEvent.click(screen.getByRole("button", { name: "Zapisz jako widok" }));
    fireEvent.change(screen.getByLabelText("Nazwa widoku"), { target: { value: "Moje" } });
    fireEvent.click(screen.getByRole("button", { name: "Zapisz" }));
    expect(saved).toEqual(["Moje"]);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("stosuje, aktualizuje i usuwa widoki, Esc zamyka", () => {
    const views = [{ id: "v1", name: "Moje", state: {} }];
    const log: string[] = [];
    render(<SavedViewsMenu views={views} activeId="v1" dirty onApply={(v) => log.push(`apply:${v?.name ?? "wszystkie"}`)} onSave={(n, id) => log.push(`save:${n}:${id}`)} onRemove={(id) => log.push(`remove:${id}`)} />);
    const open = () => fireEvent.click(screen.getByRole("button", { name: "Widoki listy: Moje" }));
    open();
    fireEvent.click(screen.getByRole("button", { name: "Wszystkie" }));
    open();
    fireEvent.click(screen.getByRole("button", { name: "Zapisz zmiany w widoku" }));
    open();
    fireEvent.click(screen.getByRole("button", { name: "Usuń widok: Moje" }));
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(log).toEqual(["apply:wszystkie", "save:Moje:v1", "remove:v1"]);
  });
});
