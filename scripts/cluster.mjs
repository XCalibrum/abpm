// SPDX-License-Identifier: LicenseRef-ABPM
// Dwa węzły API (a/b) za jednym adresem: wymiana kodu bez przerwy w dostępie i bez przerywania pracy agentów.
//
// Przełączenie: nowy węzeł startuje jako „standby” (bez pracy w tle) → czekamy na /api/health → proxy kieruje na niego
// nowy ruch → stary węzeł przestaje budzić przebiegi (demote) i dopracowuje to, co trwa → gdy nic nie trwa (żądania,
// agenci, przebiegi), kończymy go, a nowy przejmuje pracę w tle (promote: wznowienie przerwanych, zegar).
// Ten sam przebieg nigdy nie jest prowadzony przez oba węzły: nowy węzeł zaczyna pracę w tle dopiero po śmierci starego.
//
// Zależności (uruchamianie procesów, HTTP, czas) są wstrzykiwane — testy używają atrap zamiast uvicorn.

export class Cluster {
  /**
   * @param {object} deps
   * @param {(name: string, port: number, role: "primary"|"standby") => {kill: () => void, exited: Promise<number|null>}} deps.spawnNode
   * @param {(port: number) => Promise<{ok: boolean, active_runs?: number, engine_active?: number}|null>} deps.health
   * @param {(port: number, action: "promote"|"demote") => Promise<boolean>} deps.control
   * @param {(port: number) => number} deps.inflight żądania w toku na węźle (z proxy)
   * @param {(ms: number) => Promise<void>} deps.sleep
   * @param {number[]} deps.ports dwa porty wewnętrzne
   */
  constructor({ spawnNode, health, control, inflight, sleep, ports, log = () => {}, healthTimeoutMs = 60_000, drainTimeoutMs = 30 * 60_000, pollMs = 500 }) {
    Object.assign(this, { spawnNode, health, control, inflight, sleep, ports, log, healthTimeoutMs, drainTimeoutMs, pollMs });
    this.nodes = new Map(); // port → {handle, name}
    this.active = null; // port, na który idzie ruch
    this.busy = false;
  }

  /** Port, na który proxy kieruje ruch (null — brak zdrowego węzła). */
  target = () => this.active;

  async waitHealthy(port) {
    const deadline = Date.now() + this.healthTimeoutMs;
    while (Date.now() < deadline) {
      const node = this.nodes.get(port);
      if (!node || node.dead) return false; // proces padł przy starcie
      const h = await this.health(port);
      if (h?.ok) return true;
      await this.sleep(this.pollMs);
    }
    return false;
  }

  launch(port, role) {
    const name = port === this.ports[0] ? "api-a" : "api-b";
    const handle = this.spawnNode(name, port, role);
    const node = { handle, name, dead: false };
    this.nodes.set(port, node);
    handle.exited.then((code) => {
      node.dead = true;
      if (this.active === port) {
        this.log(`${name} zakończył działanie (kod ${code ?? "nieznany"}).`);
        this.active = null; // proxy zwróci 503, dopóki nie wystartuje następny węzeł
      }
    });
    return node;
  }

  /** Pierwszy start: jeden węzeł jako primary. */
  async start() {
    const port = this.ports[0];
    this.launch(port, "primary");
    if (!(await this.waitHealthy(port))) return false;
    this.active = port;
    return true;
  }

  /** Wymiana kodu: uruchamia nowy węzeł obok starego. Zwraca true, gdy ruch jest już na nowym. */
  async rollout() {
    if (this.busy) return false;
    this.busy = true;
    try {
      const old = this.active;
      const next = this.ports.find((p) => p !== old) ?? this.ports[0];
      if (this.nodes.get(next) && !this.nodes.get(next).dead) {
        this.nodes.get(next).handle.kill();
        await this.nodes.get(next).handle.exited;
      }
      this.launch(next, old ? "standby" : "primary");
      if (!(await this.waitHealthy(next))) {
        this.log(`Nowy węzeł nie przeszedł /api/health — zostaje poprzedni.`);
        this.nodes.get(next)?.handle.kill();
        return false;
      }
      this.active = next; // od teraz nowy ruch idzie na nowy węzeł
      if (old === null || old === undefined) {
        await this.control(next, "promote");
        return true;
      }
      await this.control(old, "demote");
      await this.drain(old);
      const oldNode = this.nodes.get(old);
      if (oldNode && !oldNode.dead) {
        oldNode.handle.kill();
        await oldNode.handle.exited;
      }
      await this.control(next, "promote"); // wznawia to, co przerwano, i uruchamia zegar
      return true;
    } finally {
      this.busy = false;
    }
  }

  /** Czeka, aż stary węzeł skończy żądania, uruchomienia agentów i przebiegi (albo minie limit). */
  async drain(port) {
    const deadline = Date.now() + this.drainTimeoutMs;
    let announced = false;
    while (Date.now() < deadline) {
      const node = this.nodes.get(port);
      if (!node || node.dead) return;
      const h = await this.health(port);
      const idle = !h || ((h.active_runs ?? 0) === 0 && (h.engine_active ?? 0) === 0);
      if (idle && this.inflight(port) === 0) return;
      if (!announced) this.log(`Stary węzeł kończy pracę (agenci/żądania w toku) — nie przerywam…`);
      announced = true;
      await this.sleep(this.pollMs);
    }
    this.log("Limit czasu oczekiwania na zakończenie pracy starego węzła — wyłączam go.");
  }

  stopAll() {
    for (const { handle, dead } of this.nodes.values()) if (!dead) handle.kill();
  }
}
