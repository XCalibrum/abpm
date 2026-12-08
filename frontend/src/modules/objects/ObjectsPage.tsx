// SPDX-License-Identifier: LicenseRef-ABPM
import type { AuditInfo, VersionState } from "@/modules/design_system";
import { Database, ListChecks, Table2 } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { FileImportButton, FolderView, LinkButton, Tile, TileActions, TileIcon } from "@/modules/design_system";
import { useAdvancedView } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

const BASE = "/config/objects";

export const FIELD_TYPES = ["text", "textarea", "number", "date", "boolean", "choice", "multi", "reference", "file"] as const;
export type ObjectFieldType = (typeof FIELD_TYPES)[number];
export const WITH_OPTIONS: ObjectFieldType[] = ["choice", "multi"];
export const NOT_UNIQUE: ObjectFieldType[] = ["multi", "boolean", "textarea", "reference", "file"];

/** Wartość pola „Plik”: opis pliku z magazynu (bajty pod `/api/files/{id}`). */
export interface FileRef {
  id: string;
  name: string;
  content_type: string;
  size: number;
}

export function asFileRef(value: unknown): FileRef | null {
  if (!value || typeof value !== "object") return null;
  const v = value as Partial<FileRef>;
  return typeof v.id === "string" && typeof v.content_type === "string" ? (v as FileRef) : null;
}

export interface ObjectOption {
  key: string;
  label: string;
}

/** Wartość pola do pokazania: dla pól wyboru etykiety opcji zamiast zapisanych kluczy. */
export function displayValue(field: ObjectField | undefined, value: unknown, refs?: Record<string, string>): string {
  if (value === null || value === undefined) return "";
  if (field?.type === "reference") return refs?.[String(value)] ?? String(value);
  if (field?.type === "file") return asFileRef(value)?.name ?? "";
  if (typeof value === "boolean") return value ? "tak" : "nie";
  const name = (k: unknown) => field?.options.find((o) => o.key === k)?.label ?? String(k);
  return Array.isArray(value) ? value.map(name).join(", ") : field && (field.type === "choice" || field.type === "multi") ? name(value) : String(value);
}

export interface ObjectField {
  key: string;
  label: string;
  type: ObjectFieldType;
  required: boolean;
  unique: boolean;
  filterable: boolean;
  /** opcje wyboru: `key` to zapisywana wartość (z etykiety, stały), `label` do wyświetlania */
  options: ObjectOption[];
  /** pole „Odwołanie”: id obiektu, do którego rekordów się odwołuje (wartość pola = id rekordu) */
  ref_object?: string;
  /** sekcja pola w widoku obiektu i formularzu rekordu (puste = bez sekcji) */
  section?: string;
  /** wartość szyfrowana w bazie, bez filtrowania, unikalności i wyszukiwania, agent widzi [POUFNE] */
  confidential?: boolean;
}
export interface ObjectSummary extends AuditInfo, VersionState {
  id: string;
  key: string;
  name: string;
  description: string;
  folder_id?: string | null;
  version: number;
  field_count: number;
}
interface ObjectDetail extends ObjectSummary {
  fields: ObjectField[];
}

/** Lista obiektów: typy danych użytkownika, do których procesy zapisują rekordy. Ułożone w foldery. */
export function ObjectsPage() {
  const t = useT();
  const { advanced } = useAdvancedView();
  const navigate = useNavigate();
  return (
    <FolderView<ObjectSummary>
      base={BASE}
      scope="objects"
      visibility={false}
      title={t("nav.objects")}
      emptyIcon={Database}
      emptyText={t("empty.objects")}
      searchLabel={t("obj.search")}
      newItem={{ to: `${BASE}/new`, label: t("obj.new") }}
      fetchItems={() => api<{ items: ObjectSummary[] }>("/objects?limit=100").then((r) => r.items)}
      idOf={(o) => o.id}
      nameOf={(o) => o.name}
      folderOf={(o) => o.folder_id}
      metaPath={(o) => `/objects/${o.id}`}
      extraActions={({ fail }) => (
        <FileImportButton
          onLoad={(data) =>
            api<ObjectDetail>("/objects/import", { method: "POST", body: data }).then(
              (o) => navigate(`${BASE}/${o.id}`),
              (e: unknown) => fail(humanMessage(e)),
            )
          }
          onError={(key) => fail(t(key))}
        >
          {t("obj.import")}
        </FileImportButton>
      )}
      renderTile={(o, { dnd, reload, fail }) => (
        <Tile
          to={`${BASE}/${o.id}`}
          mark={<TileIcon icon={Database} of={{ kind: "object", id: o.id }} />}
          title={o.name}
          subtitle={advanced ? o.key : undefined}
          dnd={dnd}
          audit={o}
          action={
            <TileActions
              editTo={`${BASE}/${o.id}`}
              name={o.name}
              deletePath={`/objects/${o.id}`}
              deleteTitle={t("obj.delete_title")}
              deleteMessage={t("obj.delete_confirm", { name: o.name })}
              onDeleted={reload}
              onError={fail}
              extra={
                <LinkButton to={`${BASE}/${o.id}/data`} variant="ghost" className="h-7 w-7 p-0" aria-label={`${t("obj.data")}: ${o.name}`} title={`${t("obj.data")}: ${o.name}`}>
                  <Table2 size={14} aria-hidden />
                </LinkButton>
              }
            />
          }
          meta={[
            <>
              <ListChecks size={12} aria-hidden />
              {t("obj.field_count", { count: o.field_count })}
            </>,
            o.published_version === null ? t("version.tile.unpublished") : `v${o.published_version}${o.has_unpublished_changes ? ` · ${t("version.tile.draft")}` : ""}`,
          ]}
        />
      )}
    />
  );
}

export { ObjectFormPage } from "./ObjectEditor";
