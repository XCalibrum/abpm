// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronDown, ChevronRight, ExternalLink, Plus, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Button, PickerDialog, ToggleList, useProbe, type PickerSource } from "@/modules/design_system";
import type { CatalogTool } from "@/modules/services/McpPage";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { refOf, sameRef, type ToolRef } from "./agentsApi";

interface ToolService {
  id: string;
  name: string;
  folder_id: string | null;
  tool_count: number;
}

const SERVICES: PickerSource<ToolService> = {
  path: "/mcp/tools/services",
  folderScope: "services",
  toItem: (s) => ({ id: s.id, label: s.name, detail: String(s.tool_count), folder_id: s.folder_id }),
};

function useServiceTools(serviceIds: string[]) {
  const key = serviceIds.join(",");
  const [tools, setTools] = useState<Record<string, CatalogTool[]>>({});
  useEffect(() => {
    for (const id of serviceIds) {
      if (tools[id]) continue;
      api<{ items: CatalogTool[] }>(`/mcp/tools?service_id=${encodeURIComponent(id)}`).then(
        (r) => setTools((prev) => ({ ...prev, [id]: r.items })),
        () => setTools((prev) => ({ ...prev, [id]: [] })),
      );
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return tools;
}

/** Wiersz usługi w oknie wyboru: kliknięcie nazwy rozwija wiersz i wczytuje jej narzędzia. Przejście do usługi ma ikonę po prawej, obok licznika. */
function ServiceRow({ service, value, onToggle, badge }: { service: ToolService; value: ToolRef[]; onToggle: (tool: CatalogTool, on: boolean) => void; badge: (tool: CatalogTool) => ReactNode }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const tools = useServiceTools(open ? [service.id] : [])[service.id];
  // operacja w dwóch środowiskach to dwa narzędzia, więc liczba wszystkich bierze się z wczytanej listy
  const picked = value.filter((r) => r.service_id === service.id).length;
  return (
    <li>
      <div className="flex items-center gap-1.5 rounded-md px-1 py-1.5 text-sm">
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex min-w-0 flex-1 items-center gap-1.5 rounded-md text-left hover:bg-raised">
          {open ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
          <span className="truncate">{service.name}</span>
        </button>
        <span className="shrink-0 text-xs tabular-nums text-muted">
          {picked}/{tools?.length ?? service.tool_count}
        </span>
        <Link to={`/config/services/${service.id}`} aria-label={t("svc.open")} className="grid h-6 w-6 shrink-0 place-items-center rounded-md text-muted hover:bg-raised hover:text-text">
          <ExternalLink size={14} aria-hidden />
        </Link>
      </div>
      {open && tools && (
        <div className="ml-5 border-l border-border pl-3">
          <ToggleList
            label={service.name}
            items={tools.map((tool) => ({ key: tool.name, label: tool.environment ? `${tool.title} · ${t(`svc.environment.${tool.environment}`)}` : tool.title, to: `/config/services/${tool.service_id}/operations/${tool.operation}`, checked: value.some((r) => sameRef(r, tool)), badge: badge(tool) }))}
            onToggle={(name, on) => {
              const tool = tools.find((x) => x.name === name);
              if (tool) onToggle(tool, on);
            }}
          />
        </div>
      )}
    </li>
  );
}

/**
 * Narzędzia usług zewnętrznych: do 10 usług — widok `small` (wszystkie narzędzia w miejscu);
 * więcej — podsumowanie wybranych narzędzi i okno z drzewem folderów usług, szukaniem i leniwym
 * wczytywaniem narzędzi po rozwinięciu usługi.
 */
export function ServiceToolsPicker({ value, onChange, small, badge, label, addLabel }: { value: ToolRef[]; onChange: (refs: ToolRef[]) => void; small: (catalog: CatalogTool[]) => ReactNode; badge: (tool: CatalogTool) => ReactNode; label: string; addLabel: string }) {
  const t = useT();
  const { page, many } = useProbe(SERVICES, () => undefined);
  const [catalog, setCatalog] = useState<CatalogTool[] | null>(null);
  useEffect(() => {
    if (page && !many) api<{ items: CatalogTool[] }>("/mcp/tools").then((r) => setCatalog(r.items), () => setCatalog([]));
  }, [page, many]);
  const [open, setOpen] = useState(false);
  const chosenTools = useServiceTools(many ? [...new Set(value.map((r) => r.service_id))] : []);
  if (!page) return <p className="text-sm text-muted">{t("common.loading")}</p>;
  if (!many) return <>{catalog ? small(catalog) : null}</>;

  const toggle = (tool: CatalogTool, on: boolean) => {
    const ref = refOf(tool);
    onChange(on ? [...value.filter((r) => !sameRef(r, ref)), ref] : value.filter((r) => !sameRef(r, ref)));
  };
  const title = (ref: ToolRef) => {
    const tool = chosenTools[ref.service_id]?.find((x) => sameRef(x, ref));
    return tool ? `${tool.service_name} · ${tool.title}` : ref.operation;
  };
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-muted">{t("picker.chosen", { count: value.length })}</span>
        <Button onClick={() => setOpen(true)}>
          <Plus size={14} aria-hidden />
          {addLabel}
        </Button>
      </div>
      {value.length > 0 && (
        <ul aria-label={label} className="divide-y divide-border">
          {value.map((ref) => (
            <li key={`${ref.service_id}:${ref.operation}:${ref.environment ?? ""}`} className="flex items-center gap-2 py-1.5 text-sm">
              <Link to={`/config/services/${ref.service_id}/operations/${ref.operation}`} className="min-w-0 flex-1 truncate link">
                {title(ref)}
              </Link>
              <button type="button" aria-label={t("picker.remove", { name: title(ref) })} onClick={() => onChange(value.filter((r) => !sameRef(r, ref)))} className="grid h-6 w-6 place-items-center rounded-md text-muted hover:bg-raised hover:text-text">
                <X size={14} aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      <PickerDialog
        open={open}
        onOpenChange={setOpen}
        title={label}
        source={SERVICES}
        render={(rows) => (
          <ul aria-label={label}>
            {rows.map((s) => (
              <ServiceRow key={s.id} service={s} value={value} onToggle={toggle} badge={badge} />
            ))}
          </ul>
        )}
      />
    </div>
  );
}
