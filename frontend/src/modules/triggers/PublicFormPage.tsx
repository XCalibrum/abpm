// SPDX-License-Identifier: LicenseRef-ABPM
import { CheckCircle2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";
import { Alert, Button, Card, NoAiAssist } from "@/modules/design_system";
import { FormFill, formOf, initialValues, toPayload, type Form, type Values } from "@/modules/forms";
import { LocaleSwitcher } from "@/modules/shell/LocaleSwitcher";
import { LoginPage } from "@/modules/shell/LoginPage";
import { LogoMark } from "@/modules/shell/Logo";
import { LoginOctopus, OceanBackdrop, useCurrentUser, type OctoMood } from "@/modules/shell";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";

interface PublicForm {
  name: string;
  intro?: string;
  form?: Form;
  done_message?: string;
  needs_login: boolean;
  theme?: "ocean" | "plain";
}

// ``crypto.randomUUID`` działa tylko przez HTTPS, a XBPM w sieci wewnętrznej bywa pod zwykłym HTTP
const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");

type Load = { state: "loading" } | { state: "missing" } | { state: "ready"; def: PublicForm };

/**
 * Publiczna strona formularza (`/public/form/:token`): bez logowania, a gdy twórca tego wymaga, najpierw logowanie.
 * Zatwierdzenie uruchamia proces wskazany w wyzwalaczu. Strona nie zna procesu ani mapowania pól.
 */
export function PublicFormPage() {
  const t = useT();
  const { token = "" } = useParams();
  const { user } = useCurrentUser();
  const [load, setLoad] = useState<Load>({ state: "loading" });
  const [values, setValues] = useState<Values>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  // to samo wysłanie ponowione (np. po błędzie sieci) nie uruchomi procesu drugi raz
  const submission = useRef(newId());

  const fetchForm = useCallback(() => {
    api<PublicForm>(`/public-forms/${token}`).then(
      (def) => {
        setLoad({ state: "ready", def });
        if (def.form) setValues(initialValues(formOf(def.form)));
      },
      () => setLoad({ state: "missing" }),
    );
  }, [token]);
  // po zalogowaniu definicja jest pobierana jeszcze raz
  useEffect(fetchForm, [fetchForm, user?.id]);

  if (load.state === "loading") return null;
  if (load.state === "missing") {
    return (
      <Shell theme="ocean" mood="oops">
        <Alert>{t("pubform.missing")}</Alert>
      </Shell>
    );
  }
  const { def } = load;
  if (def.needs_login) return user ? null : <LoginPage />;
  const form = formOf(def.form ?? { sections: [] });

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    setErrors({});
    try {
      await api(`/public-forms/${token}`, { method: "POST", body: { values: toPayload(form, values), submission_id: submission.current } });
      setDone(true);
    } catch (e) {
      if (e instanceof ApiError && e.issues.length > 0) {
        setErrors(Object.fromEntries(e.issues.filter((i) => i.path.startsWith("values.")).map((i) => [i.path.slice("values.".length), i.message])));
      }
      setMessage(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const again = () => {
    submission.current = newId();
    setValues(initialValues(form));
    setDone(false);
  };

  const mood: OctoMood = done ? "happy" : busy ? "busy" : message ? "oops" : "idle";
  return (
    <Shell theme={def.theme ?? "ocean"} mood={mood}>
      <Card title={def.name}>
        {done ? (
          <div role="status" className="space-y-4">
            <p className="flex items-start gap-2 text-sm text-success">
              <CheckCircle2 size={18} aria-hidden className="mt-0.5 shrink-0" />
              <span>{def.done_message || t("pubform.done")}</span>
            </p>
            <Button onClick={again}>{t("pubform.again")}</Button>
          </div>
        ) : (
          <form onSubmit={(e) => void submit(e)} noValidate className="space-y-5">
            {def.intro && <Markdown text={def.intro} />}
            <NoAiAssist>
              <FormFill form={form} values={values} onChange={setValues} errors={errors} label={def.name} />
            </NoAiAssist>
            {message && <Alert>{message}</Alert>}
            <Button type="submit" variant="primary" busy={busy}>
              {t("pubform.send")}
            </Button>
          </form>
        )}
      </Card>
    </Shell>
  );
}

/** Zwykła strona albo „Morze”: tło z ekranu logowania, nagłówek z logo XBPM, ośmiornica w rogu i stopka. */
function Shell({ children, theme, mood }: { children: React.ReactNode; theme: "ocean" | "plain"; mood: OctoMood }) {
  const t = useT();
  if (theme === "plain") {
    return (
      <main className="grid min-h-screen place-items-start justify-items-center bg-bg p-4 sm:p-8">
        <div className="w-full max-w-2xl">{children}</div>
      </main>
    );
  }
  const name = t("app.name");
  return (
    <div className="relative min-h-screen overflow-x-hidden" data-testid="pubform-ocean">
      <div aria-hidden className="pointer-events-none fixed inset-0 bg-[#0b3a5b]">
        <OceanBackdrop ships={false} />
      </div>
      <header className="relative z-10 flex items-center justify-between gap-3 p-3 sm:p-4">
        <span className="inline-flex items-center gap-2 rounded-full bg-white/80 px-3 py-1.5 shadow-md backdrop-blur">
          <LogoMark size={22} />
          <span className="text-sm font-semibold tracking-widest text-slate-900">{name}</span>
        </span>
        <LocaleSwitcher inline />
      </header>
      <main className="relative z-10 mx-auto w-full max-w-2xl px-4 pb-6 pt-[8vh] sm:px-8 [&>section]:shadow-2xl [&>section]:shadow-black/40">{children}</main>
      <footer className="relative z-10 pb-6 text-center text-xs text-white/75">{t("pubform.powered", { name })}</footer>
      <div aria-hidden className="fixed bottom-2 right-4 z-0 hidden w-36 md:block lg:w-44">
        <LoginOctopus realistic mood={mood} className="w-full" />
      </div>
    </div>
  );
}
