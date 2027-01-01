// SPDX-License-Identifier: LicenseRef-ABPM
import { Boxes } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Alert, Button, Card, ChoiceField, InputField, Modal, ProgressIndicator } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { InterfaceMethodCard } from "./InterfaceMethodCard";
import { fillFrom, undecided, type Binding, type InterfaceSpec, type ObjectInterface, type ObjectMethod, type Suggestions, type TriedInterface } from "./interfaces";
import type { ServiceItem } from "./servicesApi";

/**
 * Okno „Interfejs obiektu zewnętrznego”: przypisanie operacji usługi do metod. Wybór listy podpowiada resztę z adresów
 * operacji i od razu czyta pierwszą stronę, żeby pokazać pola rekordu. Zapis niepełnych przypisań jest dozwolony, ale
 * usługa trafia na listę źródeł dopiero z kompletem.
 */
export function ObjectInterfaceDialog({ svc, methods, edited, onClose, onSaved }: { svc: ServiceItem; methods: ObjectMethod[]; edited: ObjectInterface | null; onClose: () => void; onSaved: (svc: ServiceItem) => void }) {
  const t = useT();
  const [id, setId] = useState(edited?.id ?? null);
  const [spec, setSpec] = useState<InterfaceSpec>(() => ({ name: edited?.name ?? "", key: edited?.key ?? "", methods: edited?.methods ?? {} }));
  const [problems, setProblems] = useState<Record<string, string>>(edited?.problems ?? {});
  const [seen, setSeen] = useState<Suggestions | null>(null);
  const [tried, setTried] = useState<TriedInterface | null>(null);
  const [trying, setTrying] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tryError, setTryError] = useState<string | null>(null);
  const turn = useRef(0);
  const solved = (key: string) => setProblems((all) => Object.fromEntries(Object.entries(all).filter(([k]) => k !== key)));

  const attempt = async (next: InterfaceSpec) => {
    const mine = ++turn.current;
    setTrying(true);
    setTryError(null);
    try {
      const found = await api<TriedInterface>(`/services/${svc.id}/interfaces/try`, { method: "POST", body: { interface: { ...next, name: next.name.trim() || "?" } } });
      if (mine !== turn.current) return;
      setTried(found);
      const names = found.columns.map((c) => c.name);
      setSpec((now) => ({ ...now, key: names.includes(now.key) ? now.key : (found.key[0] ?? "") }));
    } catch (e) {
      if (mine === turn.current) setTryError(humanMessage(e));
    } finally {
      if (mine === turn.current) setTrying(false);
    }
  };

  useEffect(() => {
    let alive = true;
    const turns = turn;
    api<Suggestions>(`/services/${svc.id}/interfaces/suggestions`).then(
      (r) => alive && setSeen(r),
      (e: unknown) => alive && (setSeen({ items: [], guesses: {} }), setError(humanMessage(e))),
    );
    if (edited?.methods.list?.operation) void attempt({ name: edited.name, key: edited.key, methods: edited.methods });
    return () => void ((alive = false), turns.current++);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- tylko przy otwarciu okna
  }, [svc.id]);

  const setMethod = (key: string, bound: Binding) => {
    const changed = bound.operation !== spec.methods[key]?.operation;
    let next = { ...spec, methods: { ...spec.methods, [key]: bound } };
    if (key === "list" && changed && bound.operation) {
      const group = seen?.items.find((g) => g.methods.list?.operation === bound.operation);
      next = { ...next, name: spec.name || group?.name || "", key: "", methods: fillFrom(next.methods, bound.operation, seen) };
      setTried(null);
      void attempt(next);
    }
    setSpec(next);
    solved(key);
  };

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const url = `/services/${svc.id}/interfaces`;
      const known = new Set((svc.interfaces ?? []).map((i) => i.id));
      const saved = await api<ServiceItem>(id ? `${url}/${id}` : url, { method: id ? "PUT" : "POST", body: spec });
      onSaved(saved);
      const mine = saved.interfaces?.find((i) => (id ? i.id === id : !known.has(i.id)));
      if (!mine || mine.ready) return onClose();
      setId(mine.id);
      setProblems(mine.problems);
      setError(t("svc.iface.saved_incomplete"));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const left = methods.filter((m) => undecided(m, spec.methods[m.key])).length;
  const columns = tried?.columns.map((c) => c.name) ?? [];
  return (
    <Modal open onOpenChange={(open) => !open && onClose()} title={t("svc.iface.title")} kicker={svc.name} icon={Boxes}>
      <div className="space-y-4">
        <p className="text-sm text-muted">{t("svc.iface.intro")}</p>
        {error && <Alert>{error}</Alert>}
        {!seen ? (
          <ProgressIndicator active />
        ) : (
          <>
            <InputField label={t("svc.iface.name")} placeholder={t("svc.iface.name.example")} required value={spec.name} onChange={(name) => setSpec({ ...spec, name })} />
            {methods.map((m) => (
              <InterfaceMethodCard key={m.key} method={m} value={spec.methods[m.key] ?? {}} operations={svc.operations ?? []} columns={columns} problem={problems[m.key]} guessOf={(o) => seen.guesses[o]} onChange={(bound) => setMethod(m.key, bound)} />
            ))}
            <Card title={t("svc.iface.key")} info={t("svc.iface.key.info")} collapseKey="service.interface.key" summary={spec.key} invalid={problems.key ? [problems.key] : undefined}>
              <div className="space-y-3">
                <ProgressIndicator active={trying} step={t("svc.iface.trying")} />
                {tryError && <Alert>{tryError}</Alert>}
                {columns.length > 0 && <ChoiceField modal label={t("svc.iface.key")} value={spec.key || null} choices={tried!.columns.map((c) => ({ value: c.name, label: c.name, detail: c.type }))} onChange={(key) => (setSpec({ ...spec, key }), solved("key"))} />}
                {!columns.length && !trying && spec.key && <p className="font-mono text-sm">{spec.key}</p>}
                <Button disabled={!spec.methods.list?.operation} busy={trying} onClick={() => void attempt(spec)}>
                  {t("svc.iface.try")}
                </Button>
              </div>
            </Card>
            <div className="flex flex-wrap items-center gap-3">
              <Button variant="primary" busy={busy} disabled={!spec.name.trim()} onClick={() => void save()}>
                {t("common.save")}
              </Button>
              <p className="text-sm text-muted">{left ? t("svc.iface.left", { left, total: methods.length }) : t("svc.iface.all")}</p>
            </div>
          </>
        )}
      </div>
    </Modal>
  );
}
