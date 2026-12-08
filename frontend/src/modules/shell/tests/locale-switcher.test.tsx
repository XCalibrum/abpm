// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { AVAILABLE_LOCALES, getLocale, setLocale } from "@/shared/i18n";
import { LocaleSwitcher } from "../LocaleSwitcher";

describe("LocaleSwitcher", () => {
  afterEach(() => act(() => setLocale("pl")));

  it("wyświetla wszystkie locale z rejestru i przełącza język po kliknięciu", async () => {
    const user = userEvent.setup();
    render(<LocaleSwitcher />);
    expect(screen.getByRole("radiogroup").getAttribute("aria-label")).toBe("Język");
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(AVAILABLE_LOCALES.length);
    expect(radios.some((r) => r.getAttribute("aria-checked") === "true")).toBe(true);
    const unselected = radios.find((r) => r.getAttribute("aria-checked") === "false");
    expect(unselected).toBeTruthy();
    await user.click(unselected as HTMLButtonElement);
    expect(getLocale()).toBe("en");
    expect(localStorage.getItem("abpm.locale")).toBe("en");
  });

  it("etykiety opcji to endonimy z wielkim inicjałem: „Polski” i „English”, niezależnie od locale przeglądarki", () => {
    // Etykiety nie zależą od navigator.language — endonimy są deterministyczne.
    Object.defineProperty(window.navigator, "language", { value: "en-US", configurable: true });
    const first = render(<LocaleSwitcher />);
    first.unmount();
    Object.defineProperty(window.navigator, "language", { value: "pl-PL", configurable: true });
    render(<LocaleSwitcher />);
    const labels = screen.getAllByRole("radio").map((r) => r.textContent ?? "");
    expect(labels).toHaveLength(AVAILABLE_LOCALES.length);
    expect(labels).toContain("Polski");
    expect(labels).toContain("English");
  });
});