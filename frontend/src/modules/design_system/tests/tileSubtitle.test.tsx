// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";
import { resetFieldCache } from "@/shared/fieldTranslations";
import { mockApi } from "@/test/utils";
import { Tile } from "../Tile";

describe("opis kafelka w innym języku", () => {
  beforeEach(() => resetFieldCache());

  it("z odnośnikiem pokazuje tłumaczenie opisu, bez niego oryginał", async () => {
    mockApi({
      "POST /translations/fields/resolve": () => ({ json: { "page:p1:description": "Sales summary" } }),
    });
    render(
      <MemoryRouter>
        <Tile to="/a" mark={null} title="Strona" subtitle="Podsumowanie sprzedaży" subtitleRef="page:p1:description" />
        <Tile to="/b" mark={null} title="Inna" subtitle="Bez tłumaczenia" />
      </MemoryRouter>,
    );
    expect(await screen.findByText("Sales summary")).toBeInTheDocument();
    expect(screen.getByText("Bez tłumaczenia")).toBeInTheDocument();
  });
});
