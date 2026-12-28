// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { mockApi } from "@/test/utils";
import { ResultKnowledgeCard } from "../ResultKnowledgeCard";

const base = { knowledge_id: "k1", knowledge_title: "Magazyn", document_id: null, document_title: null, note: "", title: "", element: null };
const show = (json: unknown) => {
  const calls = mockApi({ "GET /knowledge-work/run-1": () => ({ json }) });
  const view = render(
    <MemoryRouter>
      <ResultKnowledgeCard runId="run-1" />
    </MemoryRouter>,
  );
  return { calls, view };
};

describe("wiedza przy wyniku", () => {
  it("pokazuje dokumenty, powiązania i źródło, do którego przypięto przebieg", async () => {
    show({
      documents: [{ id: "d1", title: "zwroty.md", knowledge_id: "k1", knowledge_title: "Magazyn" }],
      relations: [
        { ...base, id: "r1", kind: "issue", value: "DEMO-7" },
        { ...base, id: "r2", kind: "process_run", value: "run-1", element: { title: "Ten przebieg", url: "/runs/run-1" } },
      ],
    });
    const card = await screen.findByRole("region", { name: "Wiedza" });
    expect(within(card).getByRole("link", { name: "zwroty.md" })).toHaveAttribute("href", "/config/knowledge/k1/documents/d1");
    expect(within(card).getByText("DEMO-7")).toBeInTheDocument();
    expect(within(within(card).getByRole("list", { name: "Przebieg przypięty do" })).getByRole("link", { name: "Magazyn" })).toHaveAttribute("href", "/config/knowledge/k1");
    expect(within(card).queryByRole("link", { name: "Ten przebieg" })).toBeNull();
  });

  it("bez wiedzy nie ma sekcji", async () => {
    const { calls, view } = show({ documents: [], relations: [] });
    await waitFor(() => expect(calls).toHaveLength(1));
    await waitFor(() => expect(view.container).toBeEmptyDOMElement());
  });
});
