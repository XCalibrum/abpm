// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { detectPlatform } from "@/shared/pwa";
import { InstallAppCard } from "../InstallAppCard";

const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1";

it("rozpoznaje system, z którego osoba instaluje aplikację", () => {
  expect(detectPlatform(IPHONE, 5, "iPhone")).toBe("ios-safari");
  expect(detectPlatform(IPHONE.replace("Version/17.0", "CriOS/120"), 5, "iPhone")).toBe("ios-other");
  expect(detectPlatform("Mozilla/5.0 (Linux; Android 14; Pixel 8) Chrome/120", 5, "Linux armv8l")).toBe("android");
  expect(detectPlatform("Mozilla/5.0 (Windows NT 10.0) Chrome/120", 0, "Win32")).toBe("desktop");
  // iPad w trybie „strona na komputer” podaje się jako Mac, ale ma ekran dotykowy
  expect(detectPlatform("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Safari/605", 5, "MacIntel")).toBe("ios-safari");
});

it("na telefonie karta prowadzi do instalacji XBPM Desktop, nie samego XBPM", () => {
  const ua = vi.spyOn(navigator, "userAgent", "get").mockReturnValue("Mozilla/5.0 (Linux; Android 14; Pixel 8) Chrome/120");
  try {
    render(<InstallAppCard />);
    expect(screen.getByRole("link", { name: "Zainstaluj XBPM Desktop" })).toHaveAttribute("href", "/desktop/");
    expect(screen.queryByRole("button", { name: "Zainstaluj aplikację" })).not.toBeInTheDocument();
  } finally {
    ua.mockRestore();
  }
});

it("karta instalacji pokazuje ikonę, wskazówkę z menu przeglądarki i link do XBPM Desktop", () => {
  render(<InstallAppCard />);
  expect(screen.getByRole("region", { name: "Aplikacja na urządzeniu" })).toBeInTheDocument();
  expect(screen.getByText("XBPM")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Otwórz XBPM Desktop" })).toHaveAttribute("href", "/desktop/");
});
