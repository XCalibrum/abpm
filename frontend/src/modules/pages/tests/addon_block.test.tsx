// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/shared/api";
import { loadPublic } from "@/modules/addons/publicLoader";
import { PageAddon } from "../AddonBlock";
import { PageApiContext, publicPages } from "../pageApi";
import { newComponent, problem } from "../pagesApi";

vi.mock("@/shared/api", async (original) => ({ ...(await original<typeof import("@/shared/api")>()), api: vi.fn() }));
vi.mock("@/modules/addons/publicLoader", () => ({ loadPublic: vi.fn() }));

const block = { ...newComponent("addon", []), id: "rozmowa", addon_id: "talker", block: "conversation", item_id: "x1" };

describe("klocek dodatku", () => {
  beforeEach(() => {
    vi.mocked(api).mockReset().mockResolvedValue({ addon_id: "talker", token: "tok" });
    vi.mocked(loadPublic).mockReset();
  });

  it("rysuje go moduł dodatku, a po zejściu ze strony sprząta", async () => {
    const cleanup = vi.fn();
    const mount = vi.fn((host: HTMLElement) => {
      host.textContent = "rozmowa z dodatku";
      return cleanup;
    });
    vi.mocked(loadPublic).mockResolvedValue({ mount });
    const { unmount } = render(<MemoryRouter><PageAddon pageId="p1" c={block} /></MemoryRouter>);
    expect(await screen.findByText("rozmowa z dodatku")).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith("/pages/p1/components/rozmowa/block");
    expect(mount.mock.calls[0]?.[1 as never]).toMatchObject({ token: "tok", embedded: true, session: "p1.rozmowa" });
    unmount();
    expect(cleanup).toHaveBeenCalled();
  });

  it("na stronie publicznej pyta publiczne API, a błąd pokazuje zamiast klocka", async () => {
    vi.mocked(api).mockRejectedValue(new Error("nie ma"));
    render(<MemoryRouter><PageApiContext.Provider value={publicPages("abc")}><PageAddon pageId="p1" c={block} /></PageApiContext.Provider></MemoryRouter>);
    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(api).toHaveBeenCalledWith("/public-pages/abc/pages/p1/components/rozmowa/block");
  });

  it("bez wybranego elementu nie jest gotowy", () => {
    expect(problem({ ...block, item_id: "" })).toBe("addon");
    expect(problem(block)).toBeNull();
  });
});
