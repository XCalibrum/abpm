// SPDX-License-Identifier: LicenseRef-ABPM
import { Plus, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, FormPage, InputField, Pagination, PickerDialog, ProgressIndicator, Segmented, TextArea, TextField, toggleRows, usePageSize } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { useLocale, useT } from "@/shared/i18n";
import { EMPTY_SOURCE, GuestSource, type Source } from "./GuestSource";
import { BASE, CATALOG, personSource, type Group, type Person, type UsedBy } from "./guestsApi";
import { UsedByList } from "./UsedBy";

const LIST = `${BASE}?tab=groups`;

interface GroupView extends Group {
  source: Source;
  used_by: UsedBy[];
}

/** Osoby grupy: mogą ich być tysiące, więc strony i szukanie po stronie serwera, a dodawanie w oknie. */
function Members({ groupId }: { groupId: string }) {
  const t = useT();
  const locale = useLocale();
  const [data, setData] = useState<{ items: Person[]; total: number } | null>(null);
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize();
  const [picking, setPicking] = useState(false);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [text, setText] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const url = `${CATALOG}/groups/${groupId}/members`;
  const outside = useMemo(() => personSource(`${CATALOG}/people?not_in=${groupId}`, false), [groupId]);

  const load = useCallback(
    () => api<{ items: Person[]; total: number }>(`${url}?q=${encodeURIComponent(q)}&limit=${size}&offset=${(page - 1) * size}`).then(setData, (e: unknown) => setError(humanMessage(e))),
    [url, q, size, page],
  );
  useEffect(() => void load(), [load]);

  const act = async (work: () => Promise<unknown>) => {
    setError(null);
    setBusy(true);
    try {
      await work();
      await load();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const toggle = (id: string, on: boolean) => {
    setPicked((now) => {
      const next = new Set(now);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });
    void act(() => (on ? api(url, { method: "POST", body: { ids: [id] } }) : api(`${url}/${id}`, { method: "DELETE" })));
  };
  const paste = () =>
    act(async () => {
      setNotice("");
      const result = await api<{ added: number; existing: number; invalid: string[] }>(`${CATALOG}/people/import`, { method: "POST", body: { text, language: locale, group_id: groupId } });
      setText(result.invalid.join("\n"));
      setNotice(t("guests.added", { added: result.added, existing: result.existing, invalid: result.invalid.length }));
    });

  return (
    <>
      <Card
        title={t("guests.members")}
        collapseKey="guests.members"
        actions={
          <Button
            onClick={() => {
              setPicked(new Set());
              setPicking(true);
            }}
          >
            <Plus size={14} aria-hidden />
            {t("guests.people.pick")}
          </Button>
        }
      >
        {error && <Alert>{error}</Alert>}
        <InputField
          label={t("guests.people.search")}
          value={q}
          onChange={(value) => {
            setQ(value);
            setPage(1);
          }}
        />
        {!data ? (
          <ProgressIndicator active step={t("common.loading")} />
        ) : data.items.length === 0 ? (
          <p className="text-sm text-muted">{t("guests.members.none")}</p>
        ) : (
          <ul aria-label={t("guests.members")} className="divide-y divide-border">
            {data.items.map((p) => (
              <li key={p.id} className="flex items-center gap-2 py-1.5 text-sm">
                <span className="min-w-0 flex-1 break-words">{p.name ? `${p.name} (${p.email})` : p.email}</span>
                <Button variant="ghost" aria-label={t("guests.members.remove", { email: p.email })} title={t("guests.members.remove", { email: p.email })} disabled={busy} onClick={() => void act(() => api(`${url}/${p.id}`, { method: "DELETE" }))}>
                  <X size={14} aria-hidden />
                </Button>
              </li>
            ))}
          </ul>
        )}
        <Pagination page={page} size={size} total={data?.total ?? 0} onPage={setPage} onSize={setSize} />
      </Card>
      <Card title={t("guests.paste")} collapseKey="guests.paste">
        <TextArea mono label={t("guests.addresses")} value={text} onChange={setText} rows={3} placeholder={"anna@firma.pl\nJan Kowalski <jan@firma.pl>"} />
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="primary" onClick={() => void paste()} disabled={!text.trim() || busy}>
            {t("guests.add_do")}
          </Button>
          {notice && (
            <span role="status" className="text-sm text-muted">
              {notice}
            </span>
          )}
        </div>
      </Card>
      <PickerDialog open={picking} onOpenChange={setPicking} title={t("guests.people.pick")} source={outside} render={toggleRows(outside, picked, {}, toggle)} />
    </>
  );
}

/** Nowa grupa albo edycja (`/config/guests/groups/:groupId`): wskazane osoby albo rekordy obiektu. */
export function GuestGroupPage() {
  const t = useT();
  const navigate = useNavigate();
  const { groupId } = useParams();
  const creating = !groupId || groupId === "new";
  const [group, setGroup] = useState<GroupView | null>(creating ? { id: "", name: "", description: "", kind: "list", count: 0, source: EMPTY_SOURCE, used_by: [] } : null);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const url = `${CATALOG}/groups/${groupId}`;

  const load = useCallback(() => api<GroupView>(url).then(setGroup, (e: unknown) => setErrors([humanMessage(e)])), [url]);
  useEffect(() => {
    if (!creating) void load();
  }, [creating, load]);

  const set = (key: "name" | "description") => (value: string) => setGroup((g) => g && { ...g, [key]: value });
  useAssistantForm(group ? { saves: !creating, fields: [textField("name", t("guests.group.name"), group.name, set("name"), { required: true }), textField("description", t("guests.group.description"), group.description, set("description"))] } : null);
  if (!group) return errors.length ? <Alert>{errors[0]}</Alert> : null;

  const body = { name: group.name.trim(), description: group.description.trim(), kind: group.kind, ...(group.kind === "records" ? { source: group.source } : {}) };
  const submit = async () => {
    setBusy(true);
    setErrors([]);
    try {
      const saved = await api<{ id: string }>(creating ? `${CATALOG}/groups` : url, { method: creating ? "POST" : "PUT", body });
      // nowa grupa z listą zostaje otwarta, żeby dodać do niej osoby
      if (creating) navigate(group.kind === "list" ? `${BASE}/groups/${saved.id}` : LIST, { replace: true });
      return true;
    } catch (e) {
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const remove = async () => {
    try {
      await api(url, { method: "DELETE" });
      navigate(LIST, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };

  return (
    <>
      <FormPage
        title={creating ? t("guests.groups.new") : group.name}
        crumbs={[{ label: t("guests.title"), to: LIST }]}
        cancelTo={LIST}
        audit={group}
        below={
          <>
            {!creating && group.kind === "list" && <Members groupId={group.id} />}
            {!creating && <UsedByList items={group.used_by} id={group.id} field="groups" onChanged={() => void load()} onError={(e) => setErrors([humanMessage(e)])} />}
          </>
        }
        autoSave={creating ? undefined : group.id === groupId ? body : null}
        submitLabel={creating ? t("agent.create") : undefined}
        onSubmit={submit}
        busy={busy}
        errors={errors}
        extraActions={
          creating ? undefined : (
            <Button variant="ghost" onClick={() => setDeleting(true)}>
              <Trash2 size={14} aria-hidden />
              {t("common.delete")}
            </Button>
          )
        }
      >
        <TextField label={t("guests.group.name")} value={group.name} onCommit={set("name")} />
        <TextField label={t("guests.group.description")} value={group.description} onCommit={set("description")} rows={2} />
        {creating && <Segmented<Group["kind"]> label={t("guests.group.kind")} value={group.kind} onChange={(kind) => setGroup({ ...group, kind })} options={(["list", "records"] as const).map((v) => ({ value: v, label: t(`guests.group.${v}`) }))} />}
        {group.kind === "records" && <GuestSource value={group.source} onChange={(source) => setGroup({ ...group, source })} />}
      </FormPage>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("guests.groups.delete_title")} message={t("guests.groups.delete_confirm", { name: group.name })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
