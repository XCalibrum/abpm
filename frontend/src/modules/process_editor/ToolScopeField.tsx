// SPDX-License-Identifier: LicenseRef-ABPM
import { Wrench } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Button, InputField, Modal, Switch } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { refOf } from "@/modules/agents/agentsApi";
import type { ToolScope } from "./processApi";

const PAGE = 50;

interface Options {
  services: { service_id: string; operation: string; environment?: string; service_name: string; name: string; description: string }[];
  servers: { server_id: string; name: string; tools: { name: string; description: string }[] }[];
}

interface Row {
  key: string;
  group: string;
  groupKey: string;
  name: string;
  description: string;
}

const serverKey = (id: string, tool: string) => `m|${id}|${tool}`;
const serviceKey = (x: { service_id: string; operation: string; environment?: string }) => `s|${x.service_id}|${x.operation}|${x.environment ?? ""}`;

function rowsOf(o: Options): Row[] {
  return [
    ...o.servers.flatMap((s) => s.tools.map((x) => ({ key: serverKey(s.server_id, x.name), groupKey: s.server_id, group: s.name, name: x.name, description: x.description }))),
    ...o.services.map((x) => ({ key: serviceKey(x), groupKey: `${x.service_id}|${x.environment ?? ""}`, group: x.service_name, name: x.name, description: x.description })),
  ];
}

function selectionOf(scope: ToolScope, o: Options): Set<string> {
  const out = new Set(scope.tools.map(serviceKey));
  for (const picked of scope.servers) {
    const names = picked.tools ?? o.servers.find((s) => s.server_id === picked.server_id)?.tools.map((x) => x.name) ?? [];
    for (const n of names) out.add(serverKey(picked.server_id, n));
  }
  return out;
}

/** Serwer zaznaczony w całości dostaje `tools: null`, więc obejmie też narzędzia dodane później. */
export function scopeOf(selected: Set<string>, o: Options): ToolScope {
  return {
    tools: o.services.filter((x) => selected.has(serviceKey(x))).map(refOf),
    servers: o.servers.flatMap((s) => {
      const names = s.tools.filter((x) => selected.has(serverKey(s.server_id, x.name))).map((x) => x.name);
      if (!names.length) return [];
      return [{ server_id: s.server_id, tools: names.length === s.tools.length ? null : names }];
    }),
  };
}

/** Zakres narzędzi zadania: w formularzu jeden wiersz, wybór w oknie z szukaniem i stronami. */
export function ToolScopeField({ agentId, scope, setScope, fallback, setFallback }: { agentId: string; scope: ToolScope | null; setScope: (s: ToolScope | null) => void; fallback: boolean; setFallback: (on: boolean) => void }) {
  const t = useT();
  const [options, setOptions] = useState<Options | null>(null);
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [query, setQuery] = useState("");
  const [onlyPicked, setOnlyPicked] = useState(false);
  const [page, setPage] = useState(0);

  useEffect(() => {
    let live = true;
    api<Options>(`/agents/${agentId}/tool-scope`).then(
      (o) => live && setOptions(o),
      () => live && setOptions(null),
    );
    return () => {
      live = false;
    };
  }, [agentId]);

  const rows = useMemo(() => (options ? rowsOf(options) : []), [options]);
  if (!options || (!rows.length && !scope)) return null;

  const needle = query.trim().toLowerCase();
  const found = rows.filter((r) => (!onlyPicked || selected.has(r.key)) && (!needle || `${r.group} ${r.name} ${r.description}`.toLowerCase().includes(needle)));
  const last = Math.max(0, Math.ceil(found.length / PAGE) - 1);
  const current = Math.min(page, last);
  const shown = found.slice(current * PAGE, (current + 1) * PAGE);
  const inScope = scope ? rows.filter((r) => selectionOf(scope, options).has(r.key)).length : rows.length;

  const show = () => {
    setSelected(scope ? selectionOf(scope, options) : new Set());
    setQuery("");
    setOnlyPicked(false);
    setPage(0);
    setOpen(true);
  };
  const flip = (keys: string[], on: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev);
      for (const k of keys) {
        if (on) next.add(k);
        else next.delete(k);
      }
      return next;
    });

  return (
    <div className="space-y-2">
      <p className="text-sm text-muted">{t("process.scope.label")}</p>
      <Button type="button" variant="ghost" onClick={show}>
        <Wrench size={14} aria-hidden />
        {scope ? t("process.scope.some", { n: String(inScope), total: String(rows.length) }) : t("process.scope.all", { total: String(rows.length) })}
      </Button>
      {scope && <Switch checked={fallback} onChange={setFallback} label={t("process.scope.fallback")} />}
      <Modal
        open={open}
        onOpenChange={setOpen}
        title={t("process.scope.title")}
        icon={Wrench}
        actions={
          <>
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setScope(null);
                setOpen(false);
              }}
            >
              {t("process.scope.reset")}
            </Button>
            <Button
              type="button"
              disabled={selected.size === 0}
              onClick={() => {
                setScope(scopeOf(selected, options));
                setOpen(false);
              }}
            >
              {t("process.scope.apply", { n: String(selected.size) })}
            </Button>
          </>
        }
      >
        {/* eslint-disable-next-line jsx-a11y/no-static-element-interactions -- tylko zatrzymuje Enter */}
        <div
          className="space-y-3"
          onKeyDown={(e) => {
            if (e.key === "Enter") e.preventDefault(); // okno siedzi w formularzu kroku
          }}
        >
          <InputField
            label={t("process.scope.search")}
            value={query}
            onChange={(v) => {
              setQuery(v);
              setPage(0);
            }}
          />
          <div className="flex flex-wrap items-center gap-2">
            <Switch
              checked={onlyPicked}
              onChange={(on) => {
                setOnlyPicked(on);
                setPage(0);
              }}
              label={t("process.scope.only_picked")}
            />
            <span className="flex-1" />
            <Button type="button" variant="ghost" disabled={!found.length} onClick={() => flip(found.map((r) => r.key), true)}>
              {t("process.scope.check_found", { n: String(found.length) })}
            </Button>
            <Button type="button" variant="ghost" disabled={!selected.size} onClick={() => setSelected(new Set())}>
              {t("process.scope.clear")}
            </Button>
          </div>
          {!found.length && <p className="text-sm text-muted">{t("process.scope.empty")}</p>}
          <ul>
            {shown.map((r, i) => (
              <li key={r.key}>
                {(i === 0 || shown[i - 1]?.groupKey !== r.groupKey) && (
                  <label className="mt-3 flex items-center gap-2 border-b border-border pb-1 text-sm font-semibold">
                    <input
                      type="checkbox"
                      checked={rows.filter((x) => x.groupKey === r.groupKey).every((x) => selected.has(x.key))}
                      onChange={(e) =>
                        flip(
                          rows.filter((x) => x.groupKey === r.groupKey).map((x) => x.key),
                          e.target.checked,
                        )
                      }
                    />
                    {r.group}
                  </label>
                )}
                <label className="flex items-start gap-2 rounded-md px-1 py-1 text-sm hover:bg-raised">
                  <input type="checkbox" className="mt-1" checked={selected.has(r.key)} onChange={(e) => flip([r.key], e.target.checked)} />
                  <span className="min-w-0">
                    <span className="block break-all">{r.name}</span>
                    {r.description && r.description !== r.name && <span className="block truncate text-xs text-muted">{r.description}</span>}
                  </span>
                </label>
              </li>
            ))}
          </ul>
          {last > 0 && (
            <div className="flex items-center justify-center gap-3 text-sm">
              <Button type="button" variant="ghost" disabled={current === 0} onClick={() => setPage(current - 1)}>
                {t("process.scope.prev")}
              </Button>
              <span className="tabular-nums text-muted">
                {current + 1} / {last + 1}
              </span>
              <Button type="button" variant="ghost" disabled={current === last} onClick={() => setPage(current + 1)}>
                {t("process.scope.next")}
              </Button>
            </div>
          )}
        </div>
      </Modal>
    </div>
  );
}
