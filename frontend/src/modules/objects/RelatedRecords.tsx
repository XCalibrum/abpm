// SPDX-License-Identifier: LicenseRef-ABPM
/** Listy powiązane pod rekordem: rekordy podrzędne w wybranych kolumnach, z zaznaczaniem i uruchamianiem procesów. */
import { ChevronLeft, ChevronRight, Pencil, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { Alert, Button, Card, LinkButton, RelatedList } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { displayValue } from "./ObjectsPage";
import { recordPath, RecordTable, useSelection, type RecordItem, type Refs, type TableColumn } from "./RecordTable";
import type { RelatedListDef } from "./related";
import { BulkBar } from "./RunForRecord";

const PAGE = 10;

function RelatedCard({ objectId, recordId, list }: { objectId: string; recordId: string; list: RelatedListDef }) {
  const t = useT();
  const child = list.child_object_id;
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<{ items: RecordItem[]; total: number; refs: Refs } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const selection = useSelection(`${list.id}/${recordId}`);
  useEffect(() => {
    if (list.broken) return;
    const filters = JSON.stringify({ op: "and", items: [{ field: list.field, op: "eq", value: recordId }] });
    api<{ items: RecordItem[]; total: number; refs?: Refs }>(`/objects/${child}/records?${new URLSearchParams({ limit: String(PAGE), offset: String(offset), filters })}`).then(
      (r) => setData({ items: r.items, total: r.total, refs: r.refs ?? {} }),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [child, list.broken, list.field, recordId, offset]);

  const columns: TableColumn[] = list.columns.flatMap((c) => {
    const field = list.fields.find((f) => f.key === c.field);
    if (!field) return [];
    if (!c.link) return [{ field }];
    // odwołanie prowadzi do wskazanego rekordu, pozostałe pola do rekordu z listy
    const to = (r: RecordItem) => {
      if (field.type !== "reference") return recordPath(child, r.id);
      return r.data[field.key] && field.ref_object ? recordPath(field.ref_object, String(r.data[field.key])) : null;
    };
    return [{ field, to }];
  });
  const title = list.fields.find((f) => f.type !== "file");
  const name = (r: RecordItem) => (title ? displayValue(title, r.data[title.key], data?.refs[title.key]) : "") || "…";
  const edit = `${t("obj.related.edit")}: ${list.name}`;
  const total = data?.total ?? 0;
  return (
    <Card
      title={data ? `${list.name} (${total})` : list.name}
      collapseKey={`record.related.${list.id}`}
      actions={
        <LinkButton to={`/config/objects/${objectId}/related/${list.id}`} state={{ from: recordPath(objectId, recordId) }} variant="ghost" aria-label={edit} title={edit}>
          <Pencil size={14} aria-hidden />
        </LinkButton>
      }
    >
      {list.broken && <p className="text-sm text-muted">{t("obj.related.broken")}</p>}
      {error && <Alert>{error}</Alert>}
      {data && total === 0 && <p className="text-sm text-muted">{t("record.none")}</p>}
      <BulkBar objectId={child} selected={selection.selected} onClear={selection.clear} />
      {data && data.items.length > 0 && <RecordTable label={list.name} objectId={child} columns={columns} items={data.items} refs={data.refs} name={name} selection={selection} runnable={list.run_action} />}
      {total > PAGE && (
        <nav aria-label={`${t("obj.page.label")}: ${list.name}`} className="flex items-center justify-end gap-2 text-sm">
          <span className="text-muted">{t("obj.page.range", { from: offset + 1, to: Math.min(offset + PAGE, total), total })}</span>
          <Button aria-label={t("obj.page.prev")} disabled={offset === 0} onClick={() => setOffset(offset - PAGE)}>
            <ChevronLeft size={14} aria-hidden />
          </Button>
          <Button aria-label={t("obj.page.next")} disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
            <ChevronRight size={14} aria-hidden />
          </Button>
        </nav>
      )}
    </Card>
  );
}

export function RelatedRecords({ objectId, recordId }: { objectId: string; recordId: string }) {
  const t = useT();
  const [lists, setLists] = useState<RelatedListDef[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<{ items?: RelatedListDef[] }>(`/objects/${objectId}/related-lists`).then(
      (r) => setLists(r.items ?? []),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [objectId]);
  return (
    <div className="space-y-4">
      {error && <Alert>{error}</Alert>}
      {lists.map((list) => (
        <RelatedCard key={list.id} objectId={objectId} recordId={recordId} list={list} />
      ))}
      <LinkButton to={`/config/objects/${objectId}/related/new`} state={{ from: recordPath(objectId, recordId) }} variant="ghost">
        <Plus size={14} aria-hidden />
        {t("obj.related.new")}
      </LinkButton>
    </div>
  );
}

/** Listy powiązane obiektu w edytorze: także wtedy, gdy obiekt nie ma jeszcze rekordów. */
export function RelatedListsCard({ objectId }: { objectId: string }) {
  const t = useT();
  const [lists, setLists] = useState<RelatedListDef[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<{ items?: RelatedListDef[] }>(`/objects/${objectId}/related-lists`).then(
      (r) => setLists(r.items ?? []),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [objectId]);
  return (
    <>
      {error && <Alert>{error}</Alert>}
      <RelatedList
        label={t("obj.related.title")}
        items={lists.map((v) => ({ id: v.id, name: v.name, to: `/config/objects/${objectId}/related/${v.id}`, detail: v.child_name }))}
        detailLabel={t("obj.related.source")}
        empty={t("obj.related.empty")}
        actions={
          <LinkButton to={`/config/objects/${objectId}/related/new`} variant="ghost" aria-label={t("obj.related.new")} title={t("obj.related.new")}>
            <Plus size={14} aria-hidden />
          </LinkButton>
        }
      />
    </>
  );
}
