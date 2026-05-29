/** Shared utilities for SN15 ORO dashboard */

const Oro = {
  POLL_MS: 10000,
  POLL_RACE_MS: 10000,
  NAV_LIVE_POLL_MS: 2000,
  REG_COST_ALERT_KEY: "sn15-reg-cost-alert-threshold",
  REG_COST_ALERT_POLL_MS: 2000,
  NAV_METRICS_ORDER: ["tao_usd", "alpha", "reg_cost"],
  METRIC_TREND_DEFAULT_HOURS: 6,
  EVAL_POLL_MS: 5000,
  EVAL_CHUNK_SIZE: 12,
  MAX_EVAL_AGENTS: 50,
  SUBMIT_REFRESH_MS: 30000,
  HOTKEYS_KEY: "sn15-my-hotkeys",
  HOTKEY_NAMES_KEY: "sn15-hotkey-names",
  COOLDOWN_MS: 12 * 60 * 60 * 1000,
  _hotkeyRegistry: {},

  $(id) {
    return document.getElementById(id);
  },

  setHtml(id, html) {
    const el = this.$(id);
    if (el) el.innerHTML = html;
    return el;
  },

  setText(id, text) {
    const el = this.$(id);
    if (el) el.textContent = text;
    return el;
  },

  pct(v, d = 1) {
    return `${(v * 100).toFixed(d)}%`;
  },

  score(v, d = 3) {
    if (v == null || Number.isNaN(v)) return "-";
    return Number(v).toFixed(d);
  },

  shortHotkey(h, n = 6) {
    if (!h || h.length <= n * 2 + 3) return h || "";
    return `${h.slice(0, n)}...${h.slice(-n)}`;
  },

  /** Display timestamps in Tokyo time (UTC+9). */
  TIMEZONE: "Asia/Tokyo",

  fmtTime(iso) {
    const ms = this.parseSubmitMs(iso);
    if (ms == null) return "-";
    return new Date(ms).toLocaleString("en-US", {
      timeZone: this.TIMEZONE,
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: true,
    });
  },

  /** Full date/time with seconds (Tokyo) for registration modals. */
  fmtTimeExact(iso) {
    const ms = this.parseSubmitMs(iso);
    if (ms == null) return "-";
    return new Date(ms).toLocaleString("en-US", {
      timeZone: this.TIMEZONE,
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: true,
    });
  },

  /** Compact clock time for agent submit (Tokyo, 24h). */
  fmtSubmitClock(iso) {
    const ms = this.parseSubmitMs(iso);
    if (ms == null) return "—";
    return new Date(ms).toLocaleTimeString("en-GB", {
      timeZone: this.TIMEZONE,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    });
  },

  agentSubmittedAt(agent) {
    return agent?.submitted_at || agent?.status_detail?.submitted_at || null;
  },

  agentSubmitTimeHtml(agent) {
    const iso = this.agentSubmittedAt(agent);
    if (!iso) {
      return '<span class="seg-submitted text-muted" title="Submission time unknown">—</span>';
    }
    const clock = this.fmtSubmitClock(iso);
    const full = this.fmtTimeExact(iso);
    return `<span class="seg-submitted mono" title="Submitted ${this.escape(full)} (Tokyo)">${this.escape(clock)}</span>`;
  },

  escape(s) {
    if (!s) return "";
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  },

  showError(msg) {
    const el = this.$("error-banner");
    if (!el) return;
    if (!msg) {
      el.classList.add("hidden");
      el.textContent = "";
      return;
    }
    el.textContent = msg;
    el.classList.remove("hidden");
  },

  showToast(title, message, opts = {}) {
    const stack = this.$("toast-stack");
    if (!stack) return;
    const type = opts.type || "info";
    const duration = opts.duration ?? 10000;
    const toast = document.createElement("div");
    toast.className = `toast toast--${type}`;
    toast.innerHTML = `
      <span class="toast-icon" aria-hidden="true">${type === "warning" ? "!" : "i"}</span>
      <div class="toast-body">
        <div class="toast-title">${this.escape(title)}</div>
        <div class="toast-message">${this.escape(message)}</div>
      </div>
      <button type="button" class="toast-close" aria-label="Dismiss">×</button>
    `;
    const closeBtn = toast.querySelector(".toast-close");
    const remove = () => {
      if (!toast.isConnected) return;
      toast.classList.add("toast--leaving");
      toast.addEventListener("animationend", () => toast.remove(), { once: true });
      setTimeout(() => toast.remove(), 300);
    };
    closeBtn?.addEventListener("click", remove);
    stack.appendChild(toast);
    if (duration > 0) {
      setTimeout(remove, duration);
    }
  },

  getRegCostAlertThreshold() {
    const raw = localStorage.getItem(this.REG_COST_ALERT_KEY);
    if (raw == null || raw === "") return null;
    const val = Number.parseFloat(raw);
    return Number.isFinite(val) && val > 0 ? val : null;
  },

  setRegCostAlertThreshold(val) {
    if (val == null || !Number.isFinite(val) || val <= 0) {
      localStorage.removeItem(this.REG_COST_ALERT_KEY);
      return;
    }
    localStorage.setItem(this.REG_COST_ALERT_KEY, String(val));
  },

  updateRegCostAlertUI(costTao, threshold) {
    const form = this.$("nav-reg-alert-form");
    const metric = this.$("nav-reg-cost");
    const below = threshold != null && costTao != null && costTao < threshold;
    form?.classList.toggle("nav-reg-alert--triggered", below);
    metric?.classList.toggle("nav-metric-below-threshold", below);
  },

  checkRegCostAlert(costTao) {
    const threshold = this.getRegCostAlertThreshold();
    this.updateRegCostAlertUI(costTao, threshold);
    if (threshold == null || costTao == null) {
      this._regCostAlertArmed = true;
      return;
    }
    const below = costTao < threshold;
    if (below && this._regCostAlertArmed) {
      this._regCostAlertArmed = false;
      this.showToast(
        "Reg cost below threshold",
        `Current ${costTao.toFixed(4)} τ is below your alert at ${threshold.toFixed(4)} τ`,
        { type: "warning", duration: 12000 },
      );
      if (typeof Notification !== "undefined" && Notification.permission === "granted") {
        try {
          new Notification("SN15 reg cost alert", {
            body: `${costTao.toFixed(4)} τ is below ${threshold.toFixed(4)} τ`,
          });
        } catch {
          /* ignore */
        }
      }
    }
    if (!below) {
      this._regCostAlertArmed = true;
    }
  },

  async pollRegCostAlert() {
    try {
      const data = await this.api("/api/registration-cost/sn15");
      const costTao =
        data.registration_cost_tao != null
          ? Number(data.registration_cost_tao)
          : data.registration_cost != null
            ? Number.parseFloat(String(data.registration_cost))
            : null;
      if (Number.isFinite(costTao)) {
        this.checkRegCostAlert(costTao);
      }
    } catch {
      /* keep last armed state */
    }
  },

  initRegCostAlert() {
    if (this._regCostAlertInitDone) return;
    const input = this.$("nav-reg-alert-threshold");
    const form = this.$("nav-reg-alert-form");
    if (!input || !form) return;
    this._regCostAlertInitDone = true;

    this._regCostAlertArmed = true;
    const saved = this.getRegCostAlertThreshold();
    if (saved != null) {
      input.value = String(saved);
    }

    const applyThreshold = () => {
      const val = Number.parseFloat(input.value);
      if (Number.isFinite(val) && val > 0) {
        this.setRegCostAlertThreshold(val);
      } else {
        this.setRegCostAlertThreshold(null);
        input.value = "";
      }
      this._regCostAlertArmed = true;
      void this.pollRegCostAlert();
    };

    form.addEventListener("submit", (e) => {
      e.preventDefault();
      applyThreshold();
      input.blur();
    });
    input.addEventListener("change", applyThreshold);
    input.addEventListener("blur", applyThreshold);

    if (typeof Notification !== "undefined" && Notification.permission === "default") {
      input.addEventListener(
        "focus",
        () => {
          void Notification.requestPermission();
        },
        { once: true },
      );
    }

    void this.pollRegCostAlert();
    setInterval(() => void this.pollRegCostAlert(), this.REG_COST_ALERT_POLL_MS);
  },

  setUpdated(iso) {
    const el = this.$("updated-at");
    if (el) el.textContent = iso ? `Updated ${this.fmtTime(iso)}` : "-";
  },

  setMyQualifierStat(summary) {
    const el = this.$("race-qualifier-stat");
    if (!el) return;
    const total = summary?.hotkey_count ?? 0;
    if (!total) {
      el.textContent = "";
      el.classList.add("hidden");
      return;
    }
    const qualified = summary.qualified_count ?? 0;
    el.textContent = `My qualifiers: ${qualified}/${total}`;
    el.title = "Click to view all qualifying agents";
    el.disabled = qualified === 0;
    el.classList.remove("hidden");
  },

  clearMyQualifierStat() {
    const el = this.$("race-qualifier-stat");
    if (!el) return;
    el.textContent = "";
    el.classList.add("hidden");
  },

  setMyRegStat(summary) {
    const el = this.$("my-reg-stat");
    if (!el) return;
    const total = summary?.hotkey_count ?? 0;
    if (!total) {
      el.textContent = "";
      el.classList.add("hidden");
      return;
    }
    const registered = summary.registered_count ?? 0;
    const deregistered = summary.deregistered_count ?? 0;
    el.textContent = `Registered: ${registered}/${total}`;
    el.title =
      deregistered > 0
        ? `Click to view ${deregistered} deregistered hotkey(s)`
        : "All saved hotkeys are registered on subnet 15";
    el.disabled = deregistered === 0;
    el.classList.remove("hidden");
  },

  clearMyRegStat() {
    const el = this.$("my-reg-stat");
    if (!el) return;
    el.textContent = "";
    el.classList.add("hidden");
  },

  async api(path, options = {}) {
    const res = await fetch(path, { cache: "no-store", ...options });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body.detail || `HTTP ${res.status}`);
    }
    return res.json();
  },

  parseHotkeys(text) {
    if (!text || !String(text).trim()) return [];
    const matches = String(text).match(/5[A-HJ-NP-Za-km-z1-9]{46,48}/g);
    if (matches && matches.length) return matches;
    return String(text)
      .split(/[\n,;]+/)
      .map((h) => h.trim())
      .filter((h) => h.length >= 40);
  },

  getMyHotkeys() {
    const raw = localStorage.getItem(this.HOTKEYS_KEY) || "";
    return this.parseHotkeys(raw);
  },

  saveMyHotkeys(list) {
    const unique = this.mergeHotkeys([], list);
    localStorage.setItem(this.HOTKEYS_KEY, unique.join("\n"));
    return unique;
  },

  getHotkeyNames() {
    try {
      return JSON.parse(localStorage.getItem(this.HOTKEY_NAMES_KEY) || "{}");
    } catch {
      return {};
    }
  },

  async loadHotkeyRegistry() {
    try {
      const data = await this.api("/api/hotkey-registry");
      this._hotkeyRegistry = data.names || {};
    } catch {
      this._hotkeyRegistry = {};
    }
    return this._hotkeyRegistry;
  },

  getHotkeyName(hotkey) {
    if (!hotkey) return "";
    const key = hotkey.toLowerCase();
    if (this._hotkeyRegistry[key]) return this._hotkeyRegistry[key];
    return this.getHotkeyNames()[key] || "";
  },

  setHotkeyName(hotkey, name) {
    const names = this.getHotkeyNames();
    const key = hotkey.toLowerCase();
    const trimmed = (name || "").trim();
    if (trimmed) names[key] = trimmed;
    else delete names[key];
    localStorage.setItem(this.HOTKEY_NAMES_KEY, JSON.stringify(names));
  },

  displayHotkeyName(miner) {
    if (!miner) return "";
    const registry = (miner.registry_name || "").trim();
    if (registry) return registry;
    const local = (this.getHotkeyName(miner.miner_hotkey) || "").trim();
    if (local) return local;
    const chain = (miner.chain_name || "").trim();
    if (chain) return chain;
    return "";
  },

  /** Parse API ISO timestamps as UTC when no timezone suffix is present. */
  parseSubmitMs(iso) {
    if (!iso) return null;
    const s = String(iso).trim();
    if (!s) return null;
    const hasTz = s.endsWith("Z") || /[+-]\d{2}:\d{2}$/.test(s);
    const t = Date.parse(hasTz ? s : `${s}Z`);
    return Number.isNaN(t) ? null : t;
  },

  formatCooldown(msLeft) {
    if (msLeft <= 0) return "POSSIBLE";
    const totalSec = Math.floor(msLeft / 1000);
    const h = Math.floor(totalSec / 3600);
    const m = Math.floor((totalSec % 3600) / 60);
    const s = totalSec % 60;
    return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  },

  cooldownMeta(minerOrMeta) {
    if (!minerOrMeta || typeof minerOrMeta !== "object") return {};
    if ("nextAllowedAt" in minerOrMeta || "canSubmit" in minerOrMeta) {
      return minerOrMeta;
    }
    return {
      nextAllowedAt: minerOrMeta.next_allowed_at,
      canSubmit: minerOrMeta.can_submit,
      cooldownSource: minerOrMeta.cooldown_source,
    };
  },

  cooldownHtml(submitAtIso, meta) {
    const { nextAllowedAt, canSubmit, cooldownSource } = this.cooldownMeta(meta);

    if (canSubmit === true) {
      return '<span class="cooldown-clock cooldown-ready" aria-live="polite" title="ORO server: you may submit now">POSSIBLE</span>';
    }

    const serverEnds = this.parseSubmitMs(nextAllowedAt);
    if (serverEnds != null) {
      const left = serverEnds - Date.now();
      if (left > 0) {
        const label = this.formatCooldown(left);
        const endsTokyo = this.fmtTime(new Date(serverEnds).toISOString());
        const src =
          cooldownSource === "submit_error"
            ? "Recorded from failed submit"
            : "ORO server cooldown (exact)";
        return `<span class="cooldown-clock mono" data-ends-ms="${serverEnds}" aria-live="polite" title="${src} · ends ${endsTokyo} (Tokyo)">${label}</span>`;
      }
      if (canSubmit === false) {
        return '<span class="text-muted" title="ORO cooldown may still be active">Blocked</span>';
      }
    }

    if (canSubmit === false) {
      return '<span class="text-muted" title="ORO server: submit blocked (no end time on record)">Blocked</span>';
    }

    const submitted = this.parseSubmitMs(submitAtIso);
    if (submitted != null) {
      const ends = submitted + this.COOLDOWN_MS;
      const left = ends - Date.now();
      if (left > 0) {
        const label = this.formatCooldown(left);
        const endsTokyo = this.fmtTime(new Date(ends).toISOString());
        return `<span class="cooldown-clock mono" data-submit-ms="${submitted}" aria-live="polite" title="Estimated 12h from last submit (not from ORO server) · ends ${endsTokyo} (Tokyo)">${label}</span>`;
      }
    }

    if (submitted == null) {
      return '<span class="text-muted" title="No cooldown data. Add the hotkey wallet file under SN15_HOTKEYS_DIR, or report a failed oro submit via POST /api/my-miners/report-cooldown">unknown</span>';
    }
    const ends = submitted + this.COOLDOWN_MS;
    const left = ends - Date.now();
    const label = this.formatCooldown(left);
    const ready = left <= 0;
    const cls = ready ? "cooldown-clock cooldown-ready" : "cooldown-clock mono";
    const endsTokyo = this.fmtTime(new Date(ends).toISOString());
    const title = ready
      ? "Estimated cooldown ended (12h guess — confirm with oro submit)"
      : `Estimated 12h from last submit · ends ${endsTokyo} (Tokyo)`;
    return `<span class="${cls}" data-submit-ms="${submitted}" aria-live="polite" title="${title}">${label}</span>`;
  },

  tickCooldownTimers() {
    const now = Date.now();
    document.querySelectorAll(".cooldown-clock[data-ends-ms]").forEach((el) => {
      const ends = Number(el.dataset.endsMs);
      if (!ends) return;
      const left = ends - now;
      el.textContent = this.formatCooldown(left);
      if (left <= 0) {
        el.classList.add("cooldown-ready");
        el.classList.remove("mono");
        el.title = "ORO allows a new submission now";
      } else {
        el.classList.remove("cooldown-ready");
        el.classList.add("mono");
      }
    });
    document.querySelectorAll(".cooldown-clock[data-submit-ms]").forEach((el) => {
      const submitted = Number(el.dataset.submitMs);
      if (!submitted) return;
      const left = submitted + this.COOLDOWN_MS - now;
      el.textContent = this.formatCooldown(left);
      if (left <= 0) {
        el.classList.add("cooldown-ready");
        el.classList.remove("mono");
      } else {
        el.classList.remove("cooldown-ready");
        el.classList.add("mono");
      }
    });
  },

  startCooldownClock() {
    this.tickCooldownTimers();
  },

  mergeHotkeys(existing, incoming) {
    const order = [...existing];
    const seen = new Set(existing.map((h) => h.toLowerCase()));
    for (const h of incoming) {
      const trimmed = h.trim();
      if (!trimmed) continue;
      const key = trimmed.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      order.push(trimmed);
    }
    return order;
  },

  tableHtml(headers, rows, options = {}) {
    const { sortable = false, columnTypes = [], tableClass = "", colgroup = "" } = options;
    const ths = headers.map((h, i) => {
      if (!sortable || columnTypes[i] === "none") {
        const label = h === "" ? '<span class="sr-only">Expand</span>' : h;
        return `<th scope="col">${label}</th>`;
      }
      const type = columnTypes[i] || "text";
      const label = h === "" ? '<span class="sr-only">Expand</span>' : h;
      return `<th scope="col" class="sortable-th" data-col-index="${i}" data-sort-type="${type}" tabindex="0" role="columnheader" aria-sort="none">${label}<span class="sort-icon" aria-hidden="true"></span></th>`;
    });
    const classes = [sortable ? "sortable-table" : "", tableClass].filter(Boolean).join(" ");
    return `<table class="${classes}">${colgroup}<thead><tr>${ths.join("")}</tr></thead><tbody>${rows || "<tr><td colspan='99'>No data</td></tr>"}</tbody></table>`;
  },

  sortTableByColumn(table, colIndex, dir = "ascending", options = {}) {
    const { silent = false } = options;
    const tbody = table?.querySelector("tbody");
    if (!tbody) return;
    const th = table.querySelector(`.sortable-th[data-col-index="${colIndex}"]`);
    const type = th?.dataset.sortType || "text";

    const groups = [];
    let trailingRow = null;
    const children = Array.from(tbody.children);
    for (let i = 0; i < children.length; i++) {
      const row = children[i];
      if (row.classList.contains("agents-more-row")) {
        trailingRow = row;
        continue;
      }
      if (row.classList.contains("miner-detail")) continue;
      const detail =
        children[i + 1]?.classList?.contains("miner-detail") ? children[i + 1] : null;
      groups.push({ main: row, detail });
      if (detail) i += 1;
    }

    groups.sort((a, b) => {
      const av = this._cellSortValue(a.main.cells[colIndex], type);
      const bv = this._cellSortValue(b.main.cells[colIndex], type);
      if (av < bv) return dir === "ascending" ? -1 : 1;
      if (av > bv) return dir === "ascending" ? 1 : -1;
      return 0;
    });

    groups.forEach((g) => {
      tbody.appendChild(g.main);
      if (g.detail) tbody.appendChild(g.detail);
    });
    if (trailingRow) tbody.appendChild(trailingRow);

    table.querySelectorAll(".sortable-th").forEach((t) => {
      t.setAttribute("aria-sort", "none");
    });
    if (th) th.setAttribute("aria-sort", dir);
    if (!silent) {
      table.dispatchEvent(
        new CustomEvent("oro:table-sorted", {
          bubbles: true,
          detail: { colIndex, dir },
        }),
      );
    }
  },

  getTableSortState(table) {
    if (!table) return null;
    const th = table.querySelector(
      '.sortable-th[aria-sort="ascending"], .sortable-th[aria-sort="descending"]',
    );
    if (!th) return null;
    return {
      colIndex: Number(th.dataset.colIndex),
      dir: th.getAttribute("aria-sort"),
    };
  },

  applyTableSortState(table, state) {
    if (!table || state?.colIndex == null || !state.dir) return;
    if (Number.isNaN(Number(state.colIndex))) return;
    this.sortTableByColumn(table, Number(state.colIndex), state.dir, { silent: true });
  },

  captureTableViewState(scope) {
    const root = scope?.querySelector ? scope : document;
    const sortStates = new Map();
    root.querySelectorAll("table.sortable-table").forEach((table, i) => {
      const key = table.id || table.dataset.tableKey || `table-${i}`;
      const state = this.getTableSortState(table);
      if (state) sortStates.set(key, state);
    });
    const scrollEl =
      root.querySelector("#my-miners-table-wrap .scroll") ||
      root.querySelector("#my-miners-table-wrap") ||
      root.querySelector(".scroll.scroll-lg");
    return {
      sortStates,
      scrollTop: scrollEl?.scrollTop ?? 0,
      scrollLeft: scrollEl?.scrollLeft ?? 0,
    };
  },

  restoreTableViewState(scope, viewState, options = {}) {
    if (!viewState) return;
    const { applyDefaultSort = false, defaultSort = { colIndex: 2, dir: "ascending" } } = options;
    const root = scope?.querySelector ? scope : document;
    root.querySelectorAll("table.sortable-table").forEach((table, i) => {
      const key = table.id || table.dataset.tableKey || `table-${i}`;
      const saved = viewState.sortStates?.get(key);
      if (saved) {
        this.applyTableSortState(table, saved);
      } else if (applyDefaultSort && table.classList.contains("miner-table")) {
        this.sortTableByColumn(table, defaultSort.colIndex, defaultSort.dir, { silent: true });
      }
    });
    const scrollEl =
      root.querySelector("#my-miners-table-wrap .scroll") ||
      root.querySelector("#my-miners-table-wrap") ||
      root.querySelector(".scroll.scroll-lg");
    if (scrollEl) {
      scrollEl.scrollTop = viewState.scrollTop ?? 0;
      scrollEl.scrollLeft = viewState.scrollLeft ?? 0;
    }
  },

  initSortableTables(root) {
    const scope = root && root.querySelectorAll ? root : document;
    scope.querySelectorAll("table.sortable-table").forEach((table) => {
      if (table.dataset.sortBound === "1") return;
      table.dataset.sortBound = "1";
      const tbody = table.querySelector("tbody");
      if (!tbody) return;

      table.querySelectorAll(".sortable-th").forEach((th) => {
        th.addEventListener("click", () => {
          const idx = Number(th.dataset.colIndex);
          const current = th.getAttribute("aria-sort");
          const dir = current === "ascending" ? "descending" : "ascending";
          Oro.sortTableByColumn(table, idx, dir);
        });
        th.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            th.click();
          }
        });
      });
    });
  },

  _cellSortValue(cell, type) {
    if (!cell) return type === "num" ? -Infinity : "";
    const raw = cell.getAttribute("data-sort-value");
    if (raw != null && raw !== "") {
      if (type === "num") {
        const n = Number(raw);
        return Number.isNaN(n) ? -Infinity : n;
      }
      return String(raw).toLowerCase();
    }
    const text = (cell.textContent || "").trim();
    if (type === "num") {
      const n = parseFloat(text.replace(/[^0-9.-]/g, ""));
      return Number.isNaN(n) ? -Infinity : n;
    }
    return text.toLowerCase();
  },

  viewSourceButton(agent) {
    const id = agent?.agent_version_id;
    if (!id) return '<span class="text-muted">—</span>';
    const name = agent?.agent_name || "Agent";
    return `<button type="button" class="view-source-btn" data-agent-id="${this.escape(id)}" data-agent-name="${this.escape(name)}">View Source</button>`;
  },

  bindViewSourceButtons(root) {
    const scope = root && root.querySelectorAll ? root : document;
    scope.querySelectorAll(".view-source-btn").forEach((btn) => {
      if (btn.dataset.sourceBound === "1") return;
      btn.dataset.sourceBound = "1";
      btn.addEventListener("click", () => {
        Oro.openSourceModal(btn.dataset.agentId, btn.dataset.agentName);
      });
    });
  },

  async openSourceModal(agentId, agentName) {
    const modal = this.$("source-modal");
    const pre = this.$("source-modal-code");
    const meta = this.$("source-modal-meta");
    if (!modal || !pre || !agentId) return;

    modal.classList.remove("hidden");
    document.body.classList.add("modal-open");
    if (meta) meta.textContent = `${agentName} · loading source…`;
    pre.textContent = "Loading source code…";
    this._sourceCodeCache = "";

    try {
      const data = await this.api(`/api/agent-versions/${agentId}/source`);
      this._sourceCodeCache = data.code || data.message || "No source available";
      if (meta) {
        meta.textContent = data.files
          ? `${agentName} · ${data.files} file(s)`
          : `${agentName}`;
      }
      pre.textContent = this._sourceCodeCache;
    } catch (e) {
      this._sourceCodeCache = "";
      pre.textContent = `Failed to load source: ${e.message}`;
    }
  },

  closeSourceModal() {
    const modal = this.$("source-modal");
    if (modal) modal.classList.add("hidden");
    if (!document.querySelector(".modal:not(.hidden)")) {
      document.body.classList.remove("modal-open");
    }
  },

  /** Close navbar/global modals so page modals (My Miners, etc.) are visible. */
  closeGlobalModals() {
    this.closeMetricTrendModal();
    this.closeSourceModal();
  },

  initSourceModal() {
    const modal = this.$("source-modal");
    if (!modal) return;

    modal.querySelectorAll("[data-close-source]").forEach((el) => {
      el.addEventListener("click", () => this.closeSourceModal());
    });

    const copyBtn = this.$("copy-source-btn");
    if (copyBtn && !copyBtn.dataset.sourceBound) {
      copyBtn.dataset.sourceBound = "1";
      copyBtn.addEventListener("click", async () => {
        if (!this._sourceCodeCache) return;
        try {
          await navigator.clipboard.writeText(this._sourceCodeCache);
          copyBtn.textContent = "Copied!";
          setTimeout(() => {
            copyBtn.textContent = "Copy";
          }, 1500);
        } catch {
          this.showError("Could not copy to clipboard");
        }
      });
    }

    if (!this._sourceEscapeBound) {
      this._sourceEscapeBound = true;
      document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && modal && !modal.classList.contains("hidden")) {
          this.closeSourceModal();
        }
      });
    }
  },

  /** @deprecated Stats panel removed; kept so older cached scripts do not throw. */
  renderRaceStats() {
    return "";
  },

  raceStatusLabel(status) {
    return (status || "").replace(/_/g, " ");
  },

  sortTopAgents(qualifiers, winnerId) {
    const list = [...(qualifiers || [])];
    list.sort((a, b) => {
      const ar = a.race_rank ?? 99999;
      const br = b.race_rank ?? 99999;
      if (ar !== br) return ar - br;
      return (b.race_score ?? 0) - (a.race_score ?? 0);
    });
    if (winnerId) {
      const wi = list.findIndex((q) => q.agent_version_id === winnerId);
      if (wi > 0) {
        const [winner] = list.splice(wi, 1);
        list.unshift(winner);
      }
    }
    return list;
  },

  /**
   * Populate race dropdown. onSelect receives:
   * - number: view race qualifiers/results
   * - "top:N": view top agents for completed race N
   */
  async initRaceSelector(selectId, onSelect, options = {}) {
    const { includeTopAgents = true } = options;
    const select = this.$(selectId);
    if (!select) {
      console.warn(`Race select #${selectId} not found`);
      return { races: [], load: () => {} };
    }

    let races = [];
    try {
      const data = await this.api("/api/races");
      races = data.races || [];
    } catch (err) {
      this.showError(err.message);
      return { races: [], load: () => {} };
    }

    const raceOpts = races
      .map((r) => {
        const tag = r.is_current ? " (current)" : "";
        const status = this.raceStatusLabel(r.status);
        return `<option value="${r.race_number}">Race #${r.race_number}${tag} - ${status}</option>`;
      })
      .join("");

    let topOpts = "";
    if (includeTopAgents) {
      const past = races.filter(
        (r) => !r.is_current && (r.winner_agent_name || r.status === "COMPLETED"),
      );
      if (past.length) {
        topOpts = `<optgroup label="Top agents (past races)">${past
          .map((r) => {
            const winner = r.winner_agent_name
              ? `${r.winner_agent_name} (${this.score(r.winner_score)})`
              : "completed";
            return `<option value="top:${r.race_number}">Race #${r.race_number} top - ${this.escape(winner)}</option>`;
          })
          .join("")}</optgroup>`;
      }
    }

    select.innerHTML = `${raceOpts}${topOpts}`;

    const current = races.find((r) => r.is_current) || races[0];
    if (current) select.value = String(current.race_number);

    const load = () => {
      if (!select) return;
      const v = select.value;
      if (!v) return;
      onSelect(v);
    };
    select.removeEventListener("change", select._oroRaceLoad);
    select._oroRaceLoad = load;
    select.addEventListener("change", load);
    return { races, load };
  },

  setNavMetric(linkId, value, { stale = false } = {}) {
    const el = this.$(linkId);
    if (!el) return;
    const valEl = el.querySelector(".nav-metric-val");
    if (valEl) valEl.textContent = value;
    el.classList.toggle("nav-metric-stale", stale);
  },

  METRIC_TREND: {
    tao_usd: {
      title: "TAO price (USD)",
      unit: "USD",
      unitPrefix: "$",
      places: 2,
      externalUrl: "https://taostats.io/",
      externalLabel: "Taostats",
    },
    alpha: {
      title: "SN15 Alpha price",
      unit: "τ",
      unitPrefix: "",
      places: 4,
      externalUrl: "https://taostats.io/subnets/15/registration",
      externalLabel: "Taostats",
    },
    reg_cost: {
      title: "SN15 Registration cost",
      unit: "τ",
      unitPrefix: "",
      places: 4,
      externalUrl: "https://taostats.io/subnets/15/registration",
      externalLabel: "Taostats",
    },
  },

  _activeMetricTrend: null,
  _navMetricIndex: 0,
  _metricChartState: null,

  fmtMetricValue(v, places = 4) {
    if (v == null || Number.isNaN(v)) return "—";
    return Number(v).toFixed(places).replace(/\.?0+$/, (m) => (m === "." ? "" : m));
  },

  fmtMetricDisplay(v, cfg) {
    const places = cfg?.places ?? 4;
    const text = this.fmtMetricValue(v, places);
    if (text === "—") return text;
    const prefix = cfg?.unitPrefix || "";
    return prefix ? `${prefix}${text}` : `${text} ${cfg?.unit || ""}`.trim();
  },

  navMetricId(metric) {
    if (metric === "tao_usd") return "nav-tao-price";
    if (metric === "alpha") return "nav-alpha-price";
    if (metric === "reg_cost") return "nav-reg-cost";
    return null;
  },

  cycleNavMetric(delta) {
    const order = this.NAV_METRICS_ORDER;
    if (!order.length) return null;
    this._navMetricIndex = (this._navMetricIndex + delta + order.length) % order.length;
    const metric = order[this._navMetricIndex];
    this.highlightNavMetric(metric);
    return metric;
  },

  highlightNavMetric(metric) {
    const order = this.NAV_METRICS_ORDER;
    const idx = order.indexOf(metric);
    if (idx >= 0) this._navMetricIndex = idx;
    for (const m of order) {
      const id = this.navMetricId(m);
      const el = id ? this.$(id) : null;
      if (el) el.classList.toggle("nav-metric-active", m === metric);
    }
  },

  renderMetricTrendChart(svg, points, cfg) {
    if (!svg) return false;
    const W = 640;
    const H = 220;
    const padL = 54;
    const padR = 14;
    const padT = 18;
    const padB = 38;
    const chartW = W - padL - padR;
    const chartH = H - padT - padB;

    if (!points || points.length < 2) {
      svg.innerHTML = "";
      return false;
    }

    const parsed = points
      .map((p) => ({
        t: this.parseSubmitMs(p.t),
        v: Number(p.v),
      }))
      .filter((p) => p.t != null && !Number.isNaN(p.v));
    if (parsed.length < 2) {
      svg.innerHTML = "";
      return false;
    }

    const minT = parsed[0].t;
    const maxT = parsed[parsed.length - 1].t;
    let minV = parsed[0].v;
    let maxV = parsed[0].v;
    for (const p of parsed) {
      if (p.v < minV) minV = p.v;
      if (p.v > maxV) maxV = p.v;
    }
    if (minV === maxV) {
      minV *= 0.999;
      maxV *= 1.001;
    }

    const x = (t) => padL + ((t - minT) / (maxT - minT || 1)) * chartW;
    const y = (v) => padT + chartH - ((v - minV) / (maxV - minV)) * chartH;

    const line = parsed
      .map((p, i) => `${i === 0 ? "M" : "L"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`)
      .join(" ");

    const area = `${line} L${x(maxT).toFixed(1)},${padT + chartH} L${x(minT).toFixed(1)},${padT + chartH} Z`;

    const yMid = (minV + maxV) / 2;
    const grid = [minV, yMid, maxV]
      .map((v) => {
        const yy = y(v).toFixed(1);
        return `<line x1="${padL}" y1="${yy}" x2="${W - padR}" y2="${yy}" class="metric-chart-grid"/>`;
      })
      .join("");

    const labelPlaces = cfg?.places ?? 4;
    const labelPrefix = cfg?.unitPrefix || "";
    const labels = [minV, maxV]
      .map((v) => {
        const yy = y(v).toFixed(1);
        const text = labelPrefix + this.fmtMetricValue(v, labelPlaces);
        return `<text x="${padL - 6}" y="${yy}" class="metric-chart-label" text-anchor="end" dominant-baseline="middle">${text}</text>`;
      })
      .join("");

    const startLabel = new Date(minT).toLocaleString("en-US", {
      timeZone: this.TIMEZONE,
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
    const endLabel = new Date(maxT).toLocaleString("en-US", {
      timeZone: this.TIMEZONE,
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });

    const xAt = (t) => padL + ((t - minT) / (maxT - minT || 1)) * chartW;
    const yAt = (v) => padT + chartH - ((v - minV) / (maxV - minV)) * chartH;

    this._metricChartState = {
      parsed,
      cfg,
      W,
      H,
      padL,
      padT,
      padB,
      xAt,
      yAt,
    };

    svg.innerHTML = `
      ${grid}
      <path class="metric-chart-area" d="${area}"/>
      <path class="metric-chart-line" d="${line}"/>
      ${labels}
      <text x="${padL}" y="${H - 8}" class="metric-chart-axis">${this.escape(startLabel)}</text>
      <text x="${W - padR}" y="${H - 8}" class="metric-chart-axis" text-anchor="end">${this.escape(endLabel)}</text>
      <g class="metric-chart-hover-layer"></g>
    `;
    return true;
  },

  hideMetricChartTooltip() {
    const tooltip = this.$("metric-chart-tooltip");
    if (tooltip) tooltip.classList.add("hidden");
    const layer = this.$("metric-trend-chart")?.querySelector(".metric-chart-hover-layer");
    if (layer) layer.innerHTML = "";
  },

  updateMetricChartTooltip(clientX, clientY) {
    const state = this._metricChartState;
    const wrap = this.$("metric-trend-chart-wrap");
    const svg = this.$("metric-trend-chart");
    const tooltip = this.$("metric-chart-tooltip");
    if (!state || !wrap || !svg || !tooltip) return;

    const rect = svg.getBoundingClientRect();
    if (!rect.width || !rect.height) return;

    const svgX = ((clientX - rect.left) / rect.width) * state.W;
    if (svgX < state.padL || svgX > state.W - 14) {
      this.hideMetricChartTooltip();
      return;
    }

    const { parsed, cfg } = state;
    let nearest = parsed[0];
    let bestDist = Infinity;
    for (const p of parsed) {
      const px = state.xAt(p.t);
      const d = Math.abs(px - svgX);
      if (d < bestDist) {
        bestDist = d;
        nearest = p;
      }
    }

    const px = state.xAt(nearest.t);
    const py = state.yAt(nearest.v);
    const timeLabel = new Date(nearest.t).toLocaleString("en-US", {
      timeZone: this.TIMEZONE,
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
    const valueLabel = this.fmtMetricDisplay(nearest.v, cfg);

    tooltip.textContent = `${valueLabel} · ${timeLabel}`;
    tooltip.classList.remove("hidden");

    const wrapRect = wrap.getBoundingClientRect();
    const left = ((px / state.W) * rect.width + (rect.left - wrapRect.left));
    const top = ((py / state.H) * rect.height + (rect.top - wrapRect.top));
    tooltip.style.left = `${left}px`;
    tooltip.style.top = `${top}px`;

    const layer = svg.querySelector(".metric-chart-hover-layer");
    if (layer) {
      layer.innerHTML = `
        <line class="metric-chart-crosshair" x1="${px.toFixed(1)}" y1="${state.padT}" x2="${px.toFixed(1)}" y2="${state.H - state.padB}"/>
        <circle class="metric-chart-hover-dot" cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="5"/>
      `;
    }
  },

  bindMetricChartTooltip() {
    const wrap = this.$("metric-trend-chart-wrap");
    if (!wrap || wrap.dataset.tooltipBound === "1") return;
    wrap.dataset.tooltipBound = "1";

    wrap.addEventListener("mousemove", (e) => {
      this.updateMetricChartTooltip(e.clientX, e.clientY);
    });
    wrap.addEventListener("mouseleave", () => {
      this.hideMetricChartTooltip();
    });
  },

  activeNavMetric() {
    return this.NAV_METRICS_ORDER[this._navMetricIndex] || this.NAV_METRICS_ORDER[0];
  },

  formatMetricTrendTime(iso) {
    const ms = this.parseSubmitMs(iso);
    if (ms == null) return "—";
    return new Date(ms).toLocaleString("en-US", {
      timeZone: this.TIMEZONE,
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  },

  renderMetricTrendTable(points, cfg) {
    const body = this.$("metric-trend-table-body");
    const wrap = this.$("metric-trend-table-wrap");
    if (!body || !wrap) return;

    if (!points?.length) {
      body.innerHTML = `<tr><td colspan="2" class="hint">No samples in this range yet.</td></tr>`;
      return;
    }

    const rows = [...points]
      .reverse()
      .slice(0, 120)
      .map((p) => {
        const val = this.fmtMetricDisplay(Number(p.v), cfg);
        return `<tr><td>${this.escape(this.formatMetricTrendTime(p.t))}</td><td class="metric-history-val">${this.escape(val)}</td></tr>`;
      })
      .join("");

    body.innerHTML = rows;
  },

  async fetchMetricTrendPoints(metric, hours) {
    const data = await this.api(`/api/metrics/history/${metric}?hours=${hours}`);
    return data.points || [];
  },

  async loadMetricTrend(metric, hours) {
    const cfg = this.METRIC_TREND[metric];
    if (!cfg) return;

    const title = this.$("metric-trend-title");
    const meta = this.$("metric-trend-meta");
    const stats = this.$("metric-trend-stats");
    const external = this.$("metric-trend-external");
    const svg = this.$("metric-trend-chart");
    const empty = this.$("metric-trend-empty");
    const tableBody = this.$("metric-trend-table-body");

    if (title) title.textContent = cfg.title;
    if (meta) meta.textContent = `Loading ${hours}h history…`;
    if (stats) stats.textContent = "";
    if (tableBody) {
      tableBody.innerHTML = `<tr><td colspan="2" class="hint">Loading…</td></tr>`;
    }
    if (external) {
      external.href = cfg.externalUrl;
      external.textContent = cfg.externalLabel;
    }
    if (empty) empty.classList.add("hidden");
    if (svg) svg.innerHTML = "";
    this.hideMetricChartTooltip();
    this._metricChartState = null;

    try {
      let points = await this.fetchMetricTrendPoints(metric, hours);
      let usedHours = hours;

      if (points.length < 2 && hours < 48) {
        for (const fallback of [24, 48]) {
          if (fallback <= hours) continue;
          const wider = await this.fetchMetricTrendPoints(metric, fallback);
          if (wider.length >= points.length) {
            points = wider;
            usedHours = fallback;
          }
          if (points.length >= 2) break;
        }
      }

      this.renderMetricTrendTable(points, cfg);
      const drawn = this.renderMetricTrendChart(svg, points, cfg);

      if (!drawn) {
        if (empty) empty.classList.remove("hidden");
        if (meta) {
          meta.textContent =
            points.length === 0
              ? "No samples yet — leave the dashboard open to collect history."
              : `${points.length} sample(s) in last ${usedHours}h — need at least 2 points for the chart.`;
        }
        this.hideMetricChartTooltip();
        return;
      }

      if (empty) empty.classList.add("hidden");
      this.bindMetricChartTooltip();
      const vals = points.map((p) => Number(p.v));
      const cur = vals[vals.length - 1];
      const low = Math.min(...vals);
      const high = Math.max(...vals);
      const first = vals[0];
      const chg = first ? ((cur - first) / first) * 100 : 0;
      const chgSign = chg >= 0 ? "+" : "";

      if (meta) {
        const rangeNote = usedHours !== hours ? ` (expanded to ${usedHours}h — sparse data)` : "";
        meta.textContent = `${points.length} samples · last ${usedHours}h · ${cfg.unit}${rangeNote}`;
      }
      if (stats) {
        const fmt = (v) => this.fmtMetricDisplay(v, cfg);
        stats.innerHTML = `
          <span><strong>Now</strong> ${fmt(cur)}</span>
          <span><strong>Low</strong> ${fmt(low)}</span>
          <span><strong>High</strong> ${fmt(high)}</span>
          <span><strong>Δ</strong> ${chgSign}${chg.toFixed(2)}%</span>
        `;
      }
    } catch (e) {
      if (meta) meta.textContent = `Failed to load history: ${e.message}`;
      if (empty) empty.classList.remove("hidden");
      if (tableBody) {
        tableBody.innerHTML = `<tr><td colspan="2" class="hint">Could not load history.</td></tr>`;
      }
    }
  },

  openMetricTrendModal(metric, hours = this.METRIC_TREND_DEFAULT_HOURS) {
    const modal = this.$("metric-trend-modal");
    if (!modal || !this.METRIC_TREND[metric]) return;

    this._activeMetricTrend = metric;
    this.highlightNavMetric(metric);
    modal.classList.remove("hidden");
    document.body.classList.add("modal-open");

    const range = this.$("metric-trend-range");
    if (range) range.value = String(hours);
    void this.loadMetricTrend(metric, hours);
  },

  stepMetricTrendModal(delta) {
    const metric = this.cycleNavMetric(delta);
    if (!metric) return;
    const modal = this.$("metric-trend-modal");
    if (!modal || modal.classList.contains("hidden")) {
      this.openMetricTrendModal(metric);
      return;
    }
    this._activeMetricTrend = metric;
    const range = this.$("metric-trend-range");
    const hours = range
      ? Number(range.value) || this.METRIC_TREND_DEFAULT_HOURS
      : this.METRIC_TREND_DEFAULT_HOURS;
    void this.loadMetricTrend(metric, hours);
  },

  closeMetricTrendModal() {
    const modal = this.$("metric-trend-modal");
    if (modal) modal.classList.add("hidden");
    this._activeMetricTrend = null;
    this.hideMetricChartTooltip();
    this._metricChartState = null;
    if (!document.querySelector(".modal:not(.hidden)")) {
      document.body.classList.remove("modal-open");
    }
  },

  initMetricTrendModal() {
    if (this._metricTrendInitDone) return;
    const modal = this.$("metric-trend-modal");
    if (!modal) return;
    this._metricTrendInitDone = true;

    this.bindMetricChartTooltip();

    modal.querySelectorAll("[data-close-metric-trend]").forEach((el) => {
      el.addEventListener("click", () => this.closeMetricTrendModal());
    });

    const range = this.$("metric-trend-range");
    if (range && !range.dataset.metricBound) {
      range.dataset.metricBound = "1";
      range.addEventListener("change", () => {
        if (this._activeMetricTrend) {
          void this.loadMetricTrend(
            this._activeMetricTrend,
            Number(range.value) || this.METRIC_TREND_DEFAULT_HOURS,
          );
        }
      });
    }

    const wrap = document.querySelector(".nav-metrics-wrap");
    if (wrap && !wrap.dataset.metricBound) {
      wrap.dataset.metricBound = "1";
      wrap.addEventListener("click", (e) => {
        const metricBtn = e.target.closest(".nav-metric[data-metric]");
        if (metricBtn) {
          e.preventDefault();
          e.stopPropagation();
          this.openMetricTrendModal(metricBtn.dataset.metric);
          return;
        }
        if (e.target.closest("#nav-metric-prev")) {
          e.preventDefault();
          e.stopPropagation();
          this.cycleNavMetric(-1);
          this.openMetricTrendModal(this.activeNavMetric());
          return;
        }
        if (e.target.closest("#nav-metric-next")) {
          e.preventDefault();
          e.stopPropagation();
          this.cycleNavMetric(1);
          this.openMetricTrendModal(this.activeNavMetric());
        }
      });
    }

    const trendPrev = this.$("metric-trend-prev");
    const trendNext = this.$("metric-trend-next");
    if (trendPrev && !trendPrev.dataset.metricBound) {
      trendPrev.dataset.metricBound = "1";
      trendPrev.addEventListener("click", () => this.stepMetricTrendModal(-1));
    }
    if (trendNext && !trendNext.dataset.metricBound) {
      trendNext.dataset.metricBound = "1";
      trendNext.addEventListener("click", () => this.stepMetricTrendModal(1));
    }

    if (!this._metricEscapeBound) {
      this._metricEscapeBound = true;
      document.addEventListener("keydown", (e) => {
        if (
          e.key === "Escape" &&
          modal &&
          !modal.classList.contains("hidden")
        ) {
          this.closeMetricTrendModal();
        }
      });
    }
  },

  async refreshNavMetricsLive() {
    if (!this.$("nav-metrics")) return;
    const staleFlag = { stale: false };
    try {
      const data = await this.api("/api/nav-metrics/live");
      staleFlag.stale = Boolean(data.stale);

      if (data.tao_price != null) {
        this.setNavMetric("nav-tao-price", data.tao_price, staleFlag);
      } else if (data.tao_price_usd != null) {
        this.setNavMetric(
          "nav-tao-price",
          `$${Number(data.tao_price_usd).toFixed(2)}`,
          staleFlag,
        );
      }

      if (data.alpha_price != null) {
        this.setNavMetric("nav-alpha-price", `${data.alpha_price} τ`, staleFlag);
      }

      if (data.registration_cost != null) {
        this.setNavMetric("nav-reg-cost", `${data.registration_cost} τ`, staleFlag);
      }

      if (data.alpha_page_url) {
        this.METRIC_TREND.alpha.externalUrl = data.alpha_page_url;
      }
      if (data.registration_page_url) {
        this.METRIC_TREND.reg_cost.externalUrl = data.registration_page_url;
      }
      if (data.tao_page_url) {
        this.METRIC_TREND.tao_usd.externalUrl = data.tao_page_url;
      }
    } catch {
      this.setNavMetric("nav-tao-price", "—", { stale: true });
      this.setNavMetric("nav-alpha-price", "—", { stale: true });
      this.setNavMetric("nav-reg-cost", "—", { stale: true });
    }
  },

  startTaostatsMetrics() {
    if (this._navMetricsStarted || !this.$("nav-metrics")) return;
    this._navMetricsStarted = true;
    this.highlightNavMetric(this.NAV_METRICS_ORDER[this._navMetricIndex]);
    void this.refreshNavMetricsLive();
    setInterval(() => void this.refreshNavMetricsLive(), this.NAV_LIVE_POLL_MS);
  },

  /** Poll a page loader every POLL_MS (2s). Returns interval id. */
  startPagePolling(loadFn) {
    void loadFn();
    return setInterval(() => void loadFn(), this.POLL_MS);
  },
};

function bootDashboardCommon() {
  if (bootDashboardCommon.done) return;
  bootDashboardCommon.done = true;
  Oro.initSourceModal();
  Oro.initMetricTrendModal();
  Oro.initRegCostAlert();
  Oro.startTaostatsMetrics();
}

document.addEventListener("DOMContentLoaded", () => {
  Oro.loadHotkeyRegistry();
  Oro.startCooldownClock();
  bootDashboardCommon();
  setInterval(() => Oro.tickCooldownTimers(), 1000);
});

if (document.readyState !== "loading") {
  bootDashboardCommon();
}
