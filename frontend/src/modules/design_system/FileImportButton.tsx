// SPDX-License-Identifier: LicenseRef-ABPM
import { Upload } from "lucide-react";
import { useRef, type ReactNode } from "react";
import { cn } from "@/shared/cn";
import { useReadOnly } from "./readOnly";

/** Przycisk wyboru pliku JSON: wczytuje go w przeglądarce i oddaje sparsowaną zawartość (błędny plik → `onError`). */
export function FileImportButton({ children, onLoad, onError, className }: { children: ReactNode; onLoad: (data: Record<string, unknown>) => void; onError: (message: string) => void; className?: string }) {
  const input = useRef<HTMLInputElement>(null);
  const readOnly = useReadOnly();
  if (readOnly) return null;
  return (
    <>
      <button type="button" onClick={() => input.current?.click()} className={cn("inline-flex items-center justify-center gap-2 rounded-md border border-border bg-raised px-3 py-1.5 text-sm font-medium hover:border-accent/60", className)}>
        <Upload size={14} aria-hidden />
        {children}
      </button>
      <input
        ref={input}
        type="file"
        accept="application/json,.json"
        className="sr-only"
        tabIndex={-1}
        aria-hidden
        data-testid="import-file"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (!file) return;
          const reader = new FileReader();
          reader.onerror = () => onError("import.bad_file");
          reader.onload = () => {
            try {
              const data = JSON.parse(String(reader.result)) as unknown;
              if (data && typeof data === "object" && !Array.isArray(data)) onLoad(data as Record<string, unknown>);
              else onError("import.bad_file");
            } catch {
              onError("import.bad_file");
            }
          };
          reader.readAsText(file);
        }}
      />
    </>
  );
}
