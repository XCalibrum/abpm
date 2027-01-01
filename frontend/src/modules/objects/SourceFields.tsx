// SPDX-License-Identifier: LicenseRef-ABPM
import { Table2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Alert, Button, ChoiceField, Editing, ProgressIndicator, Segmented, Switch } from "@/modules/design_system";
import { isConnector, useConnectors, type QueryCheck } from "@/modules/services/connectors";
import { QueryEditor } from "@/modules/services/QueryEditor";
import { ResourceDialog } from "@/modules/services/ResourcePicker";
import { ENVIRONMENTS, type ServiceItem } from "@/modules/services/servicesApi";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { MAX_KEY, previewSource, type External, type SourceColumn, type SourcePreview, type WriteRight } from "./external";

const RIGHTS: WriteRight[] = ["allow_create", "allow_update", "allow_delete"];

/** Usługa źródła. `null` = jeszcze się wczytuje. */
export function useService(id: string): { service: ServiceItem | null; error: string | null } {
  const [service, setService] = useState<ServiceItem | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setService(null);
    setError(null);
    if (!id) return;
    let alive = true;
    api<ServiceItem>(`/services/${id}`).then(
      (s) => alive && setService(s),
      (e: unknown) => alive && setError(humanMessage(e)),
    );
    return () => void (alive = false);
  }, [id]);
  return { service, error };
}

/**
 * Źródło obiektu zewnętrznego: środowisko, tabela albo zapytanie, klucz wiersza i prawa zapisu. Zmiana źródła
 * najpierw pyta system o kolumny, a dopiero potem trafia do `onChange` (drugi argument to odpowiedź systemu),
 * więc wartość zawsze wskazuje coś, co istnieje.
 */
export function SourceFields({ service, value, columns, busy = false, onChange }: { service: ServiceItem; value: External; columns: SourceColumn[]; busy?: boolean; onChange: (next: External, found?: SourcePreview) => void }) {
  const t = useT();
  const connectors = useConnectors();
  const connector = connectors?.find((c) => c.id === service.settings.connector);
  const [mode, setMode] = useState(value.source);
  const [text, setText] = useState(value.query);
  const [checked, setChecked] = useState<QueryCheck | null>(null);
  const [picking, setPicking] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const asked = useRef(0);
  useEffect(() => {
    setMode(value.source);
    setText(value.query);
  }, [value.source, value.query]);

  if (!connectors) return <ProgressIndicator active />;
  // zwykła usługa z interfejsem ma gotowe rodzaje rekordów, a nie język zapytań
  const plain = !isConnector(service);
  if (plain ? !service.interfaces?.length : !connector) return <Alert>{t(plain ? "svc.iface.off" : "svc.connector.off")}</Alert>;

  const load = async (next: External) => {
    const turn = ++asked.current;
    setLoading(true);
    setError(null);
    try {
      const found = await previewSource(next);
      if (turn !== asked.current) return;
      const names = new Set(found.columns.map((c) => c.name));
      const kept = next.key.length > 0 && next.key.every((k) => names.has(k));
      onChange({ ...next, key: kept ? next.key : found.key.slice(0, MAX_KEY) }, found);
    } catch (e) {
      if (turn === asked.current) setError(humanMessage(e));
    } finally {
      if (turn === asked.current) setLoading(false);
    }
  };
  const active = ENVIRONMENTS.filter((e) => !!service.settings.environments[e]?.base_url && service.settings.environments[e].enabled !== false);
  const chosen = value.source === "table" ? !!value.resource : !!value.query;
  const setEnvironment = (environment: string) => (chosen ? void load({ ...value, environment }) : onChange({ ...value, environment }));
  const problem = checked?.ok ? (!checked.read_only ? "obj.ext.query_reads" : checked.params.length ? "obj.ext.query_params" : null) : null;
  const fresh = text.trim() !== "" && (value.source !== "query" || text !== value.query);
  const bound = plain ? service.interfaces?.find((i) => i.id === value.resource) : undefined;
  const rights = plain ? RIGHTS.filter((r) => !!bound?.methods[r.replace("allow_", "")]?.operation) : RIGHTS;
  const pickLabel = t(plain ? "obj.ext.pick_interface" : "obj.ext.pick_table");
  const free = columns.filter((c) => !value.key.includes(c.name));

  return (
    <div className="space-y-4">
      {(active.length > 1 || !!value.environment) && (
        <Segmented<string> label={t("svc.call.environment")} value={value.environment} onChange={setEnvironment} options={[{ value: "", label: t("svc.call.environment.default") }, ...active.map((e) => ({ value: e as string, label: t(`svc.environment.${e}`) }))]} />
      )}
      {!plain && <Segmented<External["source"]> label={t("obj.ext.source")} value={mode} onChange={setMode} options={[{ value: "table", label: t("obj.ext.table") }, { value: "query", label: t("obj.ext.query") }]} />}
      {plain || !connector || mode === "table" ? (
        <div className="space-y-1">
          <Button aria-label={`${t("choice.choose")}: ${plain ? pickLabel : t("svc.query.pick_table")}`} onClick={() => setPicking(true)} className="h-auto max-w-full justify-start text-left">
            <Table2 size={14} aria-hidden className="shrink-0" />
            <span className="min-w-0 whitespace-normal break-all">{bound?.name || value.resource || pickLabel}</span>
          </Button>
          <ResourceDialog
            open={picking}
            title={plain ? pickLabel : undefined}
            onOpenChange={setPicking}
            serviceId={service.id}
            environment={value.environment}
            value={value.resource || null}
            onPick={(resource) => {
              setPicking(false);
              void load({ ...value, source: "table", resource, query: "" });
            }}
          />
        </div>
      ) : (
        <div className="space-y-2">
          <QueryEditor serviceId={service.id} connector={connector} value={text} onChange={setText} onChecked={setChecked} environment={value.environment || undefined} plainRead />
          {problem && <Alert>{t(problem)}</Alert>}
          {fresh && (
            <Editing>
              <Button variant="primary" disabled={!checked?.ok || !!problem} busy={loading} onClick={() => void load({ ...value, source: "query", query: text, resource: "", allow_create: false, allow_update: false, allow_delete: false })}>
                {t("obj.ext.use_query")}
              </Button>
            </Editing>
          )}
        </div>
      )}
      <ProgressIndicator active={loading || busy} step={loading ? t("obj.ext.loading") : undefined} />
      {error && <Alert>{error}</Alert>}
      {chosen && mode === value.source && (
        <>
          <fieldset className="space-y-2">
            <legend className="mb-1 text-sm text-muted">{t("obj.ext.key")}</legend>
            {value.key.length > 0 && (
              <ul aria-label={t("obj.ext.key")} className="divide-y divide-border rounded-md border border-border">
                {value.key.map((k) => (
                  <li key={k} className="flex items-center gap-2 px-2 py-1.5 text-sm">
                    <code className="min-w-0 flex-1 break-all font-mono text-xs">{k}</code>
                    <Editing>
                      <button type="button" aria-label={t("obj.ext.key_remove", { name: k })} title={t("obj.ext.key_remove", { name: k })} onClick={() => onChange({ ...value, key: value.key.filter((x) => x !== k) })} className="grid h-7 w-7 shrink-0 place-items-center rounded-md text-muted hover:bg-raised hover:text-danger">
                        <X size={14} aria-hidden />
                      </button>
                    </Editing>
                  </li>
                ))}
              </ul>
            )}
            {value.key.length === 0 && <p className="text-sm text-danger">{t("obj.ext.key_needed")}</p>}
            {value.key.length < MAX_KEY && free.length > 0 && (
              <Editing>
                <ChoiceField modal label={t("obj.ext.key_add")} buttonLabel={t("obj.ext.key_add")} value={null} onChange={(k) => onChange({ ...value, key: [...value.key, k] })} choices={free.map((c) => ({ value: c.name, label: c.name, detail: c.type }))} />
              </Editing>
            )}
          </fieldset>
          {value.source === "table" && rights.length > 0 && (
            <fieldset className="space-y-1">
              <legend className="mb-1 text-sm text-muted">{t("obj.ext.rights")}</legend>
              <div className="flex flex-wrap gap-x-5 gap-y-1">
                {rights.map((r) => (
                  <Switch key={r} checked={value[r]} disabled={busy} onChange={(on) => onChange({ ...value, [r]: on })} label={t(`obj.ext.${r}`)} />
                ))}
              </div>
            </fieldset>
          )}
        </>
      )}
    </div>
  );
}

