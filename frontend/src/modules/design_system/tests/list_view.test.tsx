// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";
import { FilterBar } from "../FilterBar";
import { Tile, TileGrid } from "../Tile";

const list = (
  <MemoryRouter>
    <FilterBar viewToggle search="" onSearch={() => undefined} searchLabel="Szukaj" label="Filtry" active={[]} />
    <TileGrid label="Lista">
      <Tile variant="folder" to="/f" mark={null} title="Folder" subtitle="3 elementy" />
      <Tile to="/a" mark={null} title="Agent" subtitle="Opis agenta" meta={["Publiczny"]} audit={{ created_at: "2026-01-02T10:00:00Z", updated_at: "2026-01-03T10:00:00Z", created_by: { id: "1", name: "Jan Test" }, updated_by: { id: "1", name: "Jan Test" } }} />
    </TileGrid>
  </MemoryRouter>
);

describe("przełącznik kafelki / tabela", () => {
  beforeEach(() => {
    document.cookie = "abpm_list_views=; path=/; max-age=0";
  });

  it("domyślnie kafelki, po przełączeniu tabela z folderem bez uzupełnionych kolumn i pamięta wybór w ciasteczku", () => {
    const { unmount } = render(list);
    expect(screen.queryByRole("table")).toBeNull();
    fireEvent.click(screen.getByRole("radio", { name: "Tabela" }));
    const rows = screen.getAllByRole("row");
    expect(rows).toHaveLength(3);
    const [folder, agent] = [rows[1]!, rows[2]!];
    expect(folder).toHaveTextContent("Folder");
    expect(folder).not.toHaveTextContent("3 elementy");
    expect(agent).toHaveTextContent("Opis agenta");
    expect(agent).toHaveTextContent("Publiczny");
    expect(agent).toHaveTextContent("Jan Test");
    unmount();
    render(list);
    expect(screen.getByRole("table")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "Kafelki" }));
    expect(screen.queryByRole("table")).toBeNull();
  });
});
