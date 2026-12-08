// SPDX-License-Identifier: LicenseRef-ABPM
import type { ReactNode } from "react";

/** Lista błędów nad formularzem (z xbpm `Field.tsx`). */
export function FormErrorSummary({ messages }: { messages: ReactNode[] }) {
  if (!messages.length) return null;
  return (
    <div role="alert" className="rounded-md border border-danger/60 bg-danger/10 px-3 py-2 text-sm">
      <ul className="list-inside list-disc">
        {messages.map((m, i) => (
          <li key={i}>{m}</li>
        ))}
      </ul>
    </div>
  );
}
