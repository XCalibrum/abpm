// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { HtmlEditor, HtmlView, linkHref } from "../HtmlEditor";

describe("HtmlEditor", () => {
  it("wstawione zdjęcie trafia do HTML jako data:", async () => {
    const onChange = vi.fn();
    render(<HtmlEditor label="Treść" value="" onChange={onChange} assist={false} />);
    const input = await screen.findByLabelText("Wstaw zdjęcie", { selector: "input" });
    await userEvent.upload(input, new File(["abc"], "kot.png", { type: "image/png" }));
    await waitFor(() => expect(onChange).toHaveBeenLastCalledWith(expect.stringContaining('src="data:image/png;base64,YWJj"')));
  });

  it("widok nie pokazuje skryptów ani obcych obrazów", async () => {
    const { container } = render(<HtmlView value={'<p>Dzień dobry</p><script>x()</script><img src="https://zly.example/p.gif"><a href="javascript:x()">tu</a>'} />);
    await screen.findByText("Dzień dobry");
    expect(container.querySelector("script, img")).toBeNull();
    expect(container.innerHTML).not.toContain("javascript:");
  });

  it("adres linku: tylko strony i e-mail", () => {
    expect(linkHref("example.com")).toBe("https://example.com");
    expect(linkHref("jan@example.com")).toBe("mailto:jan@example.com");
    expect(linkHref("javascript:alert(1)")).toBe("");
  });
});
