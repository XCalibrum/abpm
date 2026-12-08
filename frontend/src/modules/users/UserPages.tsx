// SPDX-License-Identifier: LicenseRef-ABPM
import { KeyRound, LockOpen, UserRound } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { Alert, Button, Card, FormPage, InputField, Page, Segmented, Switch, TextField, ToggleList, IconField, TileIcon } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { BASE, ROLES, type PermissionGroup, type RoleName, type UserItem } from "./usersApi";

/** Nowe konto: login, nazwa i szablon roli. Hasło tymczasowe pokazuje strona konta zaraz po utworzeniu. */
export function UserCreatePage() {
  const t = useT();
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState<RoleName>("executor");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await api<UserItem & { temporary_password?: string }>("/users", { method: "POST", body: { username: username.trim(), display_name: displayName.trim(), roles: [role] } });
      navigate(`${BASE}/${created.id}`, { replace: true, state: { temp: created.temporary_password } });
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormPage title={t("user.new")} crumbs={[{ label: t("nav.users"), to: BASE }]} cancelTo={BASE} onSubmit={submit} busy={busy} errors={error ? [error] : []}>
      <InputField label={t("auth.username")} value={username} onChange={setUsername} required />
      <InputField label={t("user.display_name")} value={displayName} onChange={setDisplayName} />
      <Segmented label={t("user.role_template")} value={role} onChange={setRole} options={ROLES.map((r) => ({ value: r, label: t(`role.${r}`) }))} />
    </FormPage>
  );
}

/** Konto użytkownika: dane, status, szablon roli i przełączniki pojedynczych uprawnień (zapis od razu). */
export function UserPage() {
  const t = useT();
  const { userId = "" } = useParams();
  const location = useLocation();
  const { user: me } = useCurrentUser();
  const [user, setUser] = useState<UserItem | null>(null);
  const [groups, setGroups] = useState<PermissionGroup[]>([]);
  const [temp, setTemp] = useState<string | null>((location.state as { temp?: string } | null)?.temp ?? null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<UserItem>(`/users/${userId}`).then(setUser, (e: unknown) => setError(humanMessage(e)));
    api<{ groups: PermissionGroup[] }>("/permissions").then((r) => setGroups(r.groups), () => setGroups([]));
  }, [userId]);

  const patch = useCallback(
    async (body: Record<string, unknown>) => {
      setError(null);
      try {
        setUser(await api<UserItem>(`/users/${userId}`, { method: "PATCH", body }));
      } catch (e) {
        setError(humanMessage(e));
      }
    },
    [userId],
  );

  const reset = async () => {
    setError(null);
    try {
      setTemp((await api<{ temporary_password: string }>(`/users/${userId}/reset-password`, { method: "POST" })).temporary_password);
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  const unlock = async () => {
    await api(`/users/${userId}/unlock`, { method: "POST" }).catch((e: unknown) => setError(humanMessage(e)));
    setUser((u) => (u ? { ...u, locked: false } : u));
  };

  if (!user) return <Page title="" crumbs={[{ label: t("nav.users"), to: BASE }]}>{error ? <Alert>{error}</Alert> : null}</Page>;
  const isAdmin = user.roles.includes("administrator");
  const self = me?.id === user.id;

  return (
    <Page
      title={user.display_name}
      crumbs={[{ label: t("nav.users"), to: BASE }]}
      actions={
        <>
          {user.locked && (
            <Button onClick={() => void unlock()}>
              <LockOpen size={14} aria-hidden />
              {t("user.unlock")}
            </Button>
          )}
          {!self && user.source !== "domain" && (
            <Button onClick={() => void reset()}>
              <KeyRound size={14} aria-hidden />
              {t("user.reset_password")}
            </Button>
          )}
        </>
      }
    >
      {error && <Alert>{error}</Alert>}
      {temp && (
        <Alert>
          {t("user.temp_password")} <code className="select-all font-mono" data-testid="temp-password">{temp}</code>
        </Alert>
      )}
      <Card title={t("user.account")}>
        {user.source === "domain" && <p className="text-xs text-muted">{t("user.domain_account", { domain: user.domain ?? "" })}</p>}
        <TextField label={t("user.display_name")} value={user.display_name} onCommit={(v) => void patch({ display_name: v })} />
        <IconField owner={{ kind: "user", id: user.id }} fallback={<TileIcon icon={UserRound} />} />
        <Switch label={t("user.active")} checked={user.is_active} disabled={self} onChange={(on) => void patch({ is_active: on })} />
      </Card>
      <Card title={t("user.role_template")}>
        <p className="text-xs text-muted">{t("user.role_hint")}</p>
        <Segmented label={t("user.role_template")} value={(user.roles[0] ?? "executor") as RoleName} onChange={(r) => void patch({ roles: [r] })} options={ROLES.map((r) => ({ value: r, label: t(`role.${r}`) }))} />
      </Card>
      <Card title={t("user.permissions")}>
        {isAdmin && <p className="text-xs text-muted">{t("user.admin_all")}</p>}
        {groups.map((g) => (
          <section key={g.group} aria-label={t(`perm.group.${g.group}`)} className="space-y-1">
            <h3 className="text-xs font-medium text-muted">{t(`perm.group.${g.group}`)}</h3>
            <ToggleList
              label={t(`perm.group.${g.group}`)}
              items={g.permissions.map((p) => ({ key: p, label: t(`perm.${p}`), checked: isAdmin || user.permissions.includes(p), disabled: isAdmin }))}
              onToggle={(p, on) => void patch({ permissions: on ? [...user.permissions, p] : user.permissions.filter((x) => x !== p) })}
            />
          </section>
        ))}
      </Card>
    </Page>
  );
}

/** Zmiana własnego hasła (podwidok z menu użytkownika). */
export function PasswordPage() {
  const t = useT();
  const navigate = useNavigate();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api("/auth/password", { method: "POST", body: { current_password: current, new_password: next } });
      navigate("/", { replace: true });
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormPage title={t("user.change_password")} crumbs={[{ label: t("app.name"), to: "/" }]} cancelTo="/" onSubmit={submit} busy={busy} errors={error ? [error] : []}>
      <InputField label={t("user.current_password")} value={current} onChange={setCurrent} type="password" autoComplete="current-password" required />
      <InputField label={t("user.new_password")} value={next} onChange={setNext} type="password" autoComplete="new-password" required />
    </FormPage>
  );
}
