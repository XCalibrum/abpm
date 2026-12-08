// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { beforeLeading, duplicate, groupsOf, moveGroup, place, tidy } from "../layout";
import { newComponent, type Component } from "../pagesApi";

const make = (id: string, type: Component["type"], extra: Partial<Component> = {}): Component => ({ ...newComponent(type, []), id, ...extra });
const LIST = [
  make("a", "kpi"),
  make("s1", "section", { layout_columns: 3, title: "Jeden" }),
  make("b", "kpi", { column: 2 }),
  make("c", "kpi", { column: 0 }),
  make("s2", "section", { layout_columns: 2, title: "Dwa" }),
  make("d", "kpi", { column: 1 }),
];
const ids = (l: Component[]) => l.map((c) => c.id).join(",");

describe("układ stron", () => {
  it("dzieli listę na sekcje z kolumnami, przycina kolumnę do zakresu i zachowuje puste kolumny", () => {
    const groups = groupsOf([...LIST, make("e", "kpi", { column: 3 })]);
    expect(groups.map((g) => [g.header?.id ?? null, g.cols])).toEqual([[null, 1], ["s1", 3], ["s2", 2]]);
    expect(groups[1]?.columns.map((col) => col.map((x) => x.c.id))).toEqual([["c"], [], ["b"]]);
    expect(groups[2]?.columns.map((col) => col.map((x) => x.c.id))).toEqual([[], ["d", "e"]]);
    expect(groups[1]?.end).toBe(4);
  });

  it("place wstawia nowy komponent w kolumnie i przenosi istniejący z poprawką indeksu", () => {
    const added = place(LIST, make("n", "kpi"), null, 4, 2);
    expect(ids(added)).toBe("a,s1,b,c,n,s2,d");
    expect(added[4]?.column).toBe(2);
    const moved = place(LIST, LIST[0] as Component, 0, 4, 1);
    expect(ids(moved)).toBe("s1,b,c,a,s2,d");
    expect(moved[3]?.column).toBe(1);
  });

  it("moveGroup przenosi sekcję razem z komponentami przed inną sekcję albo na koniec, a grupy bez nagłówka nie rusza", () => {
    const [none, one, two] = groupsOf(LIST) as [ReturnType<typeof groupsOf>[number], ReturnType<typeof groupsOf>[number], ReturnType<typeof groupsOf>[number]];
    expect(ids(moveGroup(LIST, one, null))).toBe("a,s2,d,s1,b,c");
    expect(ids(moveGroup(LIST, two, 1))).toBe("a,s2,d,s1,b,c");
    expect(moveGroup(LIST, none, null)).toBe(LIST);
    expect(moveGroup(LIST, one, 1)).toBe(LIST);
  });

  it("sekcja przeniesiona przed komponenty bez sekcji ich nie wchłania, a te mogą stać między sekcjami", () => {
    const [, , two] = groupsOf(LIST) as ReturnType<typeof groupsOf>;
    const marker = make("m", "section", { title: "" });
    const out = tidy(beforeLeading(LIST, marker, [], two ?? null));
    expect(ids(out)).toBe("s2,d,m,a,s1,b,c");
    const groups = groupsOf(out);
    expect(groups.map((g) => g.header?.id ?? null)).toEqual(["s2", null, "s1"]);
    expect(groups[1]?.columns[0]?.map((x) => x.c.id)).toEqual(["a"]);
    // po wyjęciu sekcji spomiędzy dwóch części bez sekcji zostaje jedna część, a pusty znacznik znika
    expect(ids(tidy([make("x", "kpi"), make("m1", "section", { title: "" }), make("y", "kpi"), make("m2", "section", { title: "" })]))).toBe("x,y");
  });

  it("duplicate wstawia kopię z unikalnym id tuż za oryginałem", () => {
    const once = duplicate(LIST, 2);
    expect(ids(once)).toBe("a,s1,b,b_2,c,s2,d");
    expect(duplicate(once, 2).map((c) => c.id)).toContain("b_3");
    expect(once[3]?.column).toBe(2);
  });
});
