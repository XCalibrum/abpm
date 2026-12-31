// SPDX-License-Identifier: LicenseRef-ABPM
import { Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Button, ConfirmDialog, FormPage, PickerField, Switch, TextArea, TextField } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { useLocale, useT } from "@/shared/i18n";
import { BASE, CATALOG, groupSource, type Group, type Person, type UsedBy } from "./guestsApi";
import { UsedByList } from "./UsedBy";

function useListGroups() {
  const t = useT();
  return useMemo(() => groupSource(`${CATALOG}/groups?kind=list`, true, (g: Group) => t("guests.group.count", { count: g.count ?? 0 })), [t]);
}

/** Nowi goście: jeden albo wiele adresów naraz (`/config/guests/people/new`). */
export function PeopleNewPage() {
  const t = useT();
  const locale = useLocale();
  const navigate = useNavigate();
  const groups = useListGroups();
  const [text, setText] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  /** grupy do wpisania przez czat na ekranie (człowiek wybiera je w oknie z szukaniem) */
  const [known, setKnown] = useState<Group[]>([]);
  useEffect(() => {
    api<{ items: Group[] }>(`${CATALOG}/groups?kind=list&limit=200`).then(
      (page) => setKnown(page.items),
      () => undefined,
    );
  }, []);
  useAssistantForm({
    fields: [
      textField("addresses", t("guests.addresses"), text, setText, { required: true }),
      { key: "groups", label: t("guests.groups"), type: "multi", value: picked, options: known.map((g) => ({ value: g.id, label: g.name })), set: (v: never) => setPicked([v].flat().map(String)) },
    ],
  });

  const submit = async () => {
    setBusy(true);
    setErrors([]);
    setNotice("");
    try {
      const result = await api<{ added: number; existing: number; invalid: string[] }>(`${CATALOG}/people/import`, { method: "POST", body: { text, language: locale } });
      // istniejącym dochodzą wybrane grupy, niepoprawne fragmenty zostają do poprawienia
      for (const group of picked) await api(`${CATALOG}/people/import`, { method: "POST", body: { text, language: locale, group_id: group } });
      if (result.invalid.length === 0) return navigate(BASE, { replace: true });
      setText(result.invalid.join("\n"));
      setNotice(t("guests.added", { added: result.added, existing: result.existing, invalid: result.invalid.length }));
    } catch (e) {
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormPage title={t("guests.people.new")} submitLabel={t("agent.create")} crumbs={[{ label: t("guests.title"), to: BASE }]} cancelTo={BASE} onSubmit={submit} busy={busy} errors={errors}>
      <TextArea mono label={t("guests.addresses")} value={text} onChange={setText} rows={5} placeholder={"anna@firma.pl\nJan Kowalski <jan@firma.pl>"} />
      {notice && (
        <p role="status" className="text-sm text-muted">
          {notice}
        </p>
      )}
      <PickerField label={t("guests.groups")} source={groups} value={picked} onChange={setPicked} empty={null} addLabel={t("guests.groups.pick")} modalOnly />
    </FormPage>
  );
}

interface PersonView extends Person {
  groups: { id: string; name: string }[];
  used_by: UsedBy[];
}

/** Jeden gość (`/config/guests/people/:personId`). */
export function PersonPage() {
  const t = useT();
  const navigate = useNavigate();
  const { personId = "" } = useParams();
  const groups = useListGroups();
  const [person, setPerson] = useState<PersonView | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [deleting, setDeleting] = useState(false);
  /** nowy adres czeka na potwierdzenie: od niego zależy logowanie gościa */
  const [newEmail, setNewEmail] = useState<string | null>(null);
  const url = `${CATALOG}/people/${personId}`;

  const load = useCallback(
    () =>
      api<PersonView>(url).then(
        (found) => {
          setPerson(found);
          setPicked(found.groups.map((g) => g.id));
        },
        (e: unknown) => setErrors([humanMessage(e)]),
      ),
    [url],
  );
  useEffect(() => void load(), [load]);

  const set = (key: "email" | "name") => (value: string) => setPerson((p) => p && { ...p, [key]: value });
  useAssistantForm(person ? { saves: true, fields: [textField("email", t("guests.email"), person.email, set("email"), { required: true }), textField("name", t("guests.name"), person.name, set("name"))] } : null);

  if (!person) return errors.length ? <Alert>{errors[0]}</Alert> : null;
  const body = { email: person.email.trim(), name: person.name.trim(), language: person.language.trim(), active: person.active, groups: picked };
  const submit = async () => {
    setErrors([]);
    try {
      await api(url, { method: "PATCH", body });
      return true;
    } catch (e) {
      setErrors([humanMessage(e)]);
      return false;
    }
  };
  const remove = async () => {
    try {
      await api(url, { method: "DELETE" });
      navigate(BASE, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };

  return (
    <>
      <FormPage
        title={person.name || person.email}
        crumbs={[{ label: t("guests.title"), to: BASE }]}
        cancelTo={BASE}
        audit={person}
        below={<UsedByList items={person.used_by} id={person.id} field="people" onChanged={() => void load()} onError={(e) => setErrors([humanMessage(e)])} />}
        autoSave={person.id === personId ? body : null}
        onSubmit={submit}
        errors={errors}
        extraActions={
          <Button variant="ghost" onClick={() => setDeleting(true)}>
            <Trash2 size={14} aria-hidden />
            {t("common.delete")}
          </Button>
        }
      >
        <Switch label={t("guests.enabled")} checked={person.active} onChange={(active) => setPerson({ ...person, active })} />
        <TextField key={newEmail === null ? person.email : "pending"} label={t("guests.email")} value={person.email} onCommit={(email) => setNewEmail(email.trim() === person.email ? null : email)} />
        <TextField label={t("guests.name")} value={person.name} onCommit={set("name")} />
        <TextField label={t("guests.language")} value={person.language} placeholder="pl" onCommit={(language) => setPerson({ ...person, language })} />
        <PickerField label={t("guests.groups")} source={groups} value={picked} onChange={setPicked} empty={null} addLabel={t("guests.groups.pick")} modalOnly />
      </FormPage>
      <ConfirmDialog
        open={newEmail !== null}
        onOpenChange={(open) => !open && setNewEmail(null)}
        title={t("guests.email_change_title")}
        message={t("guests.email_change_confirm", { from: person.email, to: newEmail ?? "" })}
        confirmLabel={t("guests.email_change_do")}
        onConfirm={() => {
          set("email")(newEmail!);
          setNewEmail(null);
        }}
      />
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("guests.people.delete_title")} message={t("guests.delete_confirm", { email: person.email })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
