// SPDX-License-Identifier: LicenseRef-ABPM
import { Link2, Plus, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { Alert, AutoSaveStatus, Button, Card, ConfirmDialog, Page, Switch, Tabs, TextArea, TextField, useAutoSave, type TabItem } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { KindPicker } from "./PackageBuilderPage";
import { BASE, KINDS, KIND_META, type PackageSummary, type PickItem, type SharingKind } from "./sharingApi";

const keyOf = (i: { kind: string; id: string }) => `${i.kind}:${i.id}`;

/** Zmiana zapisanej paczki: nazwa, opis, usuwanie elementów i dokładanie nowych (z zależnościami). */
export function PackageEditPage() {
  const t = useT();
  const { packageId = "" } = useParams();
  const { can } = useCurrentUser();
  const kinds = useMemo(() => KINDS.filter((k) => can(KIND_META[k].permission)), [can]);
  const [pkg, setPkg] = useState<PackageSummary | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [removing, setRemoving] = useState<number | null>(null);
  const [kind, setKind] = useState<SharingKind>(kinds[0] ?? "agent");
  const [picked, setPicked] = useState<Map<string, PickItem>>(new Map());
  const [withDeps, setWithDeps] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // zapisy po kolei: usuwanie jest po pozycji, więc dwa naraz nie mogą się mijać
  const queue = useRef<Promise<unknown>>(Promise.resolve());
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
  const put = (change: { remove?: number[]; items?: { kind: string; id: string }[] }) => {
    const sent = queue.current.then(async () => {
      setError(null);
      try {
        setPkg(await api<PackageSummary>(`/transfer/packages/${packageId}`, { method: "PUT", body: { name: name.trim() || pkg?.name, description, remove: [], items: [], with_dependencies: withDeps, ...change } }));
        return true;
      } catch (e) {
        setError(humanMessage(e));
        return false;
      }
    });
    queue.current = sent;
    return sent;
  };
  const auto = useAutoSave(pkg ? [name.trim(), description] : null, () => {
    if (name.trim()) return put({});
    setError(t("sharing.error.name"));
    return false;
  });

  const act = async (change: Parameters<typeof put>[0]) => {
    setBusy(true);
    const ok = await put(change);
    setBusy(false);
    return ok;
  };
  const add = async () => {
    if (await act({ items: [...picked.values()].map(({ kind: k, id }) => ({ kind: k, id })) })) setPicked(new Map());
  };
  const remove = async () => {
    const n = removing!;
    setRemoving(null);
    await act({ remove: [n] });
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
      actions={<AutoSaveStatus state={auto.state} onRetry={() => void auto.flush()} />}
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
          <Card title={`${t("sharing.builder.contents")} (${pkg.items.length})`} collapseKey="sharing.contents">
            <ul className="divide-y divide-border">
              {pkg.items.map((it, n) => {
                const Icon = KIND_META[it.kind].icon;
                return (
                  <li key={n} className="flex items-center gap-3 py-2 text-sm">
                    <span className="grid h-7 w-7 shrink-0 place-items-center rounded-md bg-accent/10 text-accent" title={t(`sharing.kind.${it.kind}`)}>
                      <Icon size={15} aria-hidden />
                    </span>
                    <span className="min-w-0 flex-1 truncate">{it.name}</span>
                    {it.dependency && (
                      <span className="flex shrink-0 items-center gap-1 rounded-full bg-raised px-2 py-0.5 text-xs text-muted">
                        <Link2 size={11} aria-hidden />
                        {t("sharing.dependency")}
                      </span>
                    )}
                    <button type="button" className="rounded p-1 text-muted hover:bg-raised hover:text-text disabled:opacity-40" aria-label={`${t("sharing.remove")}: ${it.name}`} disabled={busy || pkg.items.length === 1} onClick={() => setRemoving(n)}>
                      <X size={14} aria-hidden />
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
                <Button variant="primary" busy={busy} disabled={picked.size === 0} onClick={() => void add()}>
                  <Plus size={14} aria-hidden />
                  {t("sharing.edit.add_picked", { count: picked.size })}
                </Button>
              </div>
            </Card>
          )}
          <ConfirmDialog
            open={removing !== null}
            onOpenChange={(open) => !open && setRemoving(null)}
            title={t("sharing.remove_title")}
            message={t("sharing.remove_confirm", { name: pkg.items[removing ?? 0]?.name ?? "" })}
            confirmLabel={t("common.delete")}
            onConfirm={remove}
          />
        </>
      )}
    </Page>
  );
}
