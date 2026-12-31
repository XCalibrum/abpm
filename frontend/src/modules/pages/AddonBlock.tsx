// SPDX-License-Identifier: LicenseRef-ABPM
/** Klocek dodatku na stronie (np. „Rozmowa z agentem” z Talkera): rysuje go `web/public.js` dodatku. */
import { Puzzle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { loadPublic } from "@/modules/addons/publicLoader";
import { Alert, Button, ChoiceList, PickerDialog, ProgressIndicator, type PickerSource } from "@/modules/design_system";
import { api, apiUrl, humanMessage } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";
import { Labeled } from "./ChartSettings";
import { usePageApi } from "./pageApi";
import type { Component } from "./pagesApi";

/** Klocek z palety: nazwa i podpowiedź w językach dodatku. */
export interface AddonBlockInfo {
  addon_id: string;
  block: string;
  label: Record<string, string>;
  hint: Record<string, string>;
}

export const inLocale = (texts: Record<string, string>, locale: string) => texts[locale] ?? texts.en ?? texts.pl ?? "";

/** Klocki zainstalowanych dodatków. Bez dodatków albo po błędzie paleta jest po prostu krótsza. */
export function useAddonBlocks(): AddonBlockInfo[] {
  const [blocks, setBlocks] = useState<AddonBlockInfo[]>([]);
  useEffect(() => {
    api<AddonBlockInfo[]>("/pages/addon-blocks").then(
      (found) => setBlocks(Array.isArray(found) ? found : []),
      () => setBlocks([]),
    );
  }, []);
  return blocks;
}

export function PageAddon({ pageId, c }: { pageId: string; c: Component }) {
  const t = useT();
  const locale = useLocale();
  const pages = usePageApi();
  const box = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<{ loading: boolean; error: string | null }>({ loading: true, error: null });
  const path = `${pages.base(pageId)}/components/${c.id}/block`;

  useEffect(() => {
    let current = true;
    let cleanup: (() => void) | void;
    // osobny element na każde uruchomienie, żeby poprzednie nie pisało po nowym
    const host = document.createElement("div");
    box.current?.replaceChildren(host);
    setState({ loading: true, error: null });
    const open = async () => {
      const found = await api<{ addon_id: string; token: string }>(path);
      if (!current) return;
      const base = apiUrl(`/public-x/${encodeURIComponent(found.addon_id)}`);
      const addon = await loadPublic(`${base}/public.js`);
      if (!current) return;
      const done = await addon.mount(host, { api: `${base}/${encodeURIComponent(found.token)}`, token: found.token, locale, embedded: true, session: `${pageId}.${c.id}` });
      if (!current) return done?.();
      cleanup = done;
      setState({ loading: false, error: null });
    };
    open().catch((e: unknown) => current && setState({ loading: false, error: humanMessage(e) }));
    return () => {
      current = false;
      cleanup?.();
      host.remove();
    };
  }, [path, pageId, c.id, locale]);

  return (
    <div>
      {state.error && <Alert>{state.error}</Alert>}
      <ProgressIndicator active={state.loading} step={t("pages.loading")} />
      <div ref={box} />
    </div>
  );
}

interface Item {
  id: string;
  name: string;
}

/** Wybór elementu dodatku, który pokaże klocek, w oknie z szukaniem i stronami. */
export function AddonSettings({ c, label, onChange }: { c: Component; label: string; onChange: (patch: Partial<Component>) => void }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const path = `/pages/addon-blocks/${c.addon_id}/${c.block}/choices`;
  const value = c.item_id ?? "";
  useEffect(() => {
    let current = true;
    setName("");
    if (value)
      api<{ items: Item[] }>(`${path}?ids=${encodeURIComponent(value)}`).then(
        (r) => current && setName(r.items[0]?.name ?? t("pages.c.addon_hidden")),
        (e: unknown) => current && setName(humanMessage(e)),
      );
    return () => {
      current = false;
    };
  }, [path, value, t]);
  const source: PickerSource<Item> = { path, toItem: (x) => ({ id: x.id, label: x.name }) };
  return (
    <Labeled label={label}>
      <Button aria-label={`${t("choice.choose")}: ${label}`} onClick={() => setOpen(true)} className="h-auto max-w-full justify-start text-left">
        <Puzzle size={14} aria-hidden className="shrink-0" />
        <span className="min-w-0 whitespace-normal break-words">{value ? name || "…" : t("pages.c.addon_pick")}</span>
      </Button>
      <PickerDialog
        open={open}
        onOpenChange={setOpen}
        title={label}
        source={source}
        render={(rows) => (
          <ChoiceList
            label={label}
            value={value}
            choices={rows.map((x) => ({ value: x.id, label: x.name }))}
            onChange={(item_id) => {
              onChange({ item_id });
              setOpen(false);
            }}
          />
        )}
      />
    </Labeled>
  );
}
