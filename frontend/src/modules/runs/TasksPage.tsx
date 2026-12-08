// SPDX-License-Identifier: LicenseRef-ABPM
import { ClipboardCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Card, EmptyState, Page } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { TasksTabs } from "./ResultsPages";
import { repairMeta } from "./RepairTask";
import { TaskForm } from "./TaskForm";
import type { HumanTask } from "./runsApi";

/** Zadanie naprawy startu albo zmiany procesu prowadzi do procesu, reszta do przebiegu. */
function TaskLink({ task }: { task: HumanTask }) {
  const t = useT();
  const meta = repairMeta(task);
  const toProcess = task.kind === "repair_process" || (task.kind === "repair" && meta?.kind === "start");
  if (toProcess) {
    return meta?.process_id ? (
      <Link to={`/processes/${meta.process_id}`} className="text-xs link">
        {t("task.open_process")}
      </Link>
    ) : null;
  }
  return (
    <Link to={`/runs/${task.run_id}`} className="text-xs link">
      {t("task.open_run")}
    </Link>
  );
}

/** Skrzynka zadań człowieka: pytania agentów, wyniki do akceptacji i zadania manualne ze wszystkich przebiegów. */
export function TasksPage() {
  const t = useT();
  const [items, setItems] = useState<HumanTask[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [unread, setUnread] = useState(0);
  const load = useCallback(
    () => {
      void api<{ unread: number }>("/results?limit=1").then((r) => setUnread(r.unread), () => undefined);
      return api<{ items: HumanTask[] }>("/tasks").then(
        (r) => setItems(r.items),
        (e: unknown) => setError(humanMessage(e)),
      );
    },
    [],
  );
  useEffect(() => {
    void load();
    const timer = setInterval(() => void load(), 5000);
    return () => clearInterval(timer);
  }, [load]);

  return (
    <Page title={t("nav.tasks")}>
      <TasksTabs current="open" unread={unread} />
      {error && <Alert>{error}</Alert>}
      {items && items.length === 0 && <EmptyState icon={ClipboardCheck} text={t("empty.tasks")} />}
      {items?.map((task) => (
        <Card
          key={task.id}
          title={task.title}
          actions={<TaskLink task={task} />}
        >
          <TaskForm task={task} onDone={() => void load()} />
        </Card>
      ))}
    </Page>
  );
}
