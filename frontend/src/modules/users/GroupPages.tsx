// SPDX-License-Identifier: LicenseRef-ABPM
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { Pencil, Trash2, UsersRound } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Button, ConfirmDialog, EmptyState, FilterBar, FormPage, PERSON_SOURCE, PickerField, Tile, TileGrid, TileIcon, TextField, useClientList } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useAssistantList, type ListParam } from "@/shared/assistantList";
import { useT } from "@/shared/i18n";
import { useFilterState } from "@/shared/filterState";

export const GROUPS_BASE = "/config/users/groups";
const BASE = GROUPS_BASE;
const LIST = "/config/users?tab=groups";

interface GroupItem {
  id: string;
  name: string;
  description: string;
  member_count: number;
  members?: { id: string; username: string; display_name: string }[];
}

/** Zakładka „Grupy”: kafelki z szukaniem; grupa otwiera się w podwidoku z członkami. */
export function GroupsTab({ tab }: { tab: ListParam }) {
  const t = useT();
  const [items, setItems] = useState<GroupItem[] | null>(null);
  const [query, setQuery] = useFilterState("groups.query", "");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    api<{ items: GroupItem[] }>(`/groups?limit=100${query.trim() ? `&q=${encodeURIComponent(query.trim())}` : ""}`, { signal: ctrl.signal }).then(
      (r) => setItems(r.items),
      (e: unknown) => (e as Error).name !== "AbortError" && setError(humanMessage(e)),
    );
    return () => ctrl.abort();
  }, [query]);

  const list = useClientList({ key: "groups", items: items ?? [], nameOf: (g) => g.name, query, onQuery: setQuery });
  useAssistantList({ params: [tab, ...list.params], total: list.total, items: list.shown.map((g) => ({ id: g.id, name: g.name })), open: `${GROUPS_BASE}/{id}`, ready: items !== null });
  return (
    <>
      {error && <Alert>{error}</Alert>}
      <FilterBar viewToggle extra={list.views} search={query} onSearch={setQuery} searchLabel={t("group.search")} label={t("filters.title")} active={[]} />
      {list.bar}
      {items && items.length === 0 && <EmptyState icon={UsersRound} text={t("empty.groups")} />}
      {items && items.length > 0 && (
        <TileGrid label={t("nav.groups")}>
          {list.shown.map((g) => (
            <Tile key={g.id} to={`${BASE}/${g.id}`} main={{ text: t("common.edit"), name: g.name, icon: Pencil, to: `${BASE}/${g.id}` }} mark={<TileIcon icon={UsersRound} />} title={g.name} subtitle={g.description || undefined} meta={[t("group.members_count", { count: g.member_count })]} />
          ))}
        </TileGrid>
      )}
      {list.pager}
    </>
  );
}

/** Nowa grupa albo edycja istniejącej (`/config/users/groups/new`, `/config/users/groups/:groupId`). */
export function GroupPage() {
  const t = useT();
  const navigate = useNavigate();
  const { groupId } = useParams();
  const creating = !groupId || groupId === "new";
  const [loaded, setLoaded] = useState(creating);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [members, setMembers] = useState<string[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    if (creating) return;
    api<GroupItem>(`/groups/${groupId}`).then(
      (g) => {
        setName(g.name);
        setDescription(g.description);
        setMembers((g.members ?? []).map((m) => m.id));
        setLoaded(true);
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [creating, groupId]);

  const submit = async () => {
    setBusy(true);
    setErrors([]);
    try {
      const body = { name: name.trim(), description: description.trim(), user_ids: members };
      await api(creating ? "/groups" : `/groups/${groupId}`, { method: creating ? "POST" : "PATCH", body });
      navigate(LIST, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    try {
      await api(`/groups/${groupId}`, { method: "DELETE" });
      navigate(LIST, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };

  useAssistantForm(loaded ? { fields: [textField("name", t("group.name"), name, setName, { required: true }), textField("description", t("group.description"), description, setDescription)] } : null);
  if (!loaded) return errors.length ? <Alert>{errors[0]}</Alert> : null;
  return (
    <>
      <FormPage
        title={creating ? t("group.new") : name}
        crumbs={[{ label: t("nav.groups"), to: LIST }]}
        cancelTo={LIST}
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
        <TextField label={t("group.name")} value={name} onCommit={setName} />
        <TextField label={t("group.description")} value={description} onCommit={setDescription} rows={2} />
        <PickerField label={t("group.members")} source={PERSON_SOURCE} value={members} onChange={setMembers} empty={<p className="text-sm text-muted">{t("empty.people")}</p>} addLabel={t("group.add_members")} modalOnly />
      </FormPage>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("group.delete_title")} message={t("group.delete_confirm", { name })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
