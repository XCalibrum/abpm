// SPDX-License-Identifier: LicenseRef-ABPM
import { CheckCircle2, Loader2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";
import { Alert, Button, Card, NoAiAssist } from "@/modules/design_system";
import { FormFill, formOf, initialValues, setReadOnly, toPayload, type Form, type Values } from "@/modules/forms";
import { LocaleSwitcher } from "@/modules/shell/LocaleSwitcher";
import { LoginPage } from "@/modules/shell/LoginPage";
import { CompanyLogo } from "@/modules/shell/CompanyLogo";
import { LogoMark } from "@/modules/shell/Logo";
import { useLogo, useLook } from "@/shared/look";
import { LoginOctopus, StyledBackdrop, useCurrentUser, type OctoMood } from "@/modules/shell";
import { api, apiUrl, ApiError, humanMessage } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { forgetGuest, GuestGate, guestHeaders } from "@/modules/shell/GuestGate";

interface PublicForm {
  name: string;
  intro?: string;
  form?: Form;
  done_message?: string;
  needs_login: boolean;
  /** dostęp „Gość z kodem” bez sesji: najpierw ekran z adresem i kodem */
  needs_guest?: boolean;
  values?: Values;
  can_send?: boolean;
  guest?: { email: string; name: string };
  theme?: "ocean" | "plain";
  /** tryb rozmowy: kolejne pytania w tym samym formularzu */
  conversation?: { max_turns: number; followup_field: string } | null;
}

/** Odpowiedź procesu na jedno pytanie rozmowy: loader, odpowiedź z plikami, kontakt ręczny albo błąd. */
interface Answer {
  status: "working" | "manual" | "done" | "failed";
  answer: string;
  files: { id?: string; name: string; size?: number; url?: string }[];
  message?: string;
  turns_left: number | null;
}
interface Turn {
  eventId: string;
  values: Values;
  /** pytanie dotyczyło tylko pola kolejnych pytań (reszta z pierwszego pytania) */
  only: string;
  answer: Answer | null;
  startedAt: number;
}
/** Po tylu sekundach bez odpowiedzi osoba dostaje wzmiankę, że to potrwa dłużej. */
const SLOW_AFTER_MS = 20_000;
const POLL_MS = 1500;
/** Od tylu pozostałych pytań rozmowy osoba widzi, że limit się kończy. */
const TURNS_NOTICE = 3;

/** Formularz z jednym polem (kolejne pytania rozmowy) albo cały. */
const withOnly = (form: Form, only: string): Form => (only ? { ...form, sections: form.sections.map((s) => ({ ...s, fields: s.fields.filter((f) => f.key === only) })).filter((s) => s.fields.length > 0) } : form);

// ``crypto.randomUUID`` działa tylko przez HTTPS, a XBPM w sieci wewnętrznej bywa pod zwykłym HTTP
const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");

type Load = { state: "loading" } | { state: "missing" } | { state: "ready"; def: PublicForm };

/**
 * Publiczna strona formularza (`/public/form/:token`): bez logowania, a gdy twórca tego wymaga, najpierw logowanie.
 * Zatwierdzenie uruchamia proces wskazany w wyzwalaczu. Strona nie zna procesu ani mapowania pól.
 */
export function PublicFormPage() {
  const t = useT();
  const locale = useLocale();
  const { token = "" } = useParams();
  const { user } = useCurrentUser();
  const [load, setLoad] = useState<Load>({ state: "loading" });
  const [values, setValues] = useState<Values>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  // to samo wysłanie ponowione (np. po błędzie sieci) nie uruchomi procesu drugi raz
  const submission = useRef(newId());

  // koniec sesji gościa: na wspólnym komputerze następna osoba nie może zobaczyć pól ani rozmowy poprzedniej
  const forget = useCallback(() => {
    submission.current = newId();
    setValues({});
    setTurns([]);
    setErrors({});
    setMessage(null);
    setDone(false);
  }, []);

  const fetchForm = useCallback(() => {
    api<PublicForm>(`/public-forms/${token}?lang=${encodeURIComponent(locale)}`, { headers: guestHeaders(token) }).then(
      (def) => {
        if (def.needs_guest) forget();
        setLoad({ state: "ready", def });
        // gość z rekordu dostaje wskazane pola już wypełnione
        if (def.form) setValues((v) => (Object.keys(v).length ? v : { ...initialValues(formOf(def.form as Form)), ...def.values }));
      },
      () => setLoad({ state: "missing" }),
    );
  }, [token, locale, forget]);
  // po zalogowaniu definicja jest pobierana jeszcze raz
  useEffect(fetchForm, [fetchForm, user?.id]);

  // odpowiedź na ostatnie pytanie rozmowy: odpytywanie co chwilę, aż proces skończy albo odda sprawę człowiekowi
  const last = turns[turns.length - 1];
  const waiting = last?.answer?.status === "working";
  const waitingFor = waiting ? last.eventId : "";
  useEffect(() => {
    if (!waitingFor) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = () => {
      api<Answer>(`/public-forms/${token}/answers/${waitingFor}`, { headers: guestHeaders(token) }).then(
        (answer) => {
          if (!live) return;
          setTurns((all) => all.map((x) => (x.eventId === waitingFor ? { ...x, answer } : x)));
          if (answer.status === "working") timer = setTimeout(tick, POLL_MS);
        },
        (e: unknown) => {
          if (!live) return;
          if (e instanceof ApiError && e.code === "guests.required") fetchForm();
          else setTurns((all) => all.map((x) => (x.eventId === waitingFor ? { ...x, answer: { status: "failed", answer: "", files: [], turns_left: null } } : x)));
        },
      );
    };
    timer = setTimeout(tick, POLL_MS / 3);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [waitingFor, token, fetchForm]);

  if (load.state === "loading") return null;
  if (load.state === "missing") {
    return (
      <Shell theme="ocean" mood="oops">
        {/* karta pod komunikatem: na samym tle czerwony napis bywa nieczytelny */}
        <Card>
          <Alert>{t("pubform.missing")}</Alert>
        </Card>
      </Shell>
    );
  }
  const { def } = load;
  if (def.needs_login) return user ? null : <LoginPage />;
  if (def.needs_guest) {
    return (
      <Shell theme={def.theme ?? "ocean"} mood={"idle"}>
        <Card title={def.name}>
          <GuestGate base={`/public-forms/${token}`} token={token} canSend={def.can_send === true} onLogin={fetchForm} />
        </Card>
      </Shell>
    );
  }
  const form = formOf(def.form ?? { sections: [] });
  const chat = def.conversation;
  // w kolejnych pytaniach rozmowy osoba wypełnia tylko pole rozmowy (gdy autor je wskazał), reszta zostaje z pierwszego
  const shown = chat && last ? formOf(withOnly(def.form ?? { sections: [] }, chat.followup_field)) : form;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    setErrors({});
    try {
      const chat = def.conversation;
      const only = last && chat ? chat.followup_field : "";
      const sent = await api<{ event_id: string }>(`/public-forms/${token}`, {
        method: "POST",
        headers: guestHeaders(token),
        body: { values: toPayload(shown, values), submission_id: submission.current, ...(last ? { continue_from: last.eventId } : {}) },
      });
      if (chat) {
        setTurns((all) => [...all, { eventId: sent.event_id, values: toPayload(shown, values), only, answer: { status: "working", answer: "", files: [], turns_left: null }, startedAt: Date.now() }]);
        submission.current = newId();
        setValues(initialValues(withOnly(form, chat.followup_field)));
      } else setDone(true);
    } catch (e) {
      if (e instanceof ApiError && e.issues.length > 0) {
        setErrors(Object.fromEntries(e.issues.filter((i) => i.path.startsWith("values.")).map((i) => [i.path.slice("values.".length), i.message])));
      }
      setMessage(humanMessage(e));
      // sesja gościa wygasła albo właściciel ją zakończył: wracamy do ekranu z kodem
      if (e instanceof ApiError && e.code === "guests.required") fetchForm();
    } finally {
      setBusy(false);
    }
  };
  const again = () => {
    submission.current = newId();
    setValues({ ...initialValues(form), ...(load.state === "ready" ? load.def.values : undefined) });
    setTurns([]);
    setMessage(null);
    setDone(false);
  };

  const logout = async () => {
    await api(`/public-forms/${token}/guest/logout`, { method: "POST", headers: guestHeaders(token) }).catch(() => undefined);
    forgetGuest(token);
    forget();
    fetchForm();
  };

  const answerState = last?.answer?.status;
  const mood: OctoMood = done || answerState === "done" ? "happy" : busy || answerState === "working" ? "busy" : message || answerState === "failed" ? "oops" : "idle";
  const left = last?.answer?.turns_left ?? null;
  // koniec rozmowy: limit pytań wyczerpany, proces oddał sprawę człowiekowi albo się nie udał
  const closed = answerState === "manual" || answerState === "failed" || (answerState === "done" && left === 0);
  return (
    <Shell theme={def.theme ?? "ocean"} mood={mood}>
      <Card title={def.name}>
        {def.guest && (
          <p className="flex flex-wrap items-center justify-end gap-2 text-xs text-muted">
            <span>{def.guest.name || def.guest.email}</span>
            <Button variant="ghost" onClick={() => void logout()}>
              {t("pubform.guest.logout")}
            </Button>
          </p>
        )}
        {turns.length > 0 ? (
          <div className="space-y-5" data-testid="pubform-thread">
            {turns.map((turn) => (
              <TurnView key={turn.eventId} turn={turn} form={formOf(setReadOnly(withOnly(def.form ?? { sections: [] }, turn.only), true))} token={token} label={def.name} />
            ))}
            {answerState === "done" && !closed && (
              <form onSubmit={(e) => void submit(e)} noValidate className="space-y-4">
                <NoAiAssist>
                  <FormFill form={shown} values={values} onChange={setValues} errors={errors} label={def.name} />
                </NoAiAssist>
                {message && <Alert>{message}</Alert>}
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <Button type="submit" variant="primary" busy={busy}>
                    {t("pubform.ask")}
                  </Button>
                  {left !== null && left <= TURNS_NOTICE && <TurnsLeft left={left} total={Math.min(TURNS_NOTICE, chat?.max_turns || TURNS_NOTICE)} />}
                </div>
              </form>
            )}
            {answerState === "done" && left === 0 && <p className="text-sm text-muted">{t("pubform.last")}</p>}
            {answerState !== "working" && closed && <Button onClick={again}>{t("pubform.fresh")}</Button>}
          </div>
        ) : done ? (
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

/** Końcówka limitu rozmowy: kropki (pełne to pytania, które zostały) z krótkim podpisem. */
function TurnsLeft({ left, total }: { left: number; total: number }) {
  const t = useT();
  return (
    <p className="ml-auto flex items-center gap-2 text-xs text-muted">
      <span aria-hidden className="flex gap-1">
        {Array.from({ length: total }, (_, i) => (
          <span key={i} className={`h-2 w-2 rounded-full ${i < left ? "bg-accent" : "border border-accent/50"}`} />
        ))}
      </span>
      {left === 1 ? t("pubform.turns_left_one") : t("pubform.turns_left", { n: left })}
    </p>
  );
}

/** Plik za sesją gościa: pobranie z nagłówkiem i zapis z pamięci przeglądarki. */
async function download(href: string, name: string, headers: Record<string, string>) {
  const res = await fetch(href, { headers });
  if (!res.ok) return;
  const url = URL.createObjectURL(await res.blob());
  Object.assign(document.createElement("a"), { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Jedno pytanie rozmowy (tylko do odczytu) i odpowiedź pod nim. */
function TurnView({ turn, form, token, label }: { turn: Turn; form: Form; token: string; label: string }) {
  const t = useT();
  const { answer } = turn;
  return (
    <div className="space-y-3">
      <NoAiAssist>
        <FormFill form={form} values={turn.values} onChange={() => undefined} label={label} />
      </NoAiAssist>
      {answer?.status === "working" && (
        <p role="status" className="flex items-center gap-2 text-sm text-muted">
          <Loader2 size={16} aria-hidden className="animate-spin motion-reduce:animate-none" />
          <span>{Date.now() - turn.startedAt > SLOW_AFTER_MS ? t("pubform.slow") : t("pubform.working")}</span>
        </p>
      )}
      {answer?.status === "manual" && (
        <p role="status" className="rounded-md border border-accent/50 bg-accent/10 px-3 py-2 text-sm">
          {answer.message}
        </p>
      )}
      {answer?.status === "failed" && <Alert>{t("pubform.error")}</Alert>}
      {answer?.status === "done" && (
        <div role="status" className="space-y-2 rounded-md bg-accent/10 px-3 py-2">
          <Markdown text={answer.answer} />
          {answer.files.length > 0 && (
            <div>
              <p className="text-xs text-muted">{t("pubform.files")}</p>
              <ul className="list-disc pl-5 text-sm">
                {answer.files.map((f) => {
                  const href = f.id ? apiUrl(`/public-forms/${token}/answers/${turn.eventId}/files/${f.id}`) : f.url;
                  if (href && f.id && guestHeaders(token)["X-XBPM-Guest"]) {
                    return (
                      <li key={f.id}>
                        <button type="button" className="link" onClick={() => void download(href, f.name, guestHeaders(token))}>
                          {f.name}
                        </button>
                      </li>
                    );
                  }
                  return href ? (
                    <li key={f.id ?? f.url}>
                      <a className="link" href={href} target="_blank" rel="noopener noreferrer">
                        {f.name}
                      </a>
                    </li>
                  ) : null;
                })}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/** Zwykła strona albo z tłem: tło logowania w wybranym stylu, nagłówek z logo XBPM, maskotka w rogu i stopka. */
function Shell({ children, theme, mood }: { children: React.ReactNode; theme: "ocean" | "plain"; mood: OctoMood }) {
  const t = useT();
  const company = useLogo();
  const look = useLook();
  if (theme === "plain") {
    return (
      <main className="grid min-h-screen place-items-start justify-items-center bg-bg p-4 sm:p-8">
        <div className="w-full max-w-2xl">
          <CompanyLogo height={40} className="mb-4" />
          {children}
        </div>
      </main>
    );
  }
  const name = t("app.name");
  return (
    <div className="relative min-h-screen overflow-x-hidden" data-testid="pubform-ocean" data-style={look}>
      <div aria-hidden className={`pointer-events-none fixed inset-0 ${look === "sea" ? "bg-[#0b3a5b]" : "bg-bg"}`}>
        <StyledBackdrop />
      </div>
      <header className="relative z-10 flex items-center justify-between gap-3 p-3 sm:p-4">
        <span className="inline-flex items-center gap-2 rounded-full bg-white/80 px-3 py-1.5 shadow-md backdrop-blur">
          <LogoMark size={company ? 30 : 22} />
          {!company && <span className="text-sm font-semibold tracking-widest text-slate-900">{name}</span>}
        </span>
        <LocaleSwitcher inline />
      </header>
      <main className="relative z-10 mx-auto w-full max-w-2xl px-4 pb-6 pt-[8vh] sm:px-8 [&>section]:shadow-2xl [&>section]:shadow-black/40">{children}</main>
      <footer className={`relative z-10 pb-6 text-center text-xs ${look === "neuro" ? "text-muted" : look === "penguins" ? "mx-auto w-fit rounded-full bg-white/80 px-3 py-1 !pb-1 text-slate-800" : "text-white/75"}`}>{t("pubform.powered", { name })}</footer>
      <div aria-hidden className="fixed bottom-2 right-4 z-0 hidden w-36 md:block lg:w-44">
        <LoginOctopus realistic={look === "sea"} mood={mood} className={look === "sea" ? "w-full" : "h-32 w-full"} />
      </div>
    </div>
  );
}
