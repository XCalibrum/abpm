// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { mockApi } from "@/test/utils";
import { ScriptEditor } from "../ScriptEditor";
import { highlight, indent, newline, suggest } from "../scriptText";

const at = (code: string, inputs: string[] = []) => suggest(code, code.length, inputs);

describe("kod kroku „Skrypt”", () => {
  it("podpowiada nazwy wartości, funkcje i metody", () => {
    expect(at('x = data["', ["netto", "vat"]).items).toEqual(["netto", "vat"]);
    expect(at("x = data[", ["netto"]).items).toEqual(['"netto"']);
    expect(at("x = rou").items).toEqual(["round"]);
    expect(at("x.spl").items).toEqual(["split", "splitlines"]);
    expect(at('x = "rou').items).toEqual([]);
  });

  it("wcina po dwukropku i przesuwa zaznaczone linie", () => {
    expect(newline("def main(data):", 15, 15).insert).toBe("\n    ");
    expect(indent("a\nb", 0, 3, false).insert).toBe("    a\n    b");
    expect(indent("    a\n  b", 0, 9, true).insert).toBe("a\nb");
  });

  it("koloruje także napis przez kilka linii", () => {
    expect(highlight('x = """a\nb"""').map((l) => l[l.length - 1]!.kind)).toEqual(["string", "string"]);
  });

  it("pokazuje błąd z numerem linii i formatuje", async () => {
    mockApi({
      "POST /processes/script/check": () => ({ json: { problems: [{ line: 2, column: 3, end_column: 6, severity: "error", message: "Variable `zzz` not found" }] } }),
      "POST /processes/script/format": () => ({ json: { script: "ładnie" } }),
    });
    function Harness() {
      const [code, setCode] = useState("def main(data):\n  zzz");
      return <ScriptEditor value={code} onChange={setCode} inputs={[]} />;
    }
    render(<Harness />);
    expect(await screen.findByText("Linia 2: Variable `zzz` not found", {}, { timeout: 3000 })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Formatuj/ }));
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Kod" })).toHaveValue("ładnie"));
  });

  it("wstawia wybraną podpowiedź", () => {
    mockApi({ "POST /processes/script/check": () => ({ json: { problems: [] } }) });
    function Harness() {
      const [code, setCode] = useState("");
      return <ScriptEditor value={code} onChange={setCode} inputs={[]} />;
    }
    render(<Harness />);
    const box = screen.getByRole("textbox", { name: "Kod" });
    fireEvent.change(box, { target: { value: "rou", selectionStart: 3 } });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(box).toHaveValue("round");
  });
});
