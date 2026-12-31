// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { KnowledgeConfig, McpServerInfo } from "./sourcesApi";

/** Czym dokładnie jest źródło: rodzaj, a dla adresu także sposób dostępu. */
export function useSourceKind(): (kind: string, config?: Partial<KnowledgeConfig> | null) => string {
  const t = useT();
  const [servers, setServers] = useState<McpServerInfo[]>([]);
  useEffect(() => {
    // bez listy serwerów (np. brak uprawnień) opis zostaje bez nazwy
    api<{ items?: McpServerInfo[] }>("/mcp/servers?limit=100").then(
      (page) => setServers(page.items ?? []),
      () => setServers([]),
    );
  }, []);
  const [services, setServices] = useState<{ id: string; name: string }[]>([]);
  useEffect(() => {
    api<{ items?: { id: string; name: string }[] }>("/mcp/tools/services?limit=100").then(
      (page) => setServices(page.items ?? []),
      () => setServices([]),
    );
  }, []);
  return (kind, config) => {
    const base = t(`agent.knowledge.${kind}`);
    if (kind !== "url") return base;
    if (config?.mcp_server_id) {
      const server = servers.find((s) => s.id === config.mcp_server_id)?.name;
      const service = services.find((s) => s.id === config.mcp_server_id)?.name;
      if (service) return t("src.kind.service_named", { kind: base, server: service });
      return server ? t("src.kind.mcp_named", { kind: base, server }) : t("src.kind.mcp", { kind: base });
    }
    return base;
  };
}
