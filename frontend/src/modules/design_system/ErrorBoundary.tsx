// SPDX-License-Identifier: LicenseRef-ABPM
import { Component, type ErrorInfo, type ReactNode } from "react";
import { useT } from "@/shared/i18n";

function Fallback({ onReload, detail }: { onReload: () => void; detail: string }) {
  const t = useT();
  return (
    <div role="alert" className="m-6 space-y-3 rounded-lg border border-danger/60 bg-danger/10 p-4">
      <p className="font-medium">{t("common.crash_title")}</p>
      <p className="text-sm text-muted">{t("common.crash_message")}</p>
      {detail && <pre className="max-h-60 overflow-y-auto overflow-x-hidden whitespace-pre-wrap break-words rounded-md bg-raised p-2 text-xs">{detail}</pre>}
      <button type="button" className="rounded-md bg-raised px-3 py-1.5 text-sm hover:bg-border" onClick={onReload}>
        {t("common.crash_reload")}
      </button>
    </div>
  );
}

/** Błąd renderu (albo ładowania części aplikacji) nie zostawia białego ekranu. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean; detail: string }> {
  state = { failed: false, detail: "" };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Błąd interfejsu", error, info.componentStack);
    // tylko serwer deweloperski: treść błędu od razu na ekranie (w wydaniu zostaje w konsoli)
    if (import.meta.env.DEV) this.setState({ detail: `${String(error.stack ?? error).slice(0, 1500)}\n${(info.componentStack ?? "").slice(0, 800)}` });
  }

  render() {
    return this.state.failed ? <Fallback detail={this.state.detail} onReload={() => window.location.reload()} /> : this.props.children;
  }
}
