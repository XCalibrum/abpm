// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Ośmiornica na każdym ekranie i jej czat. Jedna rozmowa idzie z człowiekiem przez ekrany, a każda wiadomość niesie
 * stan bieżącego. Zmiany widoku wykonuje ta karta i potwierdza, zapisy robi serwer, a panel pozwala je cofnąć.
 */
import { ChevronDown, ChevronRight, Plus, Undo2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { AgentPickerDialog } from "@/modules/chat/AgentControl";
import { AssistantPanel, type Assistant } from "@/modules/chat/AssistantPanel";
import type { ConversationDetail } from "@/modules/chat/chatApi";
import { CornerOctopus } from "@/modules/chat/CornerOctopus";
import { Button, Modal } from "@/modules/design_system";
import { useAccess } from "@/modules/shell/access";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { watchSaves } from "@/shared/saveStatus";
import { chosenAgent, rememberAgent, screenKey } from "./choice";
import { Confirms, Fills, TurnReads, type Confirm, type Fill, type Turn } from "./panelParts";
import { clearMarks } from "@/shared/agentMarks";
import { currentView, snapshot, useHasOwnAssistant, type ApplyResult } from "./screen";

const AGENTS = "/view-assistant/agents";
const POLL_MS = 500;
/** jak długo po `view_open` czekamy, aż nowy ekran się zgłosi */
const OPEN_WAIT_MS = 4000;
/** tyle czekamy na zgłoszenie ekranu, który może go nie mieć */
const VIEW_WAIT_MS = 1500;
/** karta przeglądarki: działania agenta wracają tylko do tej, z której wyszła wiadomość */
const TAB = `tab-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
/** ekrany z własnym czatem (edytor strony, rozmowa z agentem na całym ekranie) */
const OWN_CHAT = [/^\/config\/pages\/(?!new$|folders\/)[^/]+$/, /^\/agents\/[^/]+\/chat(\/|$)/];

interface Change {
  id: string;
  op: string;
  /** `final`: tej zmiany nie da się cofnąć (pozycje list) */
  status: "applied" | "undone" | "conflict" | "final";
  object: string;
  record_id: string | null;
  title: string;
  fields: string[];
  message: string;
}

interface Pending {
  id: string;
  op: "set" | "fill" | "open";
  args: Record<string, unknown>;
  screen: { kind: string; object_id: string; record_id: string; path: string };
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
/** lista i formularz trzymają stronę i zakładkę w adresie: ta sama ścieżka to ten sam ekran */
const bare = (p: string) => p.split("?")[0];

function Changes({ items, onUndo }: { items: Change[]; onUndo: (id: string) => void }) {
  const t = useT();
  const [open, setOpen] = useState(true);
  if (!items.length) return null;
  return (
    <section className="max-h-[40%] shrink-0 overflow-y-auto overflow-x-hidden border-t border-border px-3 py-2">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full items-center gap-1 text-left text-xs font-semibold text-muted">
        {open ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
        {t("view.changes", { count: items.length })}
      </button>
      {open && (
        <ul className="mt-1 divide-y divide-border">
          {items.map((c) => {
            const what = `${t(`view.op.${c.op}`)}: ${c.title}`;
            return (
              <li key={c.id} className="flex items-start gap-2 py-1.5 text-sm">
                <div className="min-w-0 flex-1 break-words">
                  <p>{what}</p>
                  <p className="text-xs text-muted">{[c.object, c.fields.join(", ")].filter(Boolean).join(" · ")}</p>
                  {c.status === "conflict" && <p className="text-xs text-danger">{c.message}</p>}
                </div>
                {c.status === "applied" && (
                  <Button variant="ghost" aria-label={t("view.undo.named", { name: what })} onClick={() => onUndo(c.id)}>
                    <Undo2 size={14} aria-hidden />
                    {t("view.undo")}
                  </Button>
                )}
                {c.status === "undone" && <span className="text-xs text-muted">{t("view.undone")}</span>}
                {c.status === "final" && c.op === "delete" && <span className="text-xs text-muted">{t("view.final")}</span>}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

export function ScreenAssistant() {
  const t = useT();
  const { allows, canOpen } = useAccess();
  const location = useLocation();
  const navigate = useNavigate();
  const path = `${location.pathname}${location.search}`;
  const pathRef = useRef(path);
  pathRef.current = path;
  const ownOnScreen = useHasOwnAssistant();
  const hidden = ownOnScreen || OWN_CHAT.some((r) => r.test(location.pathname));

  const [agent, setAgent] = useState<Assistant | null>(null);
  const [open, setOpen] = useState(false);
  const [picking, setPicking] = useState(false);
  const [none, setNone] = useState(false);
  const [round, setRound] = useState(0);
  const [convId, setConvId] = useState<string | null>(null);
  const [working, setWorking] = useState(false);
  const [changes, setChanges] = useState<Change[]>([]);
  const [confirms, setConfirms] = useState<Confirm[]>([]);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [answering, setAnswering] = useState(false);
  const [turns, setTurns] = useState<Record<string, Turn>>({});
  const [fills, setFills] = useState<Fill[]>([]);
  const [error, setError] = useState<string | null>(null);
  const fresh = useRef(false);
  const starts = useRef(0);
  const handled = useRef(new Set<string>());
  const known = useRef<Set<string> | null>(null);

  useEffect(() => {
    if (hidden) setOpen(false);
  }, [hidden]);

  // wpisane w formularzu należy do ekranu: po wyjściu i po zapisaniu przez człowieka nie ma czego cofać
  const route = location.pathname;
  useEffect(() => {
    setFills([]);
    clearMarks();
  }, [route]);
  useEffect(() => {
    const saved = () => {
      currentView()?.saved?.();
      clearMarks();
      setFills([]);
    };
    document.addEventListener("submit", saved, true);
    return () => document.removeEventListener("submit", saved, true);
  }, []);

  // człowiek przeszedł na ekran innego rodzaju, dla którego wybrał innego agenta: panel przechodzi do niego.
  // W trakcie odpowiedzi zostaje (ekran mógł otworzyć sam agent).
  const kindKey = screenKey(snapshot(path));
  const lastKey = useRef(kindKey);
  useEffect(() => {
    if (lastKey.current === kindKey) return;
    lastKey.current = kindKey;
    if (!open || working) return;
    const wanted = chosenAgent(screenKey(snapshot(pathRef.current)));
    if (!wanted || wanted === agent?.agent_id) return;
    void api<{ items: Assistant[] }>(`${AGENTS}?ids=${wanted}`).then((r) => r.items[0] && setAgent(r.items[0]), () => undefined);
  }, [kindKey, open, working, agent?.agent_id]);

  const launch = async () => {
    setError(null);
    const key = screenKey(snapshot(pathRef.current));
    const wanted = chosenAgent(key) ?? agent?.agent_id;
    try {
      const found = wanted ? (await api<{ items: Assistant[] }>(`${AGENTS}?ids=${wanted}`)).items[0] : undefined;
      if (found) {
        setAgent(found);
        setOpen(true);
        return;
      }
      const any = await api<{ total: number }>(`${AGENTS}?limit=1`);
      if (any.total) setPicking(true);
      else setNone(true);
    } catch (e) {
      setError(humanMessage(e));
      setNone(true);
    }
  };

  const perform = useCallback(
    async (action: Pending): Promise<ApplyResult> => {
      const now = snapshot(pathRef.current);
      const same = now.kind === action.screen.kind && (now.object_id ?? "") === action.screen.object_id && (now.record_id ?? "") === action.screen.record_id;
      const moved = now.kind === "generic" ? now.path !== action.screen.path : (now.kind === "list" || now.kind === "form") && bare(now.path) !== bare(action.screen.path);
      if (!same || moved) return { ok: false, message: t("view.moved") };
      if (action.op !== "open") return (await currentView()?.apply(action.op, action.args)) ?? { ok: false, message: t("view.cannot") };
      const target = String(action.args.path);
      if (!canOpen(target)) return { ok: false, message: t("view.no_access") };
      navigate(target);
      const records = /^\/config\/objects\/[^/]+\/data(\/|\?|$)/.test(target);
      // nowy ekran zgłasza się po narysowaniu, a lista jeszcze się wczytuje. Ekran bez zgłoszenia poznajemy po czasie
      for (let waited = 0; waited < OPEN_WAIT_MS; waited += 100) {
        await sleep(100);
        if (bare(pathRef.current) !== bare(target)) continue;
        const view = currentView();
        if (view ? view.ready !== false : !records && waited >= VIEW_WAIT_MS) break;
      }
      await sleep(100);
      return { ok: true };
    },
    [canOpen, navigate, t],
  );

  const sync = useCallback(async () => {
    if (!convId) return;
    const r = await api<{ pending: Pending[]; changes: Change[]; confirms?: Confirm[]; turns?: Record<string, Turn> }>(`/view-assistant/conversations/${convId}/actions?tab=${TAB}`);
    for (const action of r.pending) {
      if (handled.current.has(action.id)) continue;
      handled.current.add(action.id);
      const result = await perform(action);
      if (result.filled) {
        const filled = { id: action.id, ...result.filled };
        setFills((all) => [...all, filled]);
      }
      // stan ekranu po działaniu (np. nowy ekran po przejściu), po ponownym narysowaniu
      await sleep(0);
      await api(`/view-assistant/actions/${action.id}/result`, {
        method: "POST",
        body: { tab: TAB, ok: result.ok, message: result.message ?? "", screen: snapshot(pathRef.current) },
      }).catch(() => undefined);
    }
    setChanges(r.changes);
    setConfirms(r.confirms ?? []);
    setTurns(r.turns ?? {});
    // nowe zmiany danych: ekran wczytuje je od nowa (pierwsze wczytanie rozmowy tylko zapamiętuje)
    const added = known.current ? r.changes.filter((c) => !known.current!.has(c.id)) : [];
    known.current = new Set(r.changes.map((c) => c.id));
    if (added.length) currentView()?.refresh?.(added.flatMap((c) => (c.record_id ? [c.record_id] : [])));
  }, [convId, perform]);

  useEffect(() => {
    known.current = null;
    setChanges([]);
    setConfirms([]);
    setNotes({});
    setTurns({});
  }, [convId]);

  useEffect(() => {
    if (!convId) return;
    void sync().catch(() => undefined);
    if (!working) return;
    let stop = false;
    void (async () => {
      while (!stop) {
        await sleep(POLL_MS);
        if (!stop) await sync().catch(() => undefined);
      }
    })();
    return () => {
      stop = true;
    };
  }, [convId, working, sync]);

  const confirm = (id: string, accept: boolean) => api<Confirm>(`/view-assistant/actions/${id}/confirm`, { method: "POST", body: { accept } });
  const settle = (done: Confirm) => setConfirms((list) => list.map((c) => (c.id === done.id ? done : c)).filter((c) => c.status === "pending" || c.status === "conflict"));

  /** dlaczego tego zapisu nie da się teraz wykonać na ekranie (`null` = da się) */
  const blocked = (c: Confirm): string | null => {
    const now = snapshot(pathRef.current);
    if (now.kind !== "form" || bare(now.path) !== c.path) return t("view.confirm.elsewhere", { object: c.object });
    const fields = (now.state?.fields ?? []) as { key: string; value: unknown }[];
    const same = Object.entries(c.before ?? {}).every(([key, before]) => {
      const field = fields.find((f) => f.key === key);
      return !!field && JSON.stringify(field.value ?? null) === JSON.stringify(before ?? null);
    });
    return same ? null : t("view.confirm.changed");
  };

  /** „Zapisz”: serwer zatwierdza raz, a ta karta wpisuje wartości kontrolkami ekranu, które zapisują z prawami
   *  człowieka. Nieudany zapis wraca do panelu z powodem. */
  const saveConfirmed = async (c: Confirm) => {
    const before = blocked(c);
    if (before) return setNotes((all) => ({ ...all, [c.id]: before }));
    const done = await confirm(c.id, true);
    const after = blocked(c);
    const view = currentView();
    const finish = watchSaves();
    const result = after || !view ? { ok: false, message: after ?? t("view.cannot") } : await view.apply("fill", { values: c.values });
    const saves = await finish();
    const problem = !result.ok ? result.message : (saves.error ?? (!saves.done ? t("view.confirm.slow") : !saves.count ? t("view.confirm.nothing") : null));
    if (!problem) {
      settle(done);
      const filled = "filled" in result ? result.filled : undefined;
      if (filled) setFills((all) => [...all, { id: c.id, ...filled }]);
      return;
    }
    view?.saved?.();
    clearMarks();
    settle(await api<Confirm>(`/view-assistant/actions/${c.id}/failed`, { method: "POST", body: { message: t("view.confirm.failed", { message: problem }).slice(0, 500) } }));
  };

  const answer = async (c: Confirm, accept: boolean) => {
    setError(null);
    setNotes((all) => ({ ...all, [c.id]: "" }));
    setAnswering(true);
    try {
      if (accept && c.op === "fill") await saveConfirmed(c);
      else {
        settle(await confirm(c.id, accept));
        if (accept && (c.op === "call" || c.op === "element")) currentView()?.refresh?.([]);
      }
      await sync();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setAnswering(false);
    }
  };

  const undoFill = async (fill: Fill) => {
    await fill.undo();
    setFills((all) => all.filter((f) => f.id !== fill.id));
  };

  const undo = async (id: string) => {
    setError(null);
    try {
      const done = await api<Change>(`/view-assistant/actions/${id}/undo`, { method: "POST" });
      setChanges((list) => list.map((c) => (c.id === id ? done : c)));
      if (done.status === "undone" && done.record_id) currentView()?.refresh?.([done.record_id]);
      else if (done.status === "undone") currentView()?.refresh?.([]);
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  if (!allows("agent.run")) return null;
  const subtitle = snapshot(path).title;
  return (
    <>
      {!hidden && !open && <CornerOctopus screen working={working} hint={t("view.octopus")} busyText={t("view.working")} onOpen={() => void launch()} />}
      {agent && (
        <AssistantPanel
          key={`${agent.agent_id}-${round}`}
          id={`view-${agent.agent_id}-${round}`}
          subtitle={subtitle}
          assistant={agent}
          start={async () => {
            const turn = ++starts.current;
            const conv = await api<ConversationDetail>("/view-assistant/conversations", { method: "POST", body: { agent_id: agent.agent_id, fresh: fresh.current }, note: "save.conversation" });
            fresh.current = false;
            // panel pokazuje rozmowę z ostatniego wywołania: spóźniona starsza nie może przejąć odbierania działań
            if (turn === starts.current) setConvId(conv.id);
            return conv;
          }}
          send={(conversation, text) => api(`/view-assistant/conversations/${conversation}/messages`, { method: "POST", body: { text, tab: TAB, screen: snapshot(pathRef.current) } })}
          labels={Object.fromEntries(["get", "query", "set", "open", "fill", "save", "delete"].map((x) => [`view_${x}`, t(`view.tool.${x}`)]))}
          empty={t("view.empty")}
          open={open && !hidden}
          onClose={() => setOpen(false)}
          beforeSend={() => Promise.resolve()}
          onActivity={() => void sync().catch(() => undefined)}
          extra={(runId) => <TurnReads turn={turns[runId]} />}
          onWorking={setWorking}
          onSwitch={(conv) => setConvId(conv.id)}
          actions={(_, busy) => (
            <>
              <Button variant="ghost" disabled={busy} aria-label={t("assistant.pick")} title={t("assistant.pick")} onClick={() => setPicking(true)}>
                <ChevronDown size={16} aria-hidden />
              </Button>
              <Button
                variant="ghost"
                disabled={busy}
                aria-label={t("view.new")}
                title={t("view.new")}
                onClick={() => {
                  fresh.current = true;
                  setRound((n) => n + 1);
                }}
              >
                <Plus size={16} aria-hidden />
              </Button>
            </>
          )}
          footer={
            <>
              <Confirms items={confirms} notes={notes} busy={answering} onAnswer={(c, accept) => void answer(c, accept)} />
              <Fills items={fills} onUndo={(f) => void undoFill(f)} />
              <Changes items={changes} onUndo={(id) => void undo(id)} />
              {error && (
                <p role="alert" className="border-t border-border px-3 py-2 text-sm text-danger">
                  {error}
                </p>
              )}
            </>
          }
        />
      )}
      {picking && (
        <AgentPickerDialog
          path={AGENTS}
          value={agent?.agent_id ?? null}
          onClose={() => setPicking(false)}
          onPick={(next) => {
            rememberAgent(screenKey(snapshot(pathRef.current)), next.agent_id);
            setAgent(next);
            setOpen(true);
          }}
        />
      )}
      <Modal open={none} onOpenChange={setNone} title={t("view.none.title")}>
        <p className="text-sm">{error ?? t("view.none")}</p>
      </Modal>
    </>
  );
}
