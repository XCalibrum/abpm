// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ToggleList } from "../ToggleList";

describe("ToggleList", () => {
  it("keeps required selections checked and disabled", async () => {
    const onToggle = vi.fn();
    const user = userEvent.setup();
    render(
      <ToggleList
        label="Serwery MCP"
        items={[{ key: "mcp-1", label: "Dokumentacja", checked: true, disabled: true }]}
        onToggle={onToggle}
      />,
    );

    const toggle = screen.getByRole("switch", { name: "Dokumentacja" });
    expect(toggle).toBeChecked();
    expect(toggle).toBeDisabled();
    await user.click(toggle);
    expect(onToggle).not.toHaveBeenCalled();
  });
});
