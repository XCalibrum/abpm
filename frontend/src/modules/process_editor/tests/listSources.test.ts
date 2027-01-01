// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { listsIn, rowKeys } from "../listSources";

describe("listy z danych kroku jako wiersze do zapisu", () => {
  it("daje wiersze zapytania, a nie opis jego kolumn", () => {
    const data = { columns: [{ name: "miasto", type: "text" }], rows: [{ miasto: "Łódź", "bledy.doc_count": 2 }], row_count: 1, truncated: false };
    expect(listsIn(data)).toEqual([{ path: "rows", rows: data.rows }]);
    expect(rowKeys(data.rows)).toEqual(["miasto", "bledy.doc_count"]);
  });

  it("znajduje zagnieżdżone listy i pomija puste oraz listy tekstów", () => {
    const data = { issues: { nodes: [{ id: 1, user: { name: "Ala" } }] }, tags: ["a"], puste: [] };
    expect(listsIn(data).map((l) => l.path)).toEqual(["issues.nodes"]);
    expect(rowKeys(listsIn(data)[0]!.rows)).toEqual(["id", "user.name"]);
    expect(listsIn([{ id: 1 }])).toEqual([{ path: "", rows: [{ id: 1 }] }]);
    expect(listsIn(null)).toEqual([]);
  });
});
