// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import { Folder } from "lucide-react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FolderView } from "../FolderView";
import { Tile } from "../Tile";

const ITEMS = [
  { id: "a", name: "W katalogu", folder_id: null },
  { id: "b", name: "W folderze", folder_id: "f1" },
];

afterEach(() => vi.unstubAllGlobals());

describe("wejście w folder", () => {
  it("nie pokazuje wszystkich pozycji, zanim przyjdzie drzewo folderów", async () => {
    let release = () => {};
    const gate = new Promise<void>((done) => (release = done));
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        const folders = String(url).includes("/folders");
        if (folders) await gate;
        return new Response(JSON.stringify({ items: folders ? [{ id: "f1", name: "Folder", parent_id: null }] : [] }), { headers: { "Content-Type": "application/json" } });
      }),
    );
    const fetchItems = vi.fn(async () => ITEMS);
    render(
      <MemoryRouter initialEntries={["/x?folder=f1"]}>
        <FolderView<(typeof ITEMS)[number]> base="/x" scope="agents" title="Lista" emptyIcon={Folder} emptyText="pusto" searchLabel="Szukaj" newItem={{ to: "/x/new", label: "Nowy" }} fetchItems={fetchItems} idOf={(i) => i.id} nameOf={(i) => i.name} folderOf={(i) => i.folder_id} metaPath={(i) => `/x/${i.id}`} renderTile={(i) => <Tile to={`/x/${i.id}`} mark={null} title={i.name} />} />
      </MemoryRouter>,
    );
    await vi.waitFor(() => expect(fetchItems).toHaveBeenCalled());
    await new Promise((r) => setTimeout(r, 0));
    expect(screen.queryByText("W katalogu")).toBeNull();
    expect(screen.queryByText("W folderze")).toBeNull();
    release();
    expect(await screen.findByText("W folderze")).toBeInTheDocument();
    expect(screen.queryByText("W katalogu")).toBeNull();
  });
});
