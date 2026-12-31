// SPDX-License-Identifier: LicenseRef-ABPM
import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { Box } from "lucide-react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { resetFilterState } from "@/shared/filterState";
import { showSpotlight, unframeSpotlight } from "@/shared/spotlight";
import { FolderView } from "../FolderView";
import { Tile } from "../Tile";

vi.mock("@/shared/api", async (original) => ({
  ...(await original<typeof import("@/shared/api")>()),
  api: vi.fn(async (path: string) => (path.startsWith("/folders") ? { items: [{ id: "f1", name: "Folder", parent_id: null }] } : { items: [] })),
}));

// 30 elementów w folderze: ostatni leży na drugiej stronie (strona po 24)
const ITEMS = Array.from({ length: 30 }, (_, i) => ({ id: `x${i}`, name: `Element ${String(i).padStart(2, "0")}`, folder: "f1" }));
const SAVED = encodeURIComponent(JSON.stringify({ "|/things": { query: "nic takiego", letter: "Z" } }));

function view() {
  render(
    <MemoryRouter initialEntries={["/things"]}>
      <FolderView<(typeof ITEMS)[number]>
        base="/things"
        scope="things"
        title="Rzeczy"
        emptyIcon={Box}
        emptyText="pusto"
        searchLabel="Szukaj"
        newItem={{ to: "/things/new", label: "Nowa" }}
        fetchItems={async () => ITEMS}
        idOf={(i) => i.id}
        nameOf={(i) => i.name}
        folderOf={(i) => i.folder}
        metaPath={(i) => `/things/${i.id}`}
        renderTile={(i) => <Tile to={`/things/${i.id}`} mark={null} title={i.name} />}
      />
    </MemoryRouter>,
  );
}

afterEach(() => {
  act(() => showSpotlight(null));
  resetFilterState();
});

describe("wskazany element na liście", () => {
  it("pokazuje go mimo zapamiętanych filtrów, a po wyjściu filtry wracają", async () => {
    document.cookie = `abpm_filters=${SAVED}; path=/`;
    act(() => showSpotlight({ base: "/things", id: "x29", name: "Element 29" }));
    view();
    const title = await screen.findByText("Element 29");
    await waitFor(() => expect(title.closest("li")).toHaveAttribute("data-spotlight"));
    expect(screen.queryByText("Element 00")).not.toBeInTheDocument();
    act(() => unframeSpotlight());
    expect(screen.getByText("Element 29").closest("li")).not.toHaveAttribute("data-spotlight");
    expect(document.cookie).toContain(SAVED);
    act(() => showSpotlight(null));
    await waitFor(() => expect(screen.queryByText("Element 29")).not.toBeInTheDocument());
  });
});
