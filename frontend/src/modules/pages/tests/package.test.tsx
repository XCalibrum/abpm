// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PackageCard } from "../PackageCard";
import { configScript, crc32, zip } from "../packageZip";
import type { Publication } from "../PublicLink";

const state = (extra: Partial<Publication> = {}): Publication => ({ enabled: true, login_required: false, external: false, origins: ["https://firma.pl"], path: "/public/page/abc", bridge: false, pages: [], ...extra });
const button = () => screen.getByRole("button", { name: "Pobierz paczkę" });

afterEach(() => vi.restoreAllMocks());

describe("Strony: paczka na własny serwer", () => {
  it("ZIP ma poprawne sumy i spis plików, a nazwa strony nie wychodzi poza config.js", () => {
    expect(crc32(new TextEncoder().encode("123456789"))).toBe(0xcbf43926);
    const parts = zip([{ name: "a.txt", data: new TextEncoder().encode("abc") }]);
    const end = parts[parts.length - 1]!;
    const view = new DataView(end.buffer);
    expect([view.getUint32(0, true), view.getUint16(10, true)]).toEqual([0x06054b50, 1]);
    // spis zaczyna się zaraz po nagłówku lokalnym (30), nazwie (5) i treści (3)
    expect(view.getUint32(16, true)).toBe(38);
    expect(configScript({ address: "https://x", token: "t", name: "</script><b>" })).not.toContain("</script>");
  });

  it.each([
    [{ enabled: false }, "Paczka zacznie działać, gdy włączysz usługę i zapiszesz."],
    [{ login_required: true }, /Przy dostępie „Tylko zalogowani”/],
    [{ origins: [] }, "Paczka zacznie działać, gdy dodasz wyżej adres swojego serwera i zapiszesz."],
    [{}, "Na stronie https ta paczka nie zadziała, bo łączy się z adresem http."],
  ])("ostrzega, ale pozwala pobrać: %j", (extra, reason) => {
    render(<PackageCard state={state(extra)} name="Oferta" />);
    expect(screen.getByText(reason)).toBeInTheDocument();
    expect(button()).toBeEnabled();
  });

  it("przed pierwszym zapisem nie ma linku, więc nie ma czego pobrać", () => {
    render(<PackageCard state={state({ path: null, enabled: false })} name="Oferta" />);
    expect(screen.getByText("Zapisz usługę, żeby pobrać paczkę.")).toBeInTheDocument();
    expect(button()).toBeDisabled();
  });

  it("adresu nie wybiera się: serwer podaje go sam, inaczej jest z przeglądarki", () => {
    const { rerender } = render(<PackageCard state={state({ origins: ["http://firma.pl"] })} name="Oferta" />);
    expect(screen.getByText(`Paczka połączy się z: ${window.location.origin}`)).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
    rerender(<PackageCard state={state({ package_address: "https://hooks.firma.pl/" })} name="Oferta" />);
    expect(screen.getByText("Paczka połączy się z: https://hooks.firma.pl")).toBeInTheDocument();
    expect(button()).toBeEnabled();
  });
});
