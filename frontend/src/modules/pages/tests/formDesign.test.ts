// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import type { Form } from "@/modules/forms";
import type { ObjectField } from "@/modules/objects/ObjectsPage";
import { fromTemplate, startSections } from "../formDesign";

const field = (key: string, label: string, type: ObjectField["type"], extra: Partial<ObjectField> = {}): ObjectField => ({ key, label, type, required: false, unique: false, filterable: false, options: [], ...extra });
const FIELDS = [field("nazwa", "Nazwa", "text"), field("uwagi", "Uwagi", "textarea"), field("obrot", "Obrót", "number"), field("pesel", "PESEL", "text", { confidential: true })];

describe("układ formularza strony", () => {
  it("start bez własnego układu: pola obiektu bez poufnych, a wybrane pola w swojej kolejności", () => {
    const keys = (columns: string[]) => startSections({ fields: FIELDS }, { layout: "", columns }).flatMap((s) => s.fields.map((f) => f.key));
    expect(keys([])).toEqual(["nazwa", "uwagi", "obrot"]);
    expect(keys(["obrot", "nazwa"])).toEqual(["obrot", "nazwa"]);
  });

  it("szablon trafia na pola o tym samym kluczu albo nazwie i zgodnym rodzaju", () => {
    const template = {
      sections: [
        {
          title: "Firma",
          columns: 1,
          fields: [
            { key: "nazwa", label: "Pełna nazwa", type: "textarea", help: "Z rejestru" },
            { key: "x", label: "obrót", type: "number" },
            { key: "uwagi", label: "Uwagi", type: "date" },
          ],
        },
      ],
    } as unknown as Form;
    const out = fromTemplate(template, FIELDS);
    expect([out.matched, out.total]).toEqual([2, 3]);
    expect(out.sections).toMatchObject([{ title: "Firma", columns: 1, fields: [{ key: "nazwa", label: "Pełna nazwa", help: "Z rejestru" }, { key: "obrot", label: "obrót" }] }]);
  });
});
