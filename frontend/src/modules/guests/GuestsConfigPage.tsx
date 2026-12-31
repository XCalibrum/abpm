// SPDX-License-Identifier: LicenseRef-ABPM
import { Settings, UserPlus, UserRound, UsersRound } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Alert, Button, Card, EmptyState, FilterBar, InputField, LinkButton, Page, Pagination, ProgressIndicator, Switch, Tabs, Tile, TileGrid, TileIcon, usePageSize, PAGE_SIZES, type TabItem } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { pageParams, searchParam, useAssistantList, type ListParam } from "@/shared/assistantList";
import { useFilterState } from "@/shared/filterState";
import { useT } from "@/shared/i18n";
import { BASE, CATALOG, type Group, type Person } from "./guestsApi";

type Tab = "people" | "groups" | "settings";

/** Konfiguracja, Goście: osoby z zewnątrz, ich grupy i ważność kodów (`?tab=groups`, `?tab=settings`). */
export function GuestsConfigPage() {
  const t = useT();
  const [params, setParams] = useSearchParams();
  const raw = params.get("tab");
  const tab: Tab = raw === "groups" || raw === "settings" ? raw : "people";
  const tabs: TabItem<Tab>[] = [
    { value: "people", label: t("guests.people"), icon: UserRound },
    { value: "groups", label: t("guests.groups"), icon: UsersRound },
    { value: "settings", label: t("guests.settings"), icon: Settings },
  ];
  const changeTab = (next: string) => setParams(next === "people" ? {} : { tab: next }, { replace: true });
  const tabParam: ListParam = { key: "tab", label: t("view.param.tab"), value: tab, set: changeTab, options: tabs.map(({ value, label }) => ({ value, label: String(label) })) };
  return (
    <Page
      title={t("guests.title")}
      actions={
        tab === "settings" ? undefined : (
          <LinkButton to={`${BASE}/${tab}/new`} variant="primary">
            {tab === "people" ? <UserPlus size={14} aria-hidden /> : <UsersRound size={14} aria-hidden />}
            {t(tab === "people" ? "guests.people.new" : "guests.groups.new")}
          </LinkButton>
        )
      }
    >
      <Tabs label={t("guests.title")} value={tab} items={tabs} onChange={changeTab} />
      {tab === "settings" ? <SettingsTab /> : <CatalogTab key={tab} kind={tab} tab={tabParam} />}
    </Page>
  );
}

/** Gości mogą być tysiące, więc szukanie i strony robi serwer. */
function CatalogTab({ kind, tab }: { kind: "people" | "groups"; tab: ListParam }) {
  const t = useT();
  const [data, setData] = useState<{ items: (Person | Group)[]; total: number } | null>(null);
  const [query, setQuery] = useFilterState(`guests.${kind}.query`, "");
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    const params = new URLSearchParams({ limit: String(size), offset: String((page - 1) * size) });
    if (query.trim()) params.set("q", query.trim());
    api<{ items: (Person | Group)[]; total: number }>(`${CATALOG}/${kind}?${params}`, { signal: ctrl.signal }).then(setData, (e: unknown) => (e as Error).name !== "AbortError" && setError(humanMessage(e)));
    return () => ctrl.abort();
  }, [kind, query, page, size]);

  const search = (value: string) => (setQuery(value), setPage(1));
  const items = data?.items ?? [];
  useAssistantList({
    params: [tab, searchParam(t, query, search), ...pageParams(t, page, setPage, size, (s) => (setSize(s), setPage(1)), PAGE_SIZES.tiles)],
    total: data?.total,
    items: items.map((x) => ({ id: x.id, name: x.name || ("email" in x ? x.email : x.id) })),
    open: `${BASE}/${kind}/{id}`,
    ready: data !== null,
  });

  return (
    <>
      {error && <Alert>{error}</Alert>}
      <FilterBar viewToggle search={query} onSearch={search} searchLabel={t(`guests.${kind}.search`)} label={t("filters.title")} active={[]} />
      {!data && !error && <ProgressIndicator active step={t("common.loading")} />}
      {data && items.length === 0 && <EmptyState icon={kind === "people" ? UserRound : UsersRound} text={t(`guests.${kind}.none`)} />}
      {items.length > 0 && (
        <TileGrid label={t(`guests.${kind}`)}>
          {items.map((x) =>
            "email" in x ? (
              <Tile key={x.id} to={`${BASE}/people/${x.id}`} mark={<TileIcon icon={UserRound} />} audit={x} title={x.name || x.email} subtitle={x.name ? x.email : undefined} meta={x.active ? [] : [t("guests.off")]} />
            ) : (
              <Tile key={x.id} to={`${BASE}/groups/${x.id}`} mark={<TileIcon icon={UsersRound} />} audit={x} title={x.name} subtitle={x.description || undefined} meta={[x.kind === "records" ? t("guests.group.records") : t("guests.group.count", { count: x.count ?? 0 })]} />
            ),
          )}
        </TileGrid>
      )}
      <Pagination top page={page} size={size} total={data?.total ?? 0} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
    </>
  );
}

interface GuestSettings {
  code_hours: number;
  session_hours: number;
  send_after_login: boolean;
  code_request: boolean;
  mail_ready?: boolean;
}

/** Ważność kodu i sesji oraz kiedy kod wychodzi pocztą: jedne dla wszystkich usług. */
function SettingsTab() {
  const t = useT();
  const [value, setValue] = useState<(Omit<GuestSettings, "code_hours" | "session_hours"> & { code_hours: string; session_hours: string }) | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const draft = (s: GuestSettings) => ({ ...s, code_hours: String(s.code_hours), session_hours: String(s.session_hours) });

  useEffect(() => {
    api<GuestSettings>(`${CATALOG}/settings`).then(
      (s) => setValue(draft(s)),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, []);

  const save = async () => {
    if (!value) return;
    setError(null);
    setSaved(false);
    setBusy(true);
    try {
      const body = { code_request: value.code_request, send_after_login: value.send_after_login };
      setValue(draft(await api<GuestSettings>(`${CATALOG}/settings`, { method: "PUT", body: { ...body, code_hours: Number(value.code_hours) || 24, session_hours: Number(value.session_hours) || 12 } })));
      setSaved(true);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  if (!value) return error ? <Alert>{error}</Alert> : <ProgressIndicator active step={t("common.loading")} />;
  return (
    <>
      {error && <Alert>{error}</Alert>}
      <Card title={t("guests.code")} collapseKey="guests.code">
        <div className="grid gap-3 sm:grid-cols-2">
          <InputField label={t("guests.code_hours")} type="number" min={1} max={8760} value={value.code_hours} onChange={(code_hours) => setValue({ ...value, code_hours })} />
          <InputField label={t("guests.session_hours")} type="number" min={1} max={720} value={value.session_hours} onChange={(session_hours) => setValue({ ...value, session_hours })} />
        </div>
        <Switch label={t("guests.code_request")} checked={value.code_request} onChange={(code_request) => setValue({ ...value, code_request })} />
        <Switch label={t("guests.send_after_login")} checked={value.send_after_login} onChange={(send_after_login) => setValue({ ...value, send_after_login })} />
        {value.mail_ready === false && <p className="text-xs text-muted">{t("guests.no_mail")}</p>}
        <div className="flex items-center gap-3">
          <Button variant="primary" onClick={() => void save()} disabled={busy}>
            {t("common.save")}
          </Button>
          {saved && (
            <span role="status" className="text-xs text-success">
              {t("guests.saved")}
            </span>
          )}
        </div>
      </Card>
    </>
  );
}
