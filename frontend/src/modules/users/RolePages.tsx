// SPDX-License-Identifier: LicenseRef-ABPM
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { Pencil, RotateCcw, ShieldCheck, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, EmptyState, FilterBar, FormPage, InputField, Page, TextField, Tile, TileGrid, TileIcon, useClientList } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useAssistantList, type ListParam } from "@/shared/assistantList";
import { useT } from "@/shared/i18n";
import { PermissionToggles } from "./PermissionToggles";
import { useRoleName } from "./roles";
import { BASE, type PermissionGroup, type RoleItem } from "./usersApi";
import { useFilterState } from "@/shared/filterState";

export const ROLES_BASE = `${BASE}/roles`;
const LIST = `${BASE}?tab=roles`;

function usePermissionGroups() {
  const [groups, setGroups] = useState<PermissionGroup[]>([]);
  useEffect(() => {
    api<{ groups: PermissionGroup[] }>("/permissions").then((r) => setGroups(r.groups), () => setGroups([]));
  }, []);
  return groups;
}

export function RolesTab({ tab }: { tab: ListParam }) {
  const t = useT();
  const roleName = useRoleName();
  const [items, setItems] = useState<RoleItem[] | null>(null);
  const [query, setQuery] = useFilterState("roles.query", "");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<{ items: RoleItem[] }>("/roles").then((r) => setItems(r.items), (e: unknown) => setError(humanMessage(e)));
  }, []);

  const needle = query.trim().toLowerCase();
  const found = (items ?? []).filter((r) => roleName(r.role, r.name).toLowerCase().includes(needle));
  const list = useClientList({ key: "roles", items: found, nameOf: (r) => roleName(r.role, r.name), query, onQuery: setQuery });
  useAssistantList({ params: [tab, ...list.params], total: list.total, items: list.shown.map((r) => ({ id: r.role, name: roleName(r.role, r.name) })), open: `${ROLES_BASE}/{id}`, ready: items !== null });
  return (
    <>
      {error && <Alert>{error}</Alert>}
      <FilterBar viewToggle extra={list.views} search={query} onSearch={setQuery} searchLabel={t("picker.search")} label={t("filters.title")} active={[]} />
      {list.bar}
      {items && found.length === 0 && <EmptyState icon={ShieldCheck} text={t("picker.no_results")} />}
      {found.length > 0 && (
        <TileGrid label={t("nav.roles")}>
          {list.shown.map((r) => (
            <Tile
              key={r.role}
              to={`${ROLES_BASE}/${r.role}`} main={{ text: t("common.edit"), name: roleName(r.role, r.name), icon: Pencil, to: `${ROLES_BASE}/${r.role}` }}
              mark={<TileIcon icon={ShieldCheck} />}
              title={roleName(r.role, r.name)}
              subtitle={r.description}
              meta={[r.permissions.includes("*") ? t("role.all_permissions") : t("role.permissions_count", { count: r.permissions.length }), t("role.users_count", { count: r.users })]}
            />
          ))}
        </TileGrid>
      )}
      {list.pager}
    </>
  );
}

export function RoleCreatePage() {
  const t = useT();
  const navigate = useNavigate();
  const groups = usePermissionGroups();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [permissions, setPermissions] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api("/roles", { method: "POST", body: { name: name.trim(), description: description.trim(), permissions } });
      navigate(LIST, { replace: true });
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  // uprawnienia roli zaznacza człowiek
  useAssistantForm({ fields: [textField("name", t("role.name"), name, setName, { required: true }), textField("description", t("role.description"), description, setDescription)] });
  return (
    <FormPage title={t("role.new")} submitLabel={t("agent.create")} crumbs={[{ label: t("nav.roles"), to: LIST }]} cancelTo={LIST} onSubmit={submit} busy={busy} errors={error ? [error] : []}>
      <InputField label={t("role.name")} value={name} onChange={setName} required />
      <InputField label={t("role.description")} value={description} onChange={setDescription} />
      <PermissionToggles groups={groups} value={permissions} onChange={setPermissions} />
    </FormPage>
  );
}

/** Rola: nazwa, opis i uprawnienia (zapis od razu). Administrator tylko do podglądu. */
export function RolePage() {
  const t = useT();
  const { roleKey = "" } = useParams();
  const navigate = useNavigate();
  const roleName = useRoleName();
  const groups = usePermissionGroups();
  const [role, setRole] = useState<RoleItem | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);

  useEffect(() => {
    api<RoleItem>(`/roles/${roleKey}`).then(setRole, (e: unknown) => setError(humanMessage(e)));
  }, [roleKey]);

  const patch = async (body: Record<string, unknown>) => {
    setError(null);
    try {
      setRole(await api<RoleItem>(`/roles/${roleKey}`, { method: "PATCH", body }));
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  const remove = async () => {
    setConfirm(false);
    setError(null);
    try {
      await api(`/roles/${roleKey}`, { method: "DELETE" });
      navigate(LIST, { replace: true });
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  useAssistantForm(
    role && role.role !== "administrator"
      ? { saves: true, fields: [textField("name", t("role.name"), roleName(role.role, role.name), (v) => void patch({ name: v })), textField("description", t("role.description"), role.description, (v) => void patch({ description: v }))] }
      : null,
  );
  if (!role) return <Page title="" crumbs={[{ label: t("nav.roles"), to: LIST }]}>{error ? <Alert>{error}</Alert> : null}</Page>;

  return (
    <Page
      title={roleName(role.role, role.name)}
      crumbs={[{ label: t("nav.roles"), to: LIST }]}
      actions={
        <>
          {role.changed && (
            <Button onClick={() => void patch({ reset: true })}>
              <RotateCcw size={14} aria-hidden />
              {t("role.reset")}
            </Button>
          )}
          {role.deletable && (
            <Button onClick={() => setConfirm(true)}>
              <Trash2 size={14} aria-hidden />
              {t("role.delete")}
            </Button>
          )}
        </>
      }
    >
      {error && <Alert>{error}</Alert>}
      {!role.locked && (
        <Card title={t("role.name")}>
          <TextField label={t("role.name")} value={roleName(role.role, role.name)} onCommit={(v) => v !== roleName(role.role, role.name) && void patch({ name: v })} />
          <TextField label={t("role.description")} value={role.description} onCommit={(v) => void patch({ description: v })} />
        </Card>
      )}
      <Card title={t("user.permissions")}>
        <p className="text-xs text-muted">{t(role.locked ? "role.admin_locked" : "role.changed_hint")}</p>
        <PermissionToggles groups={groups} value={role.permissions} locked={role.locked} onChange={(permissions) => void patch({ permissions })} />
      </Card>
      <ConfirmDialog open={confirm} onOpenChange={setConfirm} title={t("role.delete")} message={t("role.delete_confirm", { count: role.users })} confirmLabel={t("role.delete")} onConfirm={remove} />
    </Page>
  );
}
