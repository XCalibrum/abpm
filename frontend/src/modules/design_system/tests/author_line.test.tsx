// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AuditCard } from "../AuthorLine";
import { Tile } from "../Tile";

const audit = {
  created_by: { id: "u1", name: "Jan Kowalski" },
  updated_by: { id: "u2", name: "Anna Nowak" },
  created_at: "2026-11-12T10:00:00Z",
  updated_at: "2026-11-20T15:30:00Z",
};

describe("twórca i edytujący", () => {
  it("kafelek pokazuje dwa wiersze: kto utworzył i kto zmienił", () => {
    render(
      <MemoryRouter>
        <ul>
          <Tile to="/x" mark={null} title="Element" audit={audit} />
        </ul>
      </MemoryRouter>,
    );
    expect(screen.getByText(/Utworzył: Jan Kowalski, /)).toBeInTheDocument();
    expect(screen.getByText(/Zmienił: Anna Nowak, /)).toBeInTheDocument();
  });

  it("kafelek bez danych nie dokłada wierszy", () => {
    render(
      <MemoryRouter>
        <ul>
          <Tile to="/x" mark={null} title="Element" />
        </ul>
      </MemoryRouter>,
    );
    expect(screen.queryByText(/Utworzył/)).not.toBeInTheDocument();
  });

  it("usunięty użytkownik zostawia samą datę, bez błędu", () => {
    render(<AuditCard audit={{ ...audit, created_by: null, updated_by: null }} />);
    expect(screen.getByRole("region", { name: "Informacje" })).toBeInTheDocument();
    expect(screen.queryByText(/Jan Kowalski/)).not.toBeInTheDocument();
  });

  it("karta Informacje pokazuje oba wiersze z nazwami", () => {
    render(<AuditCard audit={audit} />);
    expect(screen.getByText(/Jan Kowalski, /)).toBeInTheDocument();
    expect(screen.getByText(/Anna Nowak, /)).toBeInTheDocument();
  });
});
