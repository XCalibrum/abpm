// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { fromForm, toForm } from "../builder";
import { RecordFields } from "../RecordFields";
import type { ObjectField } from "../ObjectsPage";

const field = (key: string, section: string): ObjectField => ({ key, label: key, type: "text", required: false, unique: false, filterable: false, options: [], ref_object: "", section }) as ObjectField;
const crop = { x: 0.25, y: 0.25, w: 0.5, h: 0.5 };

describe("grafiki sekcji obiektu", () => {
  it("w kreatorze są elementami Grafika na początku sekcji, a po zapisie wracają do sekcji", () => {
    const sections = [{ title: "Dane", columns: 1 as const, images: [{ image_id: "i1", crop, width: 90, alt: "Logo" }] }];
    const form = toForm([field("imie", "Dane")], sections);
    expect(form.sections[0]!.fields.map((f) => f.type)).toEqual(["image", "text"]);
    expect(form.sections[0]!.fields[0]).toMatchObject({ image_id: "i1", crop, width: 90, label: "Logo" });
    const saved = fromForm(form, (n) => String(n));
    expect(saved.fields.map((f) => f.key)).toEqual(["imie"]);
    expect(saved.sections[0]!.images).toEqual([{ image_id: "i1", crop, width: 90, alt: "Logo" }]);
  });

  it("grafika bez wybranego zdjęcia nie trafia do zapisu", () => {
    const form = toForm([field("imie", "Dane")], [{ title: "Dane", columns: 1 }]);
    form.sections[0]!.fields.unshift({ key: "g", label: "", type: "image", required: false, help: "", options: [], image_id: "" });
    expect(fromForm(form, (n) => String(n)).sections[0]!.images).toEqual([]);
  });

  it("formularz rekordu pokazuje grafikę nad polami, także w sekcji bez pól", () => {
    render(<RecordFields fields={[field("imie", "Dane")]} sections={[{ title: "Dane", columns: 1, images: [{ image_id: "i1", alt: "Logo firmy" }] }, { title: "Tylko zdjęcie", columns: 1, images: [{ image_id: "i2", alt: "Baner" }] }]} values={{}} onChange={() => {}} label="Rekord" />);
    expect(screen.getByAltText("Logo firmy")).toHaveAttribute("src", "/api/images/i1/file");
    expect(screen.getByAltText("Baner")).toBeInTheDocument();
  });
});
