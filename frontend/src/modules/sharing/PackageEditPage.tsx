// SPDX-License-Identifier: LicenseRef-ABPM
import { Link2, Save, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Button, Card, Page, Switch, Tabs, TextArea, TextField, type TabItem } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { KindPicker } from "./PackageBuilderPage";
import { BASE, KINDS, KIND_META, type PackageSummary, type PickItem, type SharingKind } from "./sharingApi";

const keyOf = (i: { kind: string; id: string }) => `${i.kind}:${i.id}`;

/** Zmiana zapisanej paczki: nazwa, opis, usuwanie elementów i dokładanie nowych (z zależnościami). */
export function PackageEditPage() {
  const t = useT();
  const nav = useNavigate();
  const { packageId = "" } = useParams();
  const { can } = useCurrentUser();
  const kinds = useMemo(() => KINDS.filter((k) => can(KIND_META[k].permission)), [can]);
  const [pkg, setPkg] = useState<PackageSummary | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [removed, setRemoved] = useState<Set<number>>(new Set());
  const [kind, setKind] = useState<SharingKind>(kinds[0] ?? "agent");
  const [picked, setPicked] = useState<Map<string, PickItem>>(new Map());
  const [withDeps, setWithDeps] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const back = `${BASE}/${packageId}`;

  useEffect(() => {
    api<PackageSummary>(`/transfer/packages/${packageId}`).then(
      (p) => {
        setPkg(p);
        setName(p.name);
        setDescription(p.description);
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [packageId]);

  const toggle = (item: PickItem) =>
    setPicked((prev) => {
      const next = new Map(prev);
      if (next.has(keyOf(item))) next.delete(keyOf(item));
      else next.set(keyOf(item), item);
      return next;
    });
  const flip = (n: number) =>
    setRemoved((prev) => {
      const next = new Set(prev);
      if (next.has(n)) next.delete(n);
      else next.add(n);
      return next;
    });

  const save = async () => {
    setError(null);
    if (!name.trim()) return setError(t("sharing.error.name"));
    setBusy(true);
    try {
      await api(`/transfer/packages/${packageId}`, {
        method: "PUT",
        body: { name: name.trim(), description, remove: [...removed], items: [...picked.values()].map(({ kind: k, id }) => ({ kind: k, id })), with_dependencies: withDeps },
      });
      nav(back);
    } catch (e) {
      setError(humanMessage(e));
      setBusy(false);
    }
  };

  const counts = (k: SharingKind) => [...picked.values()].filter((i) => i.kind === k).length;
  const tabs: TabItem<SharingKind>[] = kinds.map((k) => ({ value: k, label: `${t(`sharing.kind.${k}`)}${counts(k) ? ` (${counts(k)})` : ""}`, icon: KIND_META[k].icon }));

  return (
    <Page
      title={pkg?.name ?? t("nav.sharing")}
      crumbs={[
        { label: t("nav.sharing"), to: BASE },
        { label: pkg?.name ?? "…", to: back },
      ]}
      actions={
        <>
          <Button variant="ghost" onClick={() => nav(back)}>
            {t("common.cancel")}
          </Button>
          <Button variant="primary" onClick={() => void save()} disabled={!pkg || busy}>
            <Save size={14} aria-hidden />
            {t("common.save")}
          </Button>
        </>
      }
    >
      {error && <Alert>{error}</Alert>}
      {pkg && (
        <>
          <Card title={t("sharing.builder.about")} collapseKey="sharing.about">
            <div className="space-y-3">
              <TextField label={t("sharing.field.name")} value={name} onCommit={setName} />
              <TextArea label={t("sharing.field.description")} value={description} onChange={setDescription} rows={3} />
            </div>
          </Card>
          <Card title={`${t("sharing.builder.contents")} (${pkg.items.length - removed.size})`} collapseKey="sharing.contents">
            <ul className="divide-y divide-border">
              {pkg.items.map((it, n) => {
                const Icon = KIND_META[it.kind].icon;
                const gone = removed.has(n);
                return (
                  <li key={n} className="flex items-center gap-3 py-2 text-sm">
                    <span className="grid h-7 w-7 shrink-0 place-items-center rounded-md bg-accent/10 text-accent" title={t(`sharing.kind.${it.kind}`)}>
                      <Icon size={15} aria-hidden />
                    </span>
                    <span className={gone ? "min-w-0 flex-1 truncate text-muted line-through" : "min-w-0 flex-1 truncate"}>{it.name}</span>
                    {it.dependency && (
                      <span className="flex shrink-0 items-center gap-1 rounded-full bg-raised px-2 py-0.5 text-xs text-muted">
                        <Link2 size={11} aria-hidden />
                        {t("sharing.dependency")}
                      </span>
                    )}
                    <button type="button" className="rounded p-1 text-muted hover:bg-raised hover:text-text" aria-label={`${gone ? t("sharing.restore") : t("sharing.remove")}: ${it.name}`} onClick={() => flip(n)}>
                      {gone ? t("sharing.restore") : <X size={14} aria-hidden />}
                    </button>
                  </li>
                );
              })}
            </ul>
          </Card>
          {kinds.length > 0 && (
            <Card title={t("sharing.edit.add")} collapseKey="sharing.add" actions={<Switch checked={withDeps} onChange={setWithDeps} label={t("sharing.builder.deps")} />}>
              <div className="space-y-3">
                <Tabs<SharingKind> label={t("sharing.builder.kinds")} value={kind} items={tabs} onChange={setKind} />
                <KindPicker key={kind} kind={kind} picked={picked} onToggle={toggle} />
              </div>
            </Card>
          )}
        </>
      )}
    </Page>
  );
}
