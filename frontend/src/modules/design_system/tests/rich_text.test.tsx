// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { markdownToRules, rulesToMarkdown } from "@/modules/agents/agentsApi";
import { RichTextField } from "../RichTextField";

describe("edytor tekstów dla AI", () => {
  it("pokazuje strukturę Markdown jako sekcje i listy z podpunktami", () => {
    render(<RichTextField label="Szablon" value={"## Podsumowanie\n\n- ryzyka\n  - techniczne\n\n1. krok\n\n```\nconst answer = 42;\n```"} />);
    const box = screen.getByRole("textbox", { name: "Szablon" });
    expect(box.querySelector("h2")).toHaveTextContent("Podsumowanie");
    expect(box.querySelector("ul ul li")).toHaveTextContent("techniczne");
    expect(box.querySelector("ol li")).toHaveTextContent("krok");
    expect(box.querySelector("pre code")).toHaveTextContent("const answer = 42;");
    expect(screen.getByRole("toolbar", { name: "Formatowanie" })).toBeInTheDocument();
  });

  it("wstawia blok kodu jako osobny blok Markdown", async () => {
    const onCommit = vi.fn();
    const user = userEvent.setup();
    render(
      <>
        <RichTextField label="Instrukcje" value="" onCommit={onCommit} />
        <button type="button">dalej</button>
      </>,
    );
    const box = screen.getByRole("textbox", { name: "Instrukcje" });
    await user.click(box);
    await user.click(screen.getByRole("button", { name: "Blok kodu" }));
    await user.type(box, "print('gotowe')");
    await user.click(screen.getByRole("button", { name: "dalej" }));
    await waitFor(() => expect(onCommit).toHaveBeenCalledWith("```\nprint('gotowe')\n```"));
  });

  it("przycisk paska formatuje tekst, a wyjście z pola oddaje Markdown", async () => {
    const onCommit = vi.fn();
    const user = userEvent.setup();
    render(
      <>
        <RichTextField label="Zasady" value="" onCommit={onCommit} />
        <button type="button">dalej</button>
      </>,
    );
    const box = screen.getByRole("textbox", { name: "Zasady" });
    await user.click(box);
    await user.click(screen.getByRole("button", { name: "Punkty" }));
    expect(screen.getByRole("button", { name: "Punkty" })).toHaveAttribute("aria-pressed", "true");
    await user.type(box, "Sprawdź dane");
    await user.click(screen.getByRole("button", { name: "dalej" }));
    await waitFor(() => expect(onCommit).toHaveBeenCalledWith("- Sprawdź dane"));
  });

  it("zasady: punkt = zasada, podpunkty zostają w jej treści, akapity też są zasadami", () => {
    const md = "- Kryteria akceptacji\n  - kompletne\n  - mierzalne\n\nRyzyka\n## Bezpieczeństwo";
    const rules = markdownToRules(md);
    expect(rules).toEqual(["Kryteria akceptacji\n  - kompletne\n  - mierzalne", "Ryzyka", "Bezpieczeństwo"]);
    expect(markdownToRules(rulesToMarkdown(rules))).toEqual(rules);
  });

  it("tekst z tabelą i HTML przełącza pole na tekst i oddaje treść bez zmian", async () => {
    const md = "## Dane\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n<details>x</details>";
    const user = userEvent.setup();
    function Host() {
      const [v, setV] = useState(md);
      return (
        <>
          <RichTextField label="Opis" value={v} onChange={setV} />
        </>
      );
    }
    render(<Host />);
    expect(screen.getByText("Ten tekst zawiera formatowanie spoza edytora, edytujesz go jako tekst.")).toBeInTheDocument();
    const box = screen.getByRole("textbox", { name: "Opis" });
    expect(box).toHaveValue(md);
    await user.type(box, "!");
    expect(box).toHaveValue(`${md}!`);
  });

  it("tekst spoza edytora startuje jako tekst, ale można go swobodnie przełączyć na edytor", async () => {
    const md = "## Dane\n\n| a | b |\n|---|---|\n| 1 | 2 |";
    const user = userEvent.setup();
    render(<RichTextField label="Opis" value={md} />);
    const textArea = screen.getByRole("textbox", { name: "Opis" });
    expect(textArea.tagName).toBe("TEXTAREA");
    expect(textArea).toHaveValue(md);
    await user.click(screen.getByRole("button", { name: "Edytor" }));
    const editorBox = screen.getByRole("textbox", { name: "Opis" });
    expect(editorBox.tagName).not.toBe("TEXTAREA");
    expect(editorBox.querySelector("h2")).toHaveTextContent("Dane");
  });

  it("przełącznik Tekst / Edytor jest zawsze dostępny", async () => {
    const user = userEvent.setup();
    render(<RichTextField label="Opis" value="- punkt" />);
    expect(screen.getByRole("textbox", { name: "Opis" }).querySelector("li")).toHaveTextContent("punkt");
    await user.click(screen.getByRole("button", { name: "Tekst" }));
    expect(screen.getByRole("textbox", { name: "Opis" })).toHaveValue("- punkt");
    await user.click(screen.getByRole("button", { name: "Edytor" }));
    expect(screen.getByRole("textbox", { name: "Opis" }).querySelector("li")).toHaveTextContent("punkt");
  });
});
