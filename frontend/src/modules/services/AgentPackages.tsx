// SPDX-License-Identifier: LicenseRef-ABPM
import { Bot } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Alert, Button, Card } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { CATALOG_BASE } from "./McpCatalogPage";

interface AgentPackage {
  slug: string;
  name: string;
  description: string;
  servers: { slug: string; name: string; readiness: string; installed: boolean }[];
  installable: boolean;
  ready_to_install: boolean;
}

/** Paczki agentów tematycznych: serwery MCP instaluje się osobno, potem jednym przyciskiem powstaje skill i agent. */
export function AgentPackages() {
  const t = useT();
  const navigate = useNavigate();
  const [items, setItems] = useState<AgentPackage[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    api<{ items: AgentPackage[] }>("/mcp/agent-packages").then((r) => setItems(r.items), () => setItems([]));
  }, []);

  const create = async (p: AgentPackage) => {
    setBusy(p.slug);
    setError(null);
    try {
      const r = await api<{ agent_id: string }>(`/agents/packages/${p.slug}/install`, { method: "POST", body: {} });
      navigate(`/agents/${r.agent_id}`);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(null);
    }
  };

  if (items.length === 0) return null;
  return (
    <Card title={t("agentpack.title")} icon={Bot} collapseKey="mcp.agent_packages">
      {error && <Alert>{error}</Alert>}
      <ul className="space-y-3">
        {items.map((p) => (
          <li key={p.slug} className="space-y-1 rounded-lg border border-border p-3">
            <p className="font-medium">{p.name}</p>
            <p className="text-sm text-muted">{p.description}</p>
            <p className="text-xs text-muted">
              {p.servers.map((x) => (
                <span key={x.slug} className="mr-2 inline-block">
                  <Link to={`${CATALOG_BASE}/${x.slug}`} className="link">
                    {x.name}
                  </Link>
                  {x.installed ? ` (${t("mcpcat.installed")})` : ""}
                </span>
              ))}
            </p>
            {!p.installable && <p className="text-xs text-warning">{t("agentpack.blocked")}</p>}
            <Button variant="secondary" disabled={!p.ready_to_install || busy === p.slug} aria-label={`${t("agentpack.create")}: ${p.name}`} onClick={() => void create(p)}>
              {t("agentpack.create")}
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
