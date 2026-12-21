// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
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

describe("sortowanie z nagłówków tabeli", () => {
  it("klikalne są tylko wskazane kolumny, aria-sort pokazuje kierunek", () => {
    document.cookie = "abpm_list_views=%7B%7D; path=/";
    const onSort = vi.fn();
    render(
      <MemoryRouter>
        <FilterBar viewToggle search="" onSearch={() => undefined} searchLabel="Szukaj" label="Filtry" active={[]} />
        <TileGrid label="Lista" sort={{ keys: ["name", "updated"], key: "name", dir: "asc", onSort }}>
          <Tile to="/a" mark={null} title="Agent" />
        </TileGrid>
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole("radio", { name: "Tabela" }));
    expect(screen.getByRole("columnheader", { name: /Nazwa/ })).toHaveAttribute("aria-sort", "ascending");
    expect(screen.getByRole("columnheader", { name: /Opis/ })).not.toHaveAttribute("aria-sort");
    fireEvent.click(screen.getByRole("button", { name: /Zmienił/ }));
    expect(onSort).toHaveBeenCalledWith("updated");
  });
});
