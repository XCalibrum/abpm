// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { schemaFromExample } from "../BrokerPages";

const KAFKA = {
  id: "b1",
  name: "Zamówienia",
  base_url: "kafka://k1:9092",
  format: "kafka",
  source_url: null,
  credential_id: null,
  settings: {
    active_environment: "test",
    mock: false,
    mock_active: {},
    environments: { test: { base_url: "kafka://k1:9092", credential_id: null }, production: { base_url: null, credential_id: null } },
    broker: { kind: "kafka", tls: false, sasl_mechanism: "PLAIN" },
  },
  timeout_seconds: 30,
  operation_count: 1,
  enabled_count: 1,
  operations: [
    {
      name: "send_order",
      title: "Wyślij zamówienie",
      description: "",
      method: "GET",
      path: "",
      protocol: "kafka",
      read_only: false,
      effect_class: "compensable",
      enabled: true,
      input_schema: {},
      params: [],
      body_schema: { type: "object", properties: { id: { type: "string" } }, required: ["id"], examples: [{ id: "Z-1" }] },
      body_required: true,
      response_schema: null,
      response_example: null,
      error_schema: null,
      error_example: null,
      broker: { topic: "orders", exchange: "", routing_key: "", key_field: "id", headers: {} },
    },
  ],
};

describe("Usługa: kolejka lub temat", () => {
  it("schemat wiadomości z przykładu: typy pól, wymagane pola, przykład zostaje", () => {
    expect(schemaFromExample({ id: "Z-1", n: 2, ok: true, items: [{ sku: "a" }] })).toEqual({
      type: "object",
      properties: {
        id: { type: "string" },
        n: { type: "integer" },
        ok: { type: "boolean" },
        items: { type: "array", items: { type: "object", properties: { sku: { type: "string" } }, required: ["sku"] } },
      },
      required: ["id", "n", "ok", "items"],
      examples: [{ id: "Z-1", n: 2, ok: true, items: [{ sku: "a" }] }],
    });
  });

  it("kreator: formularz brokera z nazwą tematu, bez nazw Kafka i RabbitMQ, zapis przechodzi do usługi z gotowym narzędziem", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /credentials": () => ({ json: { items: [], total: 0 } }),
      "POST /services": () => ({ status: 201, json: KAFKA }),
      "GET /services/b1": () => ({ json: KAFKA }),
    });
    renderApp(<App />, { route: "/config/services/new" });
    await user.click(await screen.findByRole("radio", { name: "Kolejka lub temat" }));
    expect(await screen.findByRole("radio", { name: "Temat" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Kolejka" })).toBeInTheDocument();
    expect(screen.queryByText(/Kafka|RabbitMQ/)).toBeNull();
    await user.type(screen.getByLabelText(/^Nazwa(?! tematu)/), "Zamówienia");
    await user.type(screen.getByLabelText(/Serwery/), "k1:9092");
    await user.type(screen.getByLabelText(/Nazwa tematu/), "orders");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Zamówienia", base_url: "k1:9092", credential_id: null, broker: { kind: "kafka", destination: "orders", tls: false, ca_pem: null, sasl_mechanism: "PLAIN" } }));
    expect(await screen.findByText("TEMAT")).toBeInTheDocument();
  });

  it("nowa publikacja: temat, pole klucza i przykład wiadomości dają operację kafka ze schematem", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /services/b1": () => ({ json: { ...KAFKA, operations: [] } }),
      "POST /services/b1/operations": () => ({ status: 201, json: KAFKA }),
    });
    renderApp(<App />, { route: "/config/services/b1/operations/new" });
    await user.type(await screen.findByLabelText(/^Nazwa(?! tematu)/), "Wyślij zamówienie");
    await user.type(screen.getByLabelText(/^Nazwa tematu/), "orders");
    await user.type(screen.getByLabelText(/Pole klucza/), "id");
    await user.type(screen.getByLabelText(/Przykład wiadomości/), '{{"id": "Z-1"}');
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    const body = calls.find((c) => c.method === "POST")?.body as { name: string; operation: Record<string, unknown> };
    expect(body.name).toBe("wyslij_zamowienie");
    expect(body.operation).toMatchObject({ protocol: "kafka", broker: { topic: "orders", key_field: "id", exchange: "", routing_key: "", headers: {} }, body_schema: { type: "object", required: ["id"] } });
  });

  it("ekran usługi: operacja z tematem i protokołem, karta bezpieczeństwa połączenia", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /services/b1": () => ({ json: KAFKA }),
      "GET /credentials": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/services/b1" });
    expect(await screen.findByText("TEMAT")).toBeInTheDocument();
    expect(screen.getByText("orders")).toBeInTheDocument();
    expect(screen.getByText("Bezpieczeństwo połączenia")).toBeInTheDocument();
    expect(screen.getByLabelText(/Serwery \(Test/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Dodaj publikację" })).toHaveAttribute("href", "/config/services/b1/operations/new");
    expect(screen.queryByText(/REST/)).toBeNull();
  });

  it("ekran usługi: nazwa tematu widoczna i zmieniana w operacji publikacji", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /services/b1": () => ({ json: KAFKA }),
      "GET /credentials": () => ({ json: { items: [], total: 0 } }),
      "PUT /services/b1/operations/send_order": () => ({ json: KAFKA }),
    });
    renderApp(<App />, { route: "/config/services/b1" });
    const field = await screen.findByLabelText("Nazwa tematu");
    expect(field).toHaveValue("orders");
    await user.clear(field);
    await user.type(field, "faktury{Enter}");
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const body = calls.find((c) => c.method === "PUT")?.body as Record<string, unknown>;
    expect(body).toMatchObject({ title: "Wyślij zamówienie", protocol: "kafka", broker: { topic: "faktury", key_field: "id" }, effect_class: "compensable", enabled: true });
  });

  it("ekran usługi kolejki bez operacji: nazwa kolejki zakłada publikację", async () => {
    const user = userEvent.setup();
    const rabbit = { ...KAFKA, format: "rabbitmq", base_url: "amqp://mq", settings: { ...KAFKA.settings, broker: { kind: "rabbitmq", tls: false, sasl_mechanism: "PLAIN" } }, operations: [] };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /services/b1": () => ({ json: rabbit }),
      "GET /credentials": () => ({ json: { items: [], total: 0 } }),
      "POST /services/b1/operations": () => ({ status: 201, json: rabbit }),
    });
    renderApp(<App />, { route: "/config/services/b1" });
    await user.type(await screen.findByLabelText("Nazwa kolejki"), "zamowienia{Enter}");
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ name: "publikuj", operation: { title: "Wyślij do zamowienia", protocol: "amqp", broker: { routing_key: "zamowienia", exchange: "" } } });
  });
});
