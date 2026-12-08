// SPDX-License-Identifier: LicenseRef-ABPM
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Plug } from "lucide-react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mockApi } from "@/test/utils";
import { DEFAULT_CROP, resetIconsForTests } from "../elementIcons";
import { clampCrop, cssTransform, fitZoom, scaleFor } from "../iconCrop";
import { IconField } from "../IconField";
import { ImageCropper } from "../ImageCropper";
import { TileIcon } from "../Tile";

// jsdom nie ma canvas: podgląd w rozmiarach docelowych po prostu się nie rysuje
beforeEach(() => {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
});
afterEach(() => {
  resetIconsForTests();
  vi.restoreAllMocks();
});

describe("geometria kadru ikony", () => {
  it("przy powiększeniu 1 krótszy bok obrazu pokrywa ramkę, obrót zamienia boki", () => {
    expect(scaleFor(400, 200, DEFAULT_CROP, 100)).toBe(0.5);
    expect(scaleFor(400, 200, { ...DEFAULT_CROP, zoom: 2 }, 100)).toBe(1);
    expect(scaleFor(200, 400, { ...DEFAULT_CROP, rotate: 90 }, 100)).toBe(0.5);
  });

  it("„cały obraz” mieści dłuższy bok w ramce", () => {
    expect(fitZoom(400, 200, 0)).toBe(0.5);
    expect(fitZoom(300, 300, 90)).toBe(1);
  });

  it("przesunięcie nie pozwala zgubić obrazu poza ramką, powiększenie ma granice", () => {
    const c = clampCrop(400, 200, { ...DEFAULT_CROP, x: 50, y: -50, zoom: 100 });
    expect(c.zoom).toBe(10);
    // przy zoom 10 obraz ma 20 × 10 boków ramki, środek może odjechać o połowę
    expect(c.x).toBe(10);
    expect(c.y).toBe(-5);
    const small = clampCrop(400, 200, { ...DEFAULT_CROP, x: 5, zoom: 1 });
    expect(small.x).toBe(1);
  });

  it("podgląd CSS i obraz wynikowy liczą tę samą skalę i przesunięcie", () => {
    expect(cssTransform(400, 200, { ...DEFAULT_CROP, x: 0.1, y: -0.2, rotate: 90 }, 200)).toBe("translate(20px, -40px) rotate(90deg) scale(1) translate(-50%, -50%)");
  });
});

describe("edytor kadru", () => {
  const image = { img: document.createElement("canvas"), url: "blob:x", width: 400, height: 200 };

  it("klawiatura przesuwa, powiększa i obraca, przyciski dopasowują obraz", async () => {
    const seen: (typeof DEFAULT_CROP)[] = [];
    const user = userEvent.setup();
    render(<ImageCropper image={image} crop={DEFAULT_CROP} onChange={(c) => seen.push(c)} />);
    screen.getByRole("application", { name: "Kadr ikony" }).focus();
    await user.keyboard("{ArrowRight}");
    expect(seen.at(-1)?.x).toBeCloseTo(0.01);
    await user.keyboard("+");
    expect(seen.at(-1)?.zoom).toBeCloseTo(1.1);
    await user.keyboard("r");
    expect(seen.at(-1)?.rotate).toBe(90);
    await user.click(screen.getByRole("button", { name: "Cały obraz" }));
    expect(seen.at(-1)).toMatchObject({ x: 0, y: 0, zoom: 0.5 });
    await user.click(screen.getByRole("radio", { name: "Ciemne" }));
    expect(seen.at(-1)?.background).toBe("dark");
  });
});

describe("pole ikony i kafelek", () => {
  const owner = { kind: "service", id: "s1" };

  it("bez własnej ikony pokazuje ikonę domyślną i przycisk wgrania", () => {
    resetIconsForTests({});
    render(<IconField owner={owner} fallback={<span data-testid="fallback" />} />);
    expect(screen.getByTestId("fallback")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Wgraj obraz" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Usuń ikonę" })).toBeNull();
  });

  it("z ikoną: kafelek i pole pokazują obraz z wersją, usunięcie wraca do ikony domyślnej", async () => {
    resetIconsForTests({ "service:s1": 42 });
    const calls = mockApi({ "DELETE /icons/service/s1": () => ({ status: 204 }) });
    const user = userEvent.setup();
    const { container } = render(
      <>
        <TileIcon icon={Plug} of={owner} />
        <IconField owner={owner} fallback={<span data-testid="fallback" />} />
      </>,
    );
    const imgs = container.querySelectorAll("img");
    expect(imgs).toHaveLength(2);
    expect(imgs[0]?.getAttribute("src")).toBe("/api/icons/service/s1?v=42");
    await user.click(screen.getByRole("button", { name: "Usuń ikonę" }));
    await waitFor(() => expect(container.querySelectorAll("img")).toHaveLength(0));
    expect(calls).toEqual([expect.objectContaining({ method: "DELETE", path: "/icons/service/s1" })]);
    expect(screen.getByTestId("fallback")).toBeInTheDocument();
  });

  it("plik, który nie jest obrazem, daje komunikat zamiast edytora", async () => {
    resetIconsForTests({});
    const user = userEvent.setup({ applyAccept: false });
    render(<IconField owner={owner} fallback={<span />} />);
    await user.upload(screen.getByTestId("icon-file"), new File(["<svg/>"], "a.svg", { type: "image/svg+xml" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("To nie jest obraz PNG, JPEG, WebP ani GIF.");
    expect(screen.queryByRole("application")).toBeNull();
  });

  it("mapa ikon wczytuje się raz z serwera", async () => {
    resetIconsForTests({}, false);
    const calls = mockApi({ "GET /icons": () => ({ json: { "service:s1": 7 } }) });
    const { container } = render(
      <>
        <TileIcon icon={Plug} of={owner} />
        <TileIcon icon={Plug} of={{ kind: "service", id: "s2" }} />
      </>,
    );
    await waitFor(() => expect(container.querySelector("img")?.getAttribute("src")).toBe("/api/icons/service/s1?v=7"));
    await act(async () => undefined);
    expect(calls.filter((c) => c.path === "/icons")).toHaveLength(1);
  });
});
