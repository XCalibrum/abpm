// SPDX-License-Identifier: LicenseRef-ABPM
import { FileUp, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Alert, Button, Card, InputField, Segmented, Switch, TextArea } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

const TYPES = ["string", "integer", "number", "boolean", "date", "datetime", "object"] as const;
type FieldType = (typeof TYPES)[number];
export interface SoapField {
  name: string;
  type: FieldType;
  required?: boolean;
  many?: boolean;
  fields?: SoapField[];
}
interface SoapOperation {
  name: string;
  fields: SoapField[];
}
/** Kontrakt zapisany w usłudze (`config.contract`). */
export interface SoapContractValue {
  source: "manual" | "wsdl";
  namespace: string;
  operations: SoapOperation[];
  wsdl?: string;
}
export interface SoapState {
  mode: "any" | "operations" | "wsdl";
  namespace: string;
  operations: SoapOperation[];
  wsdl: string;
}

const emptyField = (): SoapField => ({ name: "", type: "string", required: true });
const emptyOperation = (): SoapOperation => ({ name: "", fields: [emptyField()] });

export function soapState(saved?: SoapContractValue): SoapState {
  if (!saved) return { mode: "any", namespace: "", operations: [emptyOperation()], wsdl: "" };
  if (saved.source === "wsdl") return { mode: "wsdl", namespace: saved.namespace, operations: saved.operations, wsdl: saved.wsdl ?? "" };
  return { mode: "operations", namespace: saved.namespace, operations: saved.operations, wsdl: "" };
}

/** Puste wiersze (bez nazwy) nie idą na serwer. */
const named = (fields: SoapField[]): SoapField[] => fields.filter((f) => f.name.trim()).map((f) => (f.type === "object" ? { ...f, fields: named(f.fields ?? []) } : f));

export function soapConfig(state: SoapState) {
  if (state.mode === "wsdl") return { contract: { source: "wsdl", wsdl: state.wsdl } };
  if (state.mode === "any") return {};
  const operations = state.operations.filter((o) => o.name.trim()).map((o) => ({ name: o.name, fields: named(o.fields) }));
  return operations.length ? { contract: { source: "manual", namespace: state.namespace.trim(), operations } } : {};
}

/** Pola operacji; pole typu „obiekt” ma pod sobą własne pola. */
function Fields({ fields, onChange, path }: { fields: SoapField[]; onChange: (f: SoapField[]) => void; path: string }) {
  const t = useT();
  const set = (i: number, patch: Partial<SoapField>) => onChange(fields.map((f, j) => (j === i ? { ...f, ...patch } : f)));
  return (
    <div className="space-y-2">
      {fields.map((f, i) => (
        <div key={i} role="group" aria-label={`${t("trigger.soap.field")} ${path}${i + 1}`} className="space-y-2 rounded-md border border-border p-2">
          <div className="flex items-end gap-2">
            <div className="min-w-0 flex-1">
              <InputField label={t("trigger.soap.field_name")} value={f.name} onChange={(name) => set(i, { name })} />
            </div>
            <Button variant="ghost" aria-label={t("trigger.soap.remove_field")} onClick={() => onChange(fields.filter((_, j) => j !== i))}>
              <Trash2 size={14} aria-hidden />
            </Button>
          </div>
          <Segmented<FieldType> label={t("trigger.soap.type")} value={f.type} onChange={(type) => set(i, { type, ...(type === "object" && !f.fields ? { fields: [emptyField()] } : {}) })} options={TYPES.map((v) => ({ value: v, label: t(`trigger.soap.type.${v}`) }))} />
          <div className="flex flex-wrap gap-x-8 gap-y-2">
            <Switch label={t("trigger.soap.required")} checked={Boolean(f.required)} onChange={(required) => set(i, { required })} />
            <Switch label={t("trigger.soap.many")} checked={Boolean(f.many)} onChange={(many) => set(i, { many })} />
          </div>
          {f.type === "object" && (
            <div className="border-l-2 border-border pl-3">
              <Fields fields={f.fields ?? []} onChange={(nested) => set(i, { fields: nested })} path={`${path}${i + 1}.`} />
            </div>
          )}
        </div>
      ))}
      <Button variant="ghost" onClick={() => onChange([...fields, emptyField()])}>
        <Plus size={14} aria-hidden />
        {t("trigger.soap.add_field")}
      </Button>
    </div>
  );
}

/** Operacje i pola odczytane z WSDL (tylko podgląd). */
function Outline({ fields }: { fields: SoapField[] }) {
  const t = useT();
  return (
    <ul className="space-y-0.5 pl-4 text-xs">
      {fields.map((f) => (
        <li key={f.name}>
          <span className="font-mono">{f.name}</span>{" "}
          <span className="text-muted">
            {t(`trigger.soap.type.${f.type}`)}
            {f.many ? `, ${t("trigger.soap.many")}` : ""}
            {f.required ? `, ${t("trigger.soap.required")}` : ""}
          </span>
          {f.fields && <Outline fields={f.fields} />}
        </li>
      ))}
    </ul>
  );
}

/** Kontrakt odbiornika SOAP: dowolna koperta, operacje wyklikane (WSDL tworzy XBPM) albo własny plik WSDL. */
export function SoapContract({ value, onChange }: { value: SoapState; onChange: (v: SoapState) => void }) {
  const t = useT();
  const [found, setFound] = useState<SoapOperation[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const read = async (wsdl: string) => {
    setBusy(true);
    setError(null);
    setFound(null);
    try {
      setFound((await api<{ operations: SoapOperation[] }>("/trigger-services/soap-contract", { method: "POST", body: { wsdl } })).operations);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const setWsdl = (wsdl: string) => {
    setFound(null);
    setError(null);
    onChange({ ...value, wsdl });
  };
  const setOperation = (i: number, patch: Partial<SoapOperation>) => onChange({ ...value, operations: value.operations.map((o, j) => (j === i ? { ...o, ...patch } : o)) });
  const shown = found ?? (value.mode === "wsdl" && value.operations.some((o) => o.name) ? value.operations : null);

  return (
    <Card title={t("trigger.soap.contract")} collapseKey="trigger.soap.contract">
      <Segmented<SoapState["mode"]> label={t("trigger.soap.mode")} value={value.mode} onChange={(mode) => onChange({ ...value, mode, ...(mode === "operations" && value.mode === "wsdl" ? { operations: value.operations.length ? value.operations : [emptyOperation()] } : {}) })} options={(["any", "operations", "wsdl"] as const).map((m) => ({ value: m, label: t(`trigger.soap.mode.${m}`) }))} />
      {value.mode === "operations" && (
        <div className="space-y-3">
          <InputField label={t("trigger.soap.namespace")} value={value.namespace} onChange={(namespace) => onChange({ ...value, namespace })} placeholder="urn:firma:zamowienia" />
          {value.operations.map((o, i) => (
            <div key={i} role="group" aria-label={`${t("trigger.soap.operation")} ${i + 1}`} className="space-y-2 rounded-md border border-border p-3">
              <div className="flex items-end gap-2">
                <div className="min-w-0 flex-1">
                  <InputField label={t("trigger.soap.operation_name")} value={o.name} onChange={(name) => setOperation(i, { name })} placeholder="ZlozZamowienie" />
                </div>
                <Button variant="ghost" aria-label={t("trigger.soap.remove_operation")} onClick={() => onChange({ ...value, operations: value.operations.filter((_, j) => j !== i) })}>
                  <Trash2 size={14} aria-hidden />
                </Button>
              </div>
              <Fields fields={o.fields} onChange={(fields) => setOperation(i, { fields })} path="" />
            </div>
          ))}
          <Button onClick={() => onChange({ ...value, operations: [...value.operations, emptyOperation()] })}>
            <Plus size={14} aria-hidden />
            {t("trigger.soap.add_operation")}
          </Button>
        </div>
      )}
      {value.mode === "wsdl" && (
        <div className="space-y-2">
          <TextArea mono label="WSDL" value={value.wsdl} onChange={setWsdl} rows={10} placeholder="<definitions …>" />
          <div className="flex flex-wrap gap-2">
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-field px-3 py-1.5 text-sm hover:border-accent hover:text-accent">
              <FileUp size={14} aria-hidden />
              {t("trigger.soap.pick_wsdl")}
              <input
                type="file"
                accept=".wsdl,.xml,text/xml"
                className="sr-only"
                aria-label={t("trigger.soap.pick_wsdl")}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (!file) return;
                  void file.text().then((text) => {
                    setWsdl(text);
                    void read(text);
                  });
                }}
              />
            </label>
            <Button busy={busy} disabled={!value.wsdl.trim()} onClick={() => void read(value.wsdl)}>
              {t("trigger.soap.read")}
            </Button>
          </div>
          {error && <Alert>{error}</Alert>}
          {shown && (
            <ul aria-label={t("trigger.soap.found")} className="space-y-1">
              {shown.map((o) => (
                <li key={o.name} className="text-sm">
                  <span className="font-mono font-medium">{o.name}</span>
                  <Outline fields={o.fields} />
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Card>
  );
}
