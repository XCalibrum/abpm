// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Linie na widoku kanwy: zwinięta grupa jednakowych kroków i zwinięta pętla zastępują kroki, na których opiera się
 * linia. `toView` tłumaczy definicję na widok (linia ze środka zwiniętej pętli znika), `toReal` z powrotem.
 */
import type { ProcessSpec } from "./processApi";
import { loopBody, loopPairs } from "./loops";

export function viewMapping(spec: ProcessSpec, groups: readonly { id: string; ids: string[] }[], foldedLoops: ReadonlySet<string>) {
  const member = new Map(groups.flatMap((g) => g.ids.map((x) => [x, g.id] as const)));
  const closed = loopPairs(spec)
    .filter((p) => foldedLoops.has(p.loop.id))
    .map((p) => ({ loop: p.loop.id, end: p.end.id, body: loopBody(spec, p.loop.id) }));
  return {
    /** `null`: linii nie da się pokazać w tym widoku */
    toView(after: string[]): string[] | null {
      const out: string[] = [];
      for (const id of after) {
        const loop = closed.find((c) => c.loop === id || c.end === id || c.body.has(id));
        if (loop && loop.end !== id && loop.loop !== id) return null;
        out.push(loop ? loop.loop : (member.get(id) ?? id));
      }
      return [...new Set(out)];
    },
    toReal(after: string[]): string[] {
      return [...new Set(after.flatMap((id) => closed.find((c) => c.loop === id)?.end ?? groups.find((g) => g.id === id)?.ids ?? [id]))];
    },
  };
}
