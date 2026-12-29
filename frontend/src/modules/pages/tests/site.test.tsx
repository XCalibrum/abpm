// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { PageBody } from "../PageView";
import { newComponent, type Component, type SiteItem } from "../pagesApi";
import { LinkField, anchorFrom } from "../SiteSettings";
import { PREVIEW } from "../StylePreview";

const item = (id: string, change: Partial<SiteItem>): SiteItem => ({ id, title: "", text: "", badge: "", value: "", unit: "", image_id: "", link: "", link_label: "", group: "", primary: false, points: [], ...change });
const made = (type: Component["type"], change: Partial<Component>): Component => ({ ...newComponent(type, []), id: type, ...change });

const site: Component[] = [
  made("navbar", { title: "Firma", items: [item("a", { title: "Oferta", link: "#oferta" }), item("b", { title: "Zły", link: "javascript:alert(1)" })] }),
  made("section", { title: "Oferta", anchor: "oferta", background: "dark", layout_columns: 1 }),
  made("cards", { items: [item("c", { title: "Pakiet", value: "120", unit: "EUR", badge: "Polecane", link: "https://x.example", link_label: "Wybierz" })] }),
  made("faq", { items: [item("d", { title: "Ile trwa?", text: "Chwilę." })] }),
  made("footer", { title: "Firma", note: "© Firma", items: [item("e", { title: "Napisz", link: "mailto:biuro@firma.example", group: "Kontakt" })] }),
];

const show = () =>
  render(
    <MemoryRouter>
      <PageBody components={site} pageId="p" {...PREVIEW} />
    </MemoryRouter>,
  );

describe("Klocki wizytówki", () => {
  it("menu i stopka stoją poza sekcjami, a sekcja ma kotwicę i tło", () => {
    show();
    const section = screen.getByRole("region", { name: "Oferta" });
    expect(section).toHaveAttribute("id", "xp-oferta");
    expect(section).toHaveClass("xp-bg-dark");
    expect(within(section).queryByRole("contentinfo")).toBeNull();
    expect(screen.getByRole("contentinfo")).toHaveTextContent("© Firma");
    expect(screen.getByRole("link", { name: "Wybierz" })).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByRole("link", { name: "Napisz" })).toHaveAttribute("href", "mailto:biuro@firma.example");
    expect(screen.queryByRole("link", { name: "Zły" })).toBeNull();
    expect(screen.getByText("Ile trwa?")).toBeInTheDocument();
  });

  it("kliknięcie linku do sekcji przewija do niej", async () => {
    show();
    const scroll = vi.fn();
    screen.getByRole("region", { name: "Oferta" }).scrollIntoView = scroll;
    await userEvent.click(screen.getByRole("link", { name: "Oferta" }));
    expect(scroll).toHaveBeenCalled();
  });

  it("kotwica z nazwy sekcji nie ma polskich znaków i nie powtarza się", () => {
    expect(anchorFrom("Możliwości i łącza", [])).toBe("mozliwosci-i-lacza");
    expect(anchorFrom("Cennik", ["cennik"])).toBe("cennik-2");
    expect(anchorFrom("!!!", [])).toBe("sekcja");
  });

  it("link do sekcji wybiera się po nazwie, bez wpisywania kotwicy", async () => {
    const changed = vi.fn();
    const section = made("section", { title: "Cennik", id: "s" });
    render(<LinkField label="Dokąd prowadzi" value="" onChange={changed} links={{ sections: [section], anchorOf: () => "cennik" }} />);
    await userEvent.click(screen.getByRole("button", { name: /Dokąd prowadzi/ }));
    await userEvent.click(await screen.findByRole("radio", { name: /Do sekcji/ }));
    await userEvent.click(screen.getByRole("button", { name: /Sekcja/ }));
    await userEvent.click(await screen.findByRole("radio", { name: /Cennik/ }));
    expect(changed).toHaveBeenLastCalledWith("#cennik");
  });
});
