// SPDX-License-Identifier: LicenseRef-ABPM
import { Network, Server } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Tabs } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

export const ABPM_TOOLS = "/config/mcp/abpm";

/** Zakładki ekranu MCP: zewnętrzne serwery i Narzędzia XBPM. */
export function McpTabs({ value }: { value: "servers" | "abpm" }) {
  const t = useT();
  const navigate = useNavigate();
  return (
    <Tabs
      label={t("mcp.tabs")}
      value={value}
      items={[
        { value: "servers", label: t("mcp.tab.servers"), icon: Server },
        { value: "abpm", label: t("mcp.abpm_tools"), icon: Network },
      ]}
      onChange={(next) => next !== value && navigate(next === "abpm" ? ABPM_TOOLS : "/config/mcp")}
    />
  );
}
