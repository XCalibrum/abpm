// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { mockApi, renderApp } from "@/test/utils";
import { loadAddon, setAddonImporter } from "../sdk";

type Props = { processId: string; values: Record<string, unknown>; onChange: (v: Record<string, unknown>) => void };

describe("pola startu procesu dla dodatków", () => {
  it("rysuje formularz startu i oddaje wartości ze stałymi z bloczka startowego", async () => {
    setAddonImporter(async () => ({}));
    await loadAddon("/x.js");
    const sdk = (window as unknown as { XBPM: { panels: { ProcessInputs: React.ComponentType<Props> } } }).XBPM;
    mockApi({
      "GET /processes/p1": () => ({
        json: { id: "p1", name: "Światło", spec: { trigger: { kind: "manual", params: { miejsce: "Salon" } }, inputs: { sections: [{ title: "", fields: [{ key: "miejsce", label: "Miejsce", type: "text" }] }] } } },
      }),
    });
    const onChange = vi.fn();
    const { ProcessInputs } = sdk.panels;
    renderApp(<ProcessInputs processId="p1" values={{}} onChange={onChange} />);
    expect(await screen.findByLabelText(/Miejsce/)).toBeInTheDocument();
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ miejsce: "Salon" })));
  });
});
