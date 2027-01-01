// SPDX-License-Identifier: LicenseRef-ABPM
import type { FileRef } from "@/modules/forms";
import type { AuditInfo, VersionState } from "@/modules/design_system";
import { Database, ListChecks, Plug, Table2 } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { FileImportButton, FolderView, LinkButton, Tile, TileActions, TileIcon } from "@/modules/design_system";
import { useConnectors } from "@/modules/services/connectors";
import { useAdvancedView } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { LocalizedText } from "@/shared/LocalizedText";
import { useT } from "@/shared/i18n";
import type { External } from "./external";
import { ExternalBadge } from "./ExternalBadge";

const BASE = "/config/objects";

export const FIELD_TYPES = ["text", "textarea", "number", "date", "boolean", "choice", "multi", "reference", "file"] as const;
export type ObjectFieldType = (typeof FIELD_TYPES)[number];
export const WITH_OPTIONS: ObjectFieldType[] = ["choice", "multi"];
export const NOT_UNIQUE: ObjectFieldType[] = ["multi", "boolean", "textarea", "reference", "file"];

export type { FileRef };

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
  /** pole daty: sama data (domyślnie), data z godziną albo godzina */
  date_format?: "date" | "datetime" | "time";
  required: boolean;
  unique: boolean;
  filterable: boolean;
  /** opcje wyboru: `key` to zapisywana wartość (z etykiety, stały), `label` do wyświetlania */
  options: ObjectOption[];
  /** pole „Odwołanie”: id obiektu, do którego rekordów się odwołuje (wartość pola = id rekordu) */
  ref_object?: string;
  /** obiekt zewnętrzny: kolumna źródła (puste = jak klucz pola) */
  column?: string;
  /** sekcja pola w widoku obiektu i formularzu rekordu (puste = bez sekcji) */
  section?: string;
  /** wartość szyfrowana w bazie, bez filtrowania, unikalności i wyszukiwania, agent widzi [POUFNE] */
  confidential?: boolean;
  /** pole wyboru: przejścia wartości (zmiana tylko po strzałce) */
  transitions?: Transitions | null;
  /** lista zależna: klucz pola sterującego i `{wartość sterująca: dozwolone wartości}` */
  controlled_by?: string;
  dependency?: Record<string, string[]>;
  /** systemowe pole „Typ obiektu”: opcje to typy, `type_values` zawęża inne listy */
  record_type?: boolean;
  /** tylko wymagane pole typu: typ nowego rekordu */
  default_type?: string;
  type_values?: Record<string, Record<string, string[]>>;
}
export interface Transitions {
  edges: { source: string; target: string }[];
  /** wartości, od których można zacząć (puste = dowolna) */
  start: string[];
  positions: Record<string, { x: number; y: number }>;
}
export interface ObjectSummary extends AuditInfo, VersionState {
  id: string;
  key: string;
  name: string;
  description: string;
  folder_id?: string | null;
  version: number;
  field_count: number;
  owner_id?: string;
  visibility?: "private" | "public";
  /** definicję i udostępnienie zmienia właściciel albo administrator */
  editable?: boolean;
  /** rekordy leżą w systemie usługi, a nie w XBPM */
  external?: External | null;
}
interface ObjectDetail extends ObjectSummary {
  fields: ObjectField[];
}

/** Lista obiektów: typy danych użytkownika, do których procesy zapisują rekordy. Ułożone w foldery. */
export function ObjectsPage() {
  const t = useT();
  const { advanced } = useAdvancedView();
  const navigate = useNavigate();
  const connectors = useConnectors();
  return (
    <FolderView<ObjectSummary>
      base={BASE}
      scope="objects"
      title={t("nav.objects")}
      emptyIcon={Database}
      emptyText={t("empty.objects")}
      searchLabel={t("obj.search")}
      kinds={{ of: (o) => (o.external ? "external" : "internal"), options: (["internal", "external"] as const).map((k) => ({ value: k, label: t(`obj.kind.${k}`) })) }}
      newItem={{ to: `${BASE}/new`, label: t("obj.new") }}
      fetchItems={() => api<{ items: ObjectSummary[] }>("/objects?limit=100").then((r) => r.items)}
      idOf={(o) => o.id}
      nameOf={(o) => o.name}
      folderOf={(o) => o.folder_id}
      metaPath={(o) => `/objects/${o.id}`}
      extraActions={({ fail, withFolder }) => (
        <>
        {!!connectors?.length && (
          <LinkButton to={withFolder(`${BASE}/new-external`)}>
            <Plug size={14} aria-hidden />
            {t("obj.ext.new")}
          </LinkButton>
        )}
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
        </>
      )}
      renderTile={(o, { dnd, reload, fail }) => (
        <Tile
          to={`${BASE}/${o.id}`}
          mark={<TileIcon icon={Database} of={{ kind: "object", id: o.id }} />}
          title={<LocalizedText refKey={`object:${o.id}:name`} fallback={o.name} />}
          subtitle={advanced ? o.key : undefined}
          dnd={dnd}
          audit={o}
          version={o}
          main={{ text: t("obj.data"), name: o.name, icon: Table2, to: `${BASE}/${o.id}/data` }}
          action={
            <TileActions
              editTo={`${BASE}/${o.id}`}
              name={o.name}
              deletePath={`/objects/${o.id}`}
              deleteTitle={t("obj.delete_title")}
              deleteMessage={t("obj.delete_confirm", { name: o.name })}
              onDeleted={reload}
              onError={fail}
              readOnly={o.editable === false}
              sharing={o.editable === false ? undefined : { visibility: o.visibility, path: `/objects/${o.id}`, onChanged: reload }}
            />
          }
          meta={[
            ...(o.external ? [<ExternalBadge key="external" />] : []),
            <>
              <ListChecks size={12} aria-hidden />
              {t("obj.field_count", { count: o.field_count })}
            </>,
          ]}
        />
      )}
    />
  );
}

export { ObjectFormPage } from "./ObjectEditor";
