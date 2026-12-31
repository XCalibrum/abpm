// SPDX-License-Identifier: LicenseRef-ABPM
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { ConnectedAppsCard } from "@/modules/ext_apps";
import { AccessSummary } from "@/modules/sharing/AccessSummary";
import { KeyRound, Lock, LockOpen, Mail, UserRound } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, FormPage, InputField, LinkButton, Page, PickerChoiceField, Switch, TextField, IconField, TileIcon } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { PermissionToggles } from "./PermissionToggles";
import { useRoleLabels, useRoleSource } from "./roles";
import { BASE, type PermissionGroup, type UserItem, type UserOptions } from "./usersApi";

const NO_OPTIONS: UserOptions = { mail_ready: false, domain: null };

function useUserOptions() {
  const [options, setOptions] = useState(NO_OPTIONS);
  useEffect(() => {
    api<UserOptions>("/user-options").then(setOptions, () => setOptions(NO_OPTIONS));
  }, []);
  return options;
}

/** Co strona konta pokazuje zaraz po jego utworzeniu. */
interface Created {
  temp?: string;
  linkSent?: boolean;
  mailError?: string;
}

/** Nowe konto: e-mail albo login, nazwa i szablon roli. Hasło: link e-mailem, tymczasowe albo tylko domena. */
export function UserCreatePage() {
  const t = useT();
  const navigate = useNavigate();
  const options = useUserOptions();
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [domainOnly, setDomainOnly] = useState(false);
  const [sendLink, setSendLink] = useState(true);
  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState("executor");
  const roleSource = useRoleSource();
  const roleLabel = useRoleLabels();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const canSend = options.mail_ready && !domainOnly && !!email.trim();
  // rolę i sposób logowania wybiera człowiek
  useAssistantForm({
    fields: [textField("email", t("user.email"), email, setEmail), textField("username", t(email.trim() ? "user.username_optional" : "auth.username"), username, setUsername), textField("display_name", t("user.display_name"), displayName, setDisplayName)],
  });

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const body = {
        username: username.trim(),
        display_name: displayName.trim(),
        roles: [role],
        ...(email.trim() ? { email: email.trim() } : {}),
        ...(domainOnly ? { domain_only: true } : {}),
        ...(canSend && sendLink ? { send_link: true } : {}),
      };
      const created = await api<UserItem & { temporary_password?: string; link_sent?: boolean; mail_error?: string }>("/users", { method: "POST", body });
      const state: Created = { temp: created.temporary_password, linkSent: created.link_sent, mailError: created.mail_error };
      navigate(`${BASE}/${created.id}`, { replace: true, state });
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormPage title={t("user.new")} submitLabel={t("agent.create")} crumbs={[{ label: t("nav.users"), to: BASE }]} cancelTo={BASE} onSubmit={submit} busy={busy} errors={error ? [error] : []}>
      <InputField label={t("user.email")} value={email} onChange={setEmail} />
      <InputField label={t(email.trim() ? "user.username_optional" : "auth.username")} value={username} onChange={setUsername} required={!email.trim()} />
      <InputField label={t("user.display_name")} value={displayName} onChange={setDisplayName} />
      <PickerChoiceField modalOnly label={t("user.role_template")} source={roleSource} value={role} currentLabel={roleLabel(role)} onChange={setRole} />
      {options.domain && <Switch label={t("user.domain_only")} checked={domainOnly} onChange={setDomainOnly} />}
      {canSend && <Switch label={t("user.send_link_on_create")} checked={sendLink} onChange={setSendLink} />}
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
  const created = (location.state as Created | null) ?? {};
  const passwordSet = !!(location.state as { passwordSet?: boolean } | null)?.passwordSet;
  const options = useUserOptions();
  const roleSource = useRoleSource();
  const roleLabel = useRoleLabels();
  const [temp, setTemp] = useState<string | null>(created.temp ?? null);
  const [linkSent, setLinkSent] = useState(!!created.linkSent);
  const [sending, setSending] = useState(false);
  const [confirmDomain, setConfirmDomain] = useState(false);
  const [error, setError] = useState<string | null>(created.mailError ?? null);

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

  const sendLink = async () => {
    setError(null);
    setLinkSent(false);
    setSending(true);
    try {
      await api(`/users/${userId}/password-link`, { method: "POST" });
      setLinkSent(true);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setSending(false);
    }
  };

  const unlock = async () => {
    await api(`/users/${userId}/unlock`, { method: "POST" }).catch((e: unknown) => setError(humanMessage(e)));
    setUser((u) => (u ? { ...u, locked: false } : u));
  };

  // ekran zapisuje od razu: agent zmienia tylko nazwę wyświetlaną (e-mail to droga do konta, uprawnienia to prawa)
  useAssistantForm(user ? { saves: true, fields: [textField("display_name", t("user.display_name"), user.display_name, (v) => void patch({ display_name: v }))] } : null);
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
          {options.mail_ready && user.email && user.is_active && user.source !== "domain" && (
            <Button onClick={() => void sendLink()} busy={sending}>
              <Mail size={14} aria-hidden />
              {t("user.send_link")}
            </Button>
          )}
          {!self && user.source !== "domain" && (
            <LinkButton to={`${BASE}/${user.id}/password`}>
              <Lock size={14} aria-hidden />
              {t("user.set_password")}
            </LinkButton>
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
      {linkSent && (
        <p role="status" className="text-sm text-success">
          {t("user.link_sent", { email: user.email ?? "" })}
        </p>
      )}
      {passwordSet && (
        <p role="status" className="text-sm text-success">
          {t("user.password_saved")}
        </p>
      )}
      {temp && (
        <Alert>
          {t("user.temp_password")} <code className="select-all font-mono" data-testid="temp-password">{temp}</code>
        </Alert>
      )}
      <Card title={t("user.account")} collapseKey="user.account">
        {user.source === "domain" && <p className="text-xs text-muted">{t("user.domain_account", { domain: user.domain ?? "" })}</p>}
        {user.source !== "domain" && user.linked && <p className="text-xs text-muted">{t("user.domain_linked", { domain: user.domain ?? "" })}</p>}
        <p className="text-xs text-muted">{t("user.username_is", { username: user.username })}</p>
        <TextField label={t("user.email")} value={user.email ?? ""} onCommit={(v) => void patch({ email: v.trim() })} />
        <TextField label={t("user.display_name")} value={user.display_name} onCommit={(v) => void patch({ display_name: v })} />
        <IconField owner={{ kind: "user", id: user.id }} fallback={<TileIcon icon={UserRound} />} />
        <Switch label={t("user.active")} checked={user.is_active} disabled={self} onChange={(on) => void patch({ is_active: on })} />
        {(options.domain || user.source === "domain") && (
          <>
            <Switch label={t("user.domain_only")} checked={user.source === "domain"} disabled={self} onChange={(on) => (on ? setConfirmDomain(true) : void patch({ domain_only: false }))} />
            {user.source === "domain" && !user.linked && <p className="text-xs text-muted">{t("user.domain_pending")}</p>}
          </>
        )}
      </Card>
      <Card title={t("user.role_template")} collapseKey="user.role">
        <p className="text-xs text-muted">{t("user.role_hint")}</p>
        <PickerChoiceField modalOnly labelHidden label={t("user.role_template")} source={roleSource} value={user.roles[0] ?? null} currentLabel={user.roles[0] ? roleLabel(user.roles[0]) : undefined} onChange={(r) => void patch({ roles: [r] })} />
      </Card>
      <Card title={t("user.permissions")} collapseKey="user.permissions">
        {isAdmin && <p className="text-xs text-muted">{t("user.admin_all")}</p>}
        {!isAdmin && <Switch label={t("user.sync_role")} checked={!user.custom_permissions} onChange={(sync_role) => void patch({ sync_role })} />}
        <PermissionToggles groups={groups} value={user.permissions} locked={isAdmin} disabled={!user.custom_permissions} onChange={(permissions) => void patch({ permissions })} />
      </Card>
      <Card title={t("user.access")} collapseKey="user.access">
        <AccessSummary userId={user.id} isAdmin={isAdmin} />
      </Card>
      <ConnectedAppsCard userId={user.id} />
      <ConfirmDialog
        open={confirmDomain}
        onOpenChange={setConfirmDomain}
        title={t("user.domain_only")}
        message={t("user.domain_only_confirm")}
        confirmLabel={t("user.domain_only_enable")}
        onConfirm={async () => {
          setConfirmDomain(false);
          await patch({ domain_only: true });
        }}
      />
    </Page>
  );
}

/** Administrator nadaje hasło. Po zalogowaniu nim użytkownik musi ustawić własne. */
export function SetUserPasswordPage() {
  const t = useT();
  const { userId = "" } = useParams();
  const navigate = useNavigate();
  const [name, setName] = useState("…");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const back = `${BASE}/${userId}`;

  useEffect(() => {
    api<UserItem>(`/users/${userId}`).then((u) => setName(u.display_name), (e: unknown) => setError(humanMessage(e)));
  }, [userId]);

  const submit = async () => {
    if (password !== repeat) return setError(t("user.password_mismatch"));
    setBusy(true);
    setError(null);
    try {
      await api(`/users/${userId}/password`, { method: "POST", body: { password } });
      navigate(back, { replace: true, state: { passwordSet: true } });
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  useAssistantForm({ fields: [textField("password", t("user.new_password"), "", () => undefined, { secret: true }), textField("repeat", t("user.repeat_password"), "", () => undefined, { secret: true })] });
  return (
    <FormPage title={t("user.set_password")} crumbs={[{ label: t("nav.users"), to: BASE }, { label: name, to: back }]} cancelTo={back} onSubmit={submit} busy={busy} errors={error ? [error] : []}>
      <InputField label={t("user.new_password")} value={password} onChange={setPassword} type="password" autoComplete="new-password" required />
      <InputField label={t("user.repeat_password")} value={repeat} onChange={setRepeat} type="password" autoComplete="new-password" required />
    </FormPage>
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

  useAssistantForm({ fields: [textField("current", t("user.current_password"), "", () => undefined, { secret: true }), textField("next", t("user.new_password"), "", () => undefined, { secret: true })] });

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
