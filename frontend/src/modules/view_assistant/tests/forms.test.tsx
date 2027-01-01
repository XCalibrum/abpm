// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Formularze i czat na ekranie: pola zgłoszone przez ekran, wpisanie z wyróżnieniem i cofnięciem. Nowy plik z
 * `FormPage` bez zgłoszenia psuje test, chyba że trafi na listę świadomych wyjątków.
 */
import { act, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { InputField } from "@/modules/design_system";
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { currentView, snapshot } from "@/shared/assistantView";
import { outline } from "@/shared/outline";

function Demo() {
  const [name, setName] = useState("Stara");
  useAssistantForm({ fields: [textField("name", "Nazwa", name, setName), textField("pin", "Hasło", "tajne", () => undefined, { secret: true })] });
  return (
    <main>
      <InputField label="Nazwa" value={name} onChange={setName} />
      <InputField label="Hasło" type="password" value="tajne" onChange={() => undefined} />
      <p data-private>klucz-123</p>
    </main>
  );
}

describe("formularz na ekranie", () => {
  it("zgłasza pola bez wartości tajnych, wpisuje, wyróżnia i cofa", async () => {
    render(<Demo />);
    const sent = snapshot("/forms/new");
    expect(sent.kind).toBe("form");
    expect(sent.state).toEqual({
      saves: false,
      fields: [
        { key: "name", label: "Nazwa", type: "text", value: "Stara" },
        { key: "pin", label: "Hasło", type: "text", value: null, secret: true },
      ],
    });

    let result: Awaited<ReturnType<NonNullable<ReturnType<typeof currentView>>["apply"]>> | undefined;
    await act(async () => {
      result = await currentView()!.apply("fill", { values: { name: "Nowa" } });
    });
    expect(result?.ok).toBe(true);
    const input = screen.getByRole("textbox", { name: "Nazwa" });
    expect(input).toHaveValue("Nowa");
    expect(input.closest("[data-agent-filled]")).not.toBeNull();

    await act(async () => {
      await result!.filled!.undo();
    });
    expect(input).toHaveValue("Stara");
    expect(document.querySelector("[data-agent-filled]")).toBeNull();
  });

  it("nie wypełnia pól tajnych i nieznanych", async () => {
    render(<Demo />);
    await act(async () => {
      expect((await currentView()!.apply("fill", { values: { name: "Nowa", pin: "x" } })).ok).toBe(false);
      expect((await currentView()!.apply("fill", { values: { brak: "x" } })).ok).toBe(false);
    });
    expect(screen.getByRole("textbox", { name: "Nazwa" })).toHaveValue("Stara");
  });

  it("treść ekranu bez haseł i pól prywatnych", () => {
    render(<Demo />);
    const text = outline();
    expect(text).toContain("Nazwa: Stara");
    expect(text).not.toContain("tajne");
    expect(text).not.toContain("klucz-123");
  });
});

describe("każdy formularz zgłasza pola czatowi", () => {
  const sources = import.meta.glob("/src/modules/**/*.tsx", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
  /** wspólne kontrolki, edytory z własnym czatem albo płótnem, kreatory z sekretami i importy */
  const EXCEPTIONS = [
    "design_system/VersionKit",
    "objects/FieldRulesPages",
    "objects/RecordLayoutPage",
    "objects/RelatedFormPage",
    "pages/Devices",
    "pages/PageEditor",
    "pages/PagesPage",
    "pages/PublicLink",
    "process_editor/PoolFormPage",
    "process_editor/StepFormPage",
    "process_editor/VersionPages",
    "services/BrokerPages",
    "services/McpImportPage",
    "services/McpPackagePage",
    "services/McpPage",
    "services/OperationTryPage",
    "settings/",
    "sources/RelationFormPage",
  ];

  /** opakowania `FormPage`: pola zgłaszają ekrany, które ich używają */
  const WRAPPERS = ["ProcessForm"];

  it("bez wyjątków spoza tej listy", () => {
    // liczy się każdy komponent osobno: zgłoszenie sąsiada w tym samym pliku niczego nie załatwia
    const missing = Object.entries(sources)
      .filter(([path]) => !path.includes("/tests/") && !EXCEPTIONS.some((c) => path.includes(`/modules/${c}`)))
      .flatMap(([path, code]) =>
        code
          .split(/^(?=(?:export )?(?:default )?function )/m)
          .filter((part) => /<FormPage\b/.test(part) && !/useAssistantForm\(|useAssistantView\(/.test(part))
          .map((part) => ({ path, name: /function (\w+)/.exec(part)?.[1] ?? "" })),
      )
      .filter((x) => !WRAPPERS.includes(x.name))
      .map((x) => `${x.path}: ${x.name}`);
    expect(missing).toEqual([]);
  });
});
