// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { AUTONOMY_EN, AUTONOMY_PL } from "@/shared/i18n.autonomy";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import type { AutonomyReport } from "../AutonomyPage";

const NONE = { measured: 0, agreed: null, agreement: null, lower: null, baseline: null };
const STEP = { step_id: "krok", title: "Sprawdź zwrot", required: false, cut: 0, older: 0, decisions: 0, cases: 0, batches: 0, few: 0, classes: [], ...NONE };
const EMPTY = { decisions: 0, cases: 0, batches: 0, few: 0, share: null, verdict: "few" as const, required: 0, steps: [STEP], ...NONE };
const GOOD = { measured: 80, agreed: 80, agreement: 1, lower: 0.9632, baseline: 0.7 };
const ALL = { decisions: 120, cases: 169, batches: 1, few: 5, measured: 115, agreed: 114, agreement: 0.9913, lower: 0.9594, baseline: 0.61 };
const REPORT: AutonomyReport = {
  process_id: "p1",
  process_name: "Zwroty",
  target: 0.9,
  targets: [0.9, 0.95, 0.99],
  worth: 0.2,
  min_sample: 30,
  needed: 30,
  live: EMPTY,
  replay: {
    ...ALL,
    share: 0.6666,
    verdict: "worth",
    required: 0,
    steps: [
      {
        ...STEP,
        ...ALL,
        cut: 12,
        classes: [
          { ...GOOD, rule: [{ key: "form.kwota", label: "Kwota", op: "le", value: 200, text: "" }, { key: "sys.foreign", label: "", op: "not", value: true, text: "" }], predicted: "approve", status: "predictable" },
          { ...GOOD, measured: 35, agreed: 34, rule: [{ key: "form.typ", label: "Typ", op: "is", value: "b", text: "Hurt" }], predicted: "reject", status: "below" },
        ],
      },
    ],
  },
};
const PATH = "/autonomy/processes/p1";
const open = (report: AutonomyReport, extra = {}) => {
  const calls = mockApi({ "GET /me": () => ({ json: ADMIN }), [`GET ${PATH}`]: () => ({ json: report }), ...extra });
  renderApp(<App />, { route: "/processes/p1/autonomy" });
  return calls;
};

describe("raport przewidywalnych decyzji", () => {
  it("bez przewidywań na bieżąco pokazuje wynik wstecz i mówi to wprost", async () => {
    open(REPORT);
    const card = await screen.findByRole("region", { name: "Wynik procesu" });
    expect(card).toHaveTextContent(/Wynik wstecz, policzony na zapisanej historii/);
    expect(card).toHaveTextContent(/Przewidywalne: 66% decyzji/);
    // procent w dół: 99,13% nie udaje stu
    expect(card).toHaveTextContent(/Zgodność: 114 z 115 \(99%\), co najmniej 95% z ufnością 95%.*Zawsze najczęstsza decyzja: 61%/);
    expect(card).toHaveTextContent(/w tym zbiorcze: 1 \(sprawy łącznie: 169/);
    const [first, second] = within(screen.getByRole("list", { name: "Rodzaje decyzji: Sprawdź zwrot" })).getAllByRole("listitem");
    expect(first).toHaveTextContent(/Kwota do 200, Obca wartość w narzędziu: nie → przyjęcie.*przewidywalne/);
    expect(second).toHaveTextContent(/Typ: Hurt → odrzucenie.*poniżej progu/);
    expect(screen.getByText("Pominięte przez zmianę definicji kroku: 12")).toBeVisible();
  });

  it("za mało danych nie pokazuje żadnego procentu", async () => {
    open(REPORT);
    await userEvent.click(await screen.findByRole("radio", { name: "Na bieżąco" }));
    const card = screen.getByRole("region", { name: "Wynik procesu" });
    expect(card).toHaveTextContent(/Za mało danych, żeby ocenić ten proces/);
    expect(card).toHaveTextContent(/Za mało danych \(przewidywania: 0, potrzeba 30\)/);
    expect(card).not.toHaveTextContent(/%/);
    expect(card).not.toHaveTextContent(/Wynik wstecz/);
  });

  it("zmienia próg i oznacza krok obowiązkowy", async () => {
    const calls = open(REPORT, { [`PUT ${PATH}/steps/krok`]: () => ({ status: 204, json: null }) });
    await userEvent.click(await screen.findByRole("radio", { name: "99%" }));
    await waitFor(() => expect(calls.some((c) => c.path.endsWith("?target=0.99"))).toBe(true));
    await userEvent.click(screen.getByRole("switch", { name: "Zawsze człowiek: Sprawdź zwrot" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ required: true }));
  });

  it("proces bez akceptacji ma pusty ekran", async () => {
    open({ ...REPORT, live: { ...EMPTY, steps: [] }, replay: { ...EMPTY, steps: [] } });
    expect(await screen.findByText("W tym procesie nikt niczego nie akceptuje.")).toBeVisible();
  });

  it("teksty mają oba języki i styl projektu", () => {
    expect(Object.keys(AUTONOMY_EN)).toEqual(Object.keys(AUTONOMY_PL));
    for (const text of [...Object.values(AUTONOMY_PL), ...Object.values(AUTONOMY_EN)]) expect(text).not.toMatch(/[—;]/);
  });
});
