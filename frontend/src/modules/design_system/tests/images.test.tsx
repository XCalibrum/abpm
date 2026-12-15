// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FormFill, type Form } from "@/modules/forms";
import { mockApi } from "@/test/utils";
import { cropPixels, dragCrop, nudgeCrop, MIN_SIDE } from "../imageCrop";
import { ImageEditor } from "../ImageEditor";
import { ImagePicker } from "../ImagePicker";
import { ImageView } from "../ImageView";

afterEach(() => vi.unstubAllGlobals());

describe("kadr zdjęcia", () => {
  const half = { x: 0.25, y: 0.25, w: 0.5, h: 0.5 };

  it("przesunięcie nie wypuszcza ramki poza zdjęcie", () => {
    expect(dragCrop(half, "move", 1, -1)).toEqual({ x: 0.5, y: 0, w: 0.5, h: 0.5 });
  });

  it("uchwyty zmieniają rozmiar od właściwej strony i trzymają minimum", () => {
    expect(dragCrop(half, "se", 0.25, 0.25)).toEqual({ x: 0.25, y: 0.25, w: 0.75, h: 0.75 });
    expect(dragCrop(half, "nw", 0.1, 0.1)).toEqual({ x: 0.35, y: 0.35, w: 0.4, h: 0.4 });
    expect(dragCrop(half, "e", -1, 0).w).toBe(MIN_SIDE);
    expect(dragCrop(half, "n", 0, -1)).toEqual({ x: 0.25, y: 0, w: 0.5, h: 0.75 });
  });

  it("strzałki przesuwają, z Alt zmieniają rozmiar, inne klawisze nic", () => {
    expect(nudgeCrop(half, "ArrowRight")?.x).toBeCloseTo(0.26);
    expect(nudgeCrop(half, "ArrowRight", { shift: true })?.x).toBeCloseTo(0.3);
    expect(nudgeCrop(half, "ArrowDown", { alt: true })?.h).toBeCloseTo(0.51);
    expect(nudgeCrop(half, "a")).toBeNull();
  });

  it("zdjęcie 200 na 200 z kadrem 0,25 daje fragment 50 na 50 px", () => {
    expect(cropPixels({ x: 0, y: 0, w: 0.25, h: 0.25 }, 200, 200)).toEqual({ w: 50, h: 50 });
  });
});

describe("ImageView", () => {
  it("bez kadru pokazuje zwykły obraz o zadanej szerokości", () => {
    render(<ImageView imageId="i1" width={120} alt="Logo" />);
    const img = screen.getByAltText("Logo");
    expect(img).toHaveAttribute("src", "/api/images/i1/file");
    expect(img).toHaveStyle({ width: "120px" });
  });

  it("z kadrem skaluje i przesuwa obraz w kontenerze", () => {
    render(<ImageView imageId="i1" crop={{ x: 0.5, y: 0.25, w: 0.25, h: 0.5 }} alt="Kadr" />);
    const img = screen.getByAltText("Kadr");
    expect(img).toHaveStyle({ width: "400%", left: "-200%", top: "-50%" });
    expect(screen.getByTestId("image-crop")).toHaveClass("overflow-hidden");
  });

  it("niedostępny obraz zastępuje opisem", () => {
    render(<ImageView imageId="i1" alt="Logo" />);
    fireEvent.error(screen.getByAltText("Logo"));
    expect(screen.getByRole("img", { name: "Logo" })).toHaveTextContent("niedostępne");
  });
});

describe("FormFill z elementem Grafika", () => {
  it("pokazuje zdjęcie i nie liczy go do pól do wypełnienia", () => {
    const form: Form = { sections: [{ title: "", fields: [{ key: "g", label: "Logo firmy", type: "image", required: false, help: "", options: [], image_id: "i9", width: 80 }] }] };
    render(<FormFill form={form} values={{}} onChange={() => {}} label="Formularz" />);
    expect(screen.getByAltText("Logo firmy")).toHaveAttribute("src", "/api/images/i9/file");
  });
});

describe("ImageEditor", () => {
  it("klawiatura na ramce zmienia kadr, a „Pokaż całe zdjęcie” go zeruje", async () => {
    const onChange = vi.fn();
    const { rerender } = render(<ImageEditor imageId="i1" value={{ crop: { x: 0.2, y: 0.2, w: 0.5, h: 0.5 }, width: 0 }} onChange={onChange} />);
    fireEvent.keyDown(screen.getByRole("application", { name: "Ramka kadru" }), { key: "ArrowRight" });
    expect(onChange).toHaveBeenLastCalledWith({ crop: { x: 0.21, y: 0.2, w: 0.5, h: 0.5 }, width: 0 });
    await userEvent.click(screen.getByRole("button", { name: /Pokaż całe zdjęcie/ }));
    expect(onChange).toHaveBeenLastCalledWith({ crop: null, width: 0 });
    rerender(<ImageEditor imageId="i1" value={{ crop: null, width: 0 }} onChange={onChange} />);
    expect(screen.getByRole("button", { name: /Pokaż całe zdjęcie/ })).toBeDisabled();
  });

  it("szerokość zapisuje się jako liczba całkowita nieujemna", () => {
    const onChange = vi.fn();
    render(<ImageEditor imageId="i1" value={{ crop: null, width: 0 }} onChange={onChange} />);
    fireEvent.change(screen.getByLabelText("Szerokość (px)"), { target: { value: "150.6" } });
    expect(onChange).toHaveBeenLastCalledWith({ crop: null, width: 151 });
  });
});

describe("ImagePicker", () => {
  const items = [{ id: "i1", name: "Kot", width: 200, height: 100, version: 5 }];

  it("szuka, wybiera zdjęcie i zamyka okno przez wywołanie onPick", async () => {
    const calls = mockApi({ "GET /images": () => ({ json: { items, total: 1 } }) });
    const onPick = vi.fn();
    render(<ImagePicker onClose={() => {}} onPick={onPick} />);
    await userEvent.click(await screen.findByRole("button", { name: "Użyj zdjęcia: Kot" }));
    expect(onPick).toHaveBeenCalledWith(items[0]);
    await userEvent.type(screen.getByLabelText("Szukaj zdjęcia"), "ko");
    await waitFor(() => expect(calls.some((c) => c.path.includes("q=ko") && c.path.includes("limit=12"))).toBe(true));
  });

  it("wgrane zdjęcie jest od razu wybierane", async () => {
    const made = { id: "i2", name: "Nowe", width: 1, height: 1, version: 1 };
    const calls = mockApi({ "GET /images": () => ({ json: { items: [], total: 0 } }), "POST /images": () => ({ status: 201, json: made }) });
    const onPick = vi.fn();
    render(<ImagePicker onClose={() => {}} onPick={onPick} />);
    expect(await screen.findByText(/nie ma jeszcze zdjęć/)).toBeInTheDocument();
    await userEvent.upload(screen.getByLabelText("Plik zdjęcia"), new File([new Uint8Array([1])], "nowe.png", { type: "image/png" }));
    await waitFor(() => expect(onPick).toHaveBeenCalledWith(made));
    expect(calls.find((c) => c.method === "POST")?.body).toBeInstanceOf(FormData);
  });
});
