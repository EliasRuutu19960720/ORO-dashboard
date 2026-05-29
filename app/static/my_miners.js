(function () {
  const addInput = Oro.$("hotkey-add-input");
  const nameInput = Oro.$("hotkey-name-input");
  const bulkInput = Oro.$("hotkeys-input");
  const chipsEl = Oro.$("hotkey-chips");

  /** In-memory list synced with localStorage */
  let savedHotkeys = Oro.getMyHotkeys();
  /** Latest miners payload (updated after load + enrich) */
  let loadedMiners = [];
  let tablesLoadSeq = 0;
  let qualifiersModalOpen = false;
  let deregisteredModalOpen = false;
  let deregHotkeyModalOpen = false;
  let selectedDeregHotkey = "";
  let hotkeyAgentsModalOpen = false;
  let selectedHotkeyAgents = "";
  let addMinerModalOpen = false;
  let walletPollTimer = null;

  function setWalletTao(el, formattedValue) {
    if (!el) return;
    const sym = el.querySelector(".wallet-tao-symbol");
    const val = formattedValue != null ? formattedValue : "—";
    if (sym) {
      el.replaceChildren(sym, document.createTextNode(` ${val}`));
    } else {
      el.textContent = val === "—" ? "τ —" : `τ ${val}`;
    }
  }

  function renderWalletSummary(data) {
    const root = Oro.$("wallet-summary");
    if (!root) return;
    root.classList.remove("wallet-summary--loading");

    const accountUrl = data?.account_url;
    const balanceLink = Oro.$("wallet-card-balance");
    if (balanceLink && accountUrl) balanceLink.href = accountUrl;

    setWalletTao(Oro.$("wallet-balance-tao"), data?.balance_total ?? null);

    const breakdown = data?.breakdown || {};
    setWalletTao(Oro.$("wallet-alpha-tao"), breakdown.alpha ?? null);

    const changeTaoEl = Oro.$("wallet-change-tao");
    const changeCard = root.querySelector(".wallet-card-change");
    const changeNum = Number(data?.change_24h_tao);
    const hasChange = Number.isFinite(changeNum);

    if (hasChange && data?.change_24h != null) {
      const raw = String(data.change_24h);
      const displayVal = changeNum < 0 && !raw.startsWith("-") ? `-${raw}` : raw;
      setWalletTao(changeTaoEl, displayVal);
    } else if (hasChange) {
      setWalletTao(changeTaoEl, String(changeNum));
    } else {
      setWalletTao(changeTaoEl, null);
    }

    if (changeCard) {
      changeCard.classList.toggle("wallet-card-change--up", hasChange && changeNum >= 0);
      changeCard.classList.toggle("wallet-card-change--down", hasChange && changeNum < 0);
    }
  }

  async function refreshWalletSummary() {
    const root = Oro.$("wallet-summary");
    if (!root) return;
    try {
      const data = await Oro.api("/api/taostats/account");
      renderWalletSummary(data);
    } catch {
      root.classList.add("wallet-summary--loading");
    }
  }

  function startWalletPolling() {
    if (walletPollTimer) clearInterval(walletPollTimer);
    void refreshWalletSummary();
    walletPollTimer = setInterval(() => void refreshWalletSummary(), 60000);
  }

  function stopWalletPolling() {
    if (walletPollTimer) {
      clearInterval(walletPollTimer);
      walletPollTimer = null;
    }
  }

  function otherModalsOpen() {
    return (
      qualifiersModalOpen ||
      deregisteredModalOpen ||
      deregHotkeyModalOpen ||
      hotkeyAgentsModalOpen ||
      addMinerModalOpen
    );
  }

  function hideOtherModals(except) {
    Oro.closeGlobalModals();
    const ids = [
      "qualifiers-modal",
      "deregistered-modal",
      "dereg-hotkey-modal",
      "hotkey-agents-modal",
      "add-miner-modal",
      "metric-trend-modal",
      "source-modal",
    ];
    for (const id of ids) {
      if (id === except) continue;
      Oro.$(id)?.classList.add("hidden");
    }
  }

  const DEREG_MODAL_COLUMNS = [
    "UID",
    "Hotkey name",
    "Hotkey",
    "Agents",
    "Registered",
    "Deregistered",
    "Status",
  ];

  const DEREG_MODAL_SORT_TYPES = [
    "num",
    "text",
    "text",
    "num",
    "text",
    "text",
    "text",
  ];

  const QUALIFIER_MODAL_COLUMNS = [
    "UID",
    "Hotkey name",
    "Hotkey",
    "Rank",
    "Agent",
    "Ver",
    "Final",
    "Race",
    "State",
    "Eval",
    "Status",
    "View source",
    "Version ID",
  ];

  const QUALIFIER_SORT_TYPES = [
    "num",
    "text",
    "text",
    "num",
    "text",
    "num",
    "num",
    "num",
    "text",
    "text",
    "text",
    "none",
    "text",
  ];

  const AGENT_SUB_COLUMNS = [
    "Agent Name",
    "Version",
    "Qualifying Score",
    "Qual Rank",
    "Race Score",
    "Race Rank",
    "View Source",
    "View Agents",
  ];

  const AGENT_SUB_SORT_TYPES = [
    "text",
    "num",
    "num",
    "num",
    "num",
    "num",
    "none",
    "none",
  ];

  const MINER_COL_COUNT = 6;
  const AGENT_COL_COUNT = AGENT_SUB_COLUMNS.length;
  const UNIFIED_COL_COUNT = MINER_COL_COUNT + AGENT_COL_COUNT;

  const UNIFIED_MINER_HEADERS = [
    "Dereg Rank",
    "UID",
    "Emission (α)",
    "Hotkey name",
    "Cooldown",
    "Miner status",
  ];

  const UNIFIED_SORT_TYPES = [
    "num",
    "num",
    "num",
    "text",
    "text",
    "text",
    ...AGENT_SUB_SORT_TYPES,
  ];

  /** Default: highest qualifying score first (agent column index + miner prefix cols). */
  const DEFAULT_MINER_TABLE_SORT = {
    colIndex: MINER_COL_COUNT + AGENT_SUB_COLUMNS.indexOf("Qualifying Score"),
    dir: "descending",
  };

  let minerTableSortLocked = false;
  let minerTableViewState = null;

  function minerTableHost() {
    return Oro.$("my-miners-content");
  }

  function minerTableScrollEl() {
    return document.querySelector("#my-miners-table-wrap");
  }

  function minerMainTable() {
    return document.querySelector("#my-miners-table-wrap table.sortable-table.miner-table");
  }

  function captureMinerTableView() {
    const host = minerTableHost();
    if (!host) return null;
    return Oro.captureTableViewState(host);
  }

  function restoreMinerTableView(viewState, { applyDefaultSort = false } = {}) {
    const host = minerTableHost();
    if (!host || !viewState) return;
    Oro.restoreTableViewState(host, viewState, {
      applyDefaultSort,
      defaultSort: DEFAULT_MINER_TABLE_SORT,
    });
  }

  function updateMinerTableSortHold() {
    const hold = Oro.$("miner-table-sort-hold");
    if (!hold) return;
    hold.classList.toggle("hidden", !minerTableSortLocked);
  }

  function setMinerTableSortLocked(locked) {
    minerTableSortLocked = locked;
    if (locked) {
      minerTableViewState = captureMinerTableView();
    } else {
      minerTableViewState = null;
    }
    updateMinerTableSortHold();
  }

  function shouldApplyDefaultMinerSort(viewState) {
    if (minerTableSortLocked) return false;
    return !viewState?.sortStates?.has("my-miners-main");
  }

  function minerQualScoreForSort(miner) {
    const { primary } = tableDisplayAgents(miner);
    if (!primary) return -1;
    return agentSortMeta(primary).qualScore;
  }

  function keysForMinerTable(miners, hotkeys) {
    const keys = tableHotkeys(miners, hotkeys);
    if (minerTableSortLocked) return keys;
    return [...keys].sort((a, b) => {
      const ma = minerForHotkey(miners, keys, a, 0);
      const mb = minerForHotkey(miners, keys, b, 0);
      return minerQualScoreForSort(mb) - minerQualScoreForSort(ma);
    });
  }

  function enhanceTables(root, options = {}) {
    const { applyDefaultSort = false, viewState = null } = options;
    Oro.initSortableTables(root);
    Oro.bindViewSourceButtons(root);
    const scope = root?.querySelector ? root : document;
    const preserved = viewState || minerTableViewState;
    const useDefault = applyDefaultSort && shouldApplyDefaultMinerSort(preserved);

    Oro.restoreTableViewState(
      scope,
      preserved || { sortStates: new Map(), scrollTop: 0, scrollLeft: 0 },
      {
        applyDefaultSort: useDefault,
        defaultSort: DEFAULT_MINER_TABLE_SORT,
      },
    );

    scope.querySelectorAll("table.agents-subtable.sortable-table").forEach((sub) => {
      const key = sub.id || sub.dataset.tableKey;
      const saved = preserved?.sortStates?.get(key);
      if (saved) {
        Oro.applyTableSortState(sub, saved);
      } else if (!sub.dataset.defaultSortBound) {
        sub.dataset.defaultSortBound = "1";
        const qualCol = AGENT_SUB_COLUMNS.indexOf("Qualifying Score");
        Oro.sortTableByColumn(sub, qualCol, "descending", { silent: true });
      }
    });
  }

  function updateHotkeyBadge() {
    const badge = Oro.$("hotkey-count-badge");
    if (!badge) return;
    if (!savedHotkeys.length) {
      badge.textContent = "No miners added yet — click Add miner";
    } else {
      badge.textContent = `${savedHotkeys.length} hotkey(s) saved`;
    }
  }

  function isDeregistered(miner) {
    return miner?.subnet_registered === false;
  }

  function minerEffectiveSubmitAt(miner) {
    const candidates = [miner?.last_submit_at];
    for (const agent of miner?.agents || []) {
      if (agent.submitted_at) candidates.push(agent.submitted_at);
      if (agent.status_detail?.submitted_at) {
        candidates.push(agent.status_detail.submitted_at);
      }
    }
    let best = null;
    let bestMs = -1;
    for (const iso of candidates) {
      const ms = Oro.parseSubmitMs(iso);
      if (ms != null && ms > bestMs) {
        bestMs = ms;
        best = iso;
      }
    }
    return best;
  }

  function minerCooldownHtml(miner) {
    if (isDeregistered(miner)) {
      return '<span class="text-muted" title="Hotkey is deregistered">—</span>';
    }
    return Oro.cooldownHtml(minerEffectiveSubmitAt(miner), miner);
  }

  function minerHasQualifiedAgent(miner) {
    if (!miner) return false;
    if (miner.has_active_qualifier) return true;
    return qualifiedAgents(miner.agents || []).length > 0;
  }

  function hotkeyNameSortKey(miners, hotkeys, hk) {
    const miner = minerForHotkey(miners, hotkeys, hk, 0);
    return (Oro.displayHotkeyName(miner) || hk || "").toLowerCase();
  }

  /** Hotkeys in the main table: registered, unknown, or deregistered with a qualifier. */
  function tableHotkeys(miners, hotkeys) {
    return hotkeys
      .filter((hk) => {
        const miner = minerForHotkey(miners, hotkeys, hk, 0);
        if (!isDeregistered(miner)) return true;
        return minerHasQualifiedAgent(miner);
      })
      .sort((a, b) =>
        hotkeyNameSortKey(miners, hotkeys, a).localeCompare(
          hotkeyNameSortKey(miners, hotkeys, b),
          undefined,
          { numeric: true, sensitivity: "base" },
        ),
      );
  }

  function deregisteredStripLabel(miner) {
    const custom = Oro.getHotkeyName(miner.miner_hotkey);
    const display = Oro.displayHotkeyName(miner);
    const chain = (miner.chain_name || "").trim();
    const parts = [];
    if (custom) parts.push(custom);
    else if (display && display !== "-") parts.push(display);
    if (chain && !parts.includes(chain)) parts.push(chain);
    if (parts.length) return parts.join(" · ");
    return Oro.shortHotkey(miner.miner_hotkey, 14);
  }

  /** Every saved hotkey that is deregistered on subnet 15. */
  function allDeregisteredMiners(miners, hotkeys) {
    const byHotkey = new Map(
      (miners || []).map((m) => [String(m.miner_hotkey || "").toLowerCase(), m]),
    );
    const rows = [];
    for (const hk of hotkeys || []) {
      const miner = byHotkey.get(String(hk || "").toLowerCase()) || {
        miner_hotkey: hk,
        subnet_registered: false,
        agents: [],
      };
      if (miner.subnet_registered === false) {
        rows.push(miner);
      }
    }
    return rows.sort((a, b) =>
      deregisteredStripLabel(a).localeCompare(deregisteredStripLabel(b), undefined, {
        numeric: true,
        sensitivity: "base",
      }),
    );
  }

  function renderDeregisteredStrip(miners) {
    const strip = Oro.$("deregistered-hotkeys-strip");
    if (!strip) return;
    const main = strip.closest(".my-miners-toolbar-main");
    const deregistered = allDeregisteredMiners(miners, savedHotkeys);
    if (!deregistered.length) {
      strip.classList.add("hidden");
      strip.innerHTML = "";
      main?.classList.add("my-miners-toolbar-dereg--empty");
      return;
    }
    main?.classList.remove("my-miners-toolbar-dereg--empty");
    strip.innerHTML = deregistered
      .map((miner, i) => {
        const name = deregisteredStripLabel(miner);
        const hk = Oro.escape(miner.miner_hotkey || "");
        const title = [name, miner.miner_hotkey].filter(Boolean).join(" — ");
        const qualClass = minerHasQualifiedAgent(miner)
          ? " deregistered-hotkey-name--qualified"
          : "";
        return `<button type="button" class="deregistered-hotkey-name${qualClass}" data-hotkey="${hk}" title="${Oro.escape(title)}">${Oro.escape(name)}</button>`;
      })
      .join("");
    strip.classList.remove("hidden");
  }

  function findMinerByHotkey(hotkey) {
    const key = String(hotkey || "").toLowerCase();
    const found = loadedMiners.find((m) => String(m.miner_hotkey || "").toLowerCase() === key);
    if (found) return found;
    const idx = savedHotkeys.findIndex((hk) => String(hk).toLowerCase() === key);
    if (idx >= 0) {
      return minerForHotkey(loadedMiners, savedHotkeys, savedHotkeys[idx], idx);
    }
    return null;
  }

  function renderDeregisteredHotkeyDetail(miner) {
    const content = Oro.$("dereg-hotkey-modal-content");
    const title = Oro.$("dereg-hotkey-modal-title");
    const meta = Oro.$("dereg-hotkey-modal-meta");
    if (!content || !miner) return;

    const name = Oro.displayHotkeyName(miner);
    if (title) title.textContent = name || Oro.shortHotkey(miner.miner_hotkey, 12);
    if (meta) meta.textContent = miner.miner_hotkey || "";

    const agents = sortedVisibleAgents(miner.agents);
    const agentsHtml = agents.length
      ? `<div class="agents-panel dereg-detail-agents">${agentsSubtableHtml(agents)}</div>`
      : '<p class="hint">No agents on the current leaderboard</p>';

    const registeredAt = miner.hotkey_registered_at
      ? Oro.escape(Oro.fmtTimeExact(miner.hotkey_registered_at))
      : '<span class="text-muted">—</span>';
    const deregisteredAt = miner.deregistered_at
      ? Oro.escape(Oro.fmtTimeExact(miner.deregistered_at))
      : '<span class="text-muted">—</span>';

    content.innerHTML = `
      <section class="dereg-hotkey-detail">
        <dl class="dereg-detail-grid">
          <div><dt>Hotkey name</dt><dd>${Oro.escape(name || "—")}</dd></div>
          <div><dt>Hotkey</dt><dd class="mono">${Oro.escape(miner.miner_hotkey || "—")}</dd></div>
          <div><dt>UID</dt><dd>${minerUidHtml(miner)}</dd></div>
          <div><dt>Coldkey</dt><dd class="mono">${miner.coldkey ? Oro.escape(miner.coldkey) : '<span class="text-muted">—</span>'}</dd></div>
          <div><dt>Status</dt><dd>${registrationStatusCell(miner)}</dd></div>
          <div><dt>Cooldown</dt><dd class="cooldown-cell">${minerCooldownHtml(miner)}</dd></div>
          <div><dt>Registered</dt><dd>${registeredAt}</dd></div>
          <div><dt>Deregistered</dt><dd>${deregisteredAt}</dd></div>
          <div><dt>On leaderboard</dt><dd>${miner.on_leaderboard ? "Yes" : "No"}</dd></div>
          <div><dt>Agents</dt><dd>${agents.length}</dd></div>
        </dl>
        <h3 class="dereg-detail-agents-title">Agents</h3>
        ${agentsHtml}
      </section>`;

    Oro.bindViewSourceButtons(content);
    enhanceTables(content);
    refreshCooldownClocks();
  }

  function renderHotkeyAgentsDetail(miner) {
    const content = Oro.$("hotkey-agents-modal-content");
    const title = Oro.$("hotkey-agents-modal-title");
    const meta = Oro.$("hotkey-agents-modal-meta");
    if (!content || !miner) return;

    const name = Oro.displayHotkeyName(miner);
    if (title) {
      title.textContent = name
        ? `All agents — ${name}`
        : `All agents — ${Oro.shortHotkey(miner.miner_hotkey, 12)}`;
    }
    if (meta) meta.textContent = miner.miner_hotkey || "";

    const all = sortedVisibleAgents(miner.agents);
    const qualified = qualifiedAgents(miner.agents);
    const raceNum = all.find((a) => a.recent_race_number != null)?.recent_race_number;
    const raceLabel = raceNum != null ? ` · recent race #${raceNum}` : "";
    const agentsHtml = all.length
      ? `<div class="agents-panel hotkey-agents-modal-grid">${agentsSubtableHtml(all)}</div>`
      : '<p class="hint">No agents on the current leaderboard</p>';

    content.innerHTML = `
      <section class="hotkey-agents-detail">
        <p class="hint hotkey-agents-summary">
          ${qualified.length} qualifying · ${all.length} total agent(s) on leaderboard${raceLabel}
        </p>
        ${agentsHtml}
      </section>`;

    Oro.bindViewSourceButtons(content);
    enhanceTables(content);
  }

  function openHotkeyAgentsModal(hotkey) {
    const miner = findMinerByHotkey(hotkey);
    if (!miner) return;

    const modal = Oro.$("hotkey-agents-modal");
    if (!modal) return;

    selectedHotkeyAgents = miner.miner_hotkey || hotkey;
    qualifiersModalOpen = false;
    deregisteredModalOpen = false;
    deregHotkeyModalOpen = false;
    addMinerModalOpen = false;
    hideOtherModals("hotkey-agents-modal");

    modal.classList.remove("hidden");
    hotkeyAgentsModalOpen = true;
    document.body.classList.add("modal-open");
    renderHotkeyAgentsDetail(miner);
  }

  function closeHotkeyAgentsModal() {
    const modal = Oro.$("hotkey-agents-modal");
    if (!modal) return;
    modal.classList.add("hidden");
    hotkeyAgentsModalOpen = false;
    selectedHotkeyAgents = "";
    if (!otherModalsOpen()) {
      document.body.classList.remove("modal-open");
    }
  }

  function openDeregisteredHotkeyModal(hotkey) {
    const miner = findMinerByHotkey(hotkey);
    if (!miner || !isDeregistered(miner)) return;

    const modal = Oro.$("dereg-hotkey-modal");
    if (!modal) return;

    selectedDeregHotkey = miner.miner_hotkey || hotkey;
    qualifiersModalOpen = false;
    deregisteredModalOpen = false;
    addMinerModalOpen = false;
    hotkeyAgentsModalOpen = false;
    hideOtherModals("dereg-hotkey-modal");

    modal.classList.remove("hidden");
    deregHotkeyModalOpen = true;
    document.body.classList.add("modal-open");
    renderDeregisteredHotkeyDetail(miner);
  }

  function closeDeregisteredHotkeyModal() {
    const modal = Oro.$("dereg-hotkey-modal");
    if (!modal) return;
    modal.classList.add("hidden");
    deregHotkeyModalOpen = false;
    selectedDeregHotkey = "";
    if (!otherModalsOpen()) {
      document.body.classList.remove("modal-open");
    }
  }

  function syncUI() {
    if (!bulkInput || !chipsEl) return;
    bulkInput.value = savedHotkeys.join("\n");
    updateHotkeyBadge();
    chipsEl.innerHTML =
      savedHotkeys.length === 0
        ? '<p class="hint">No hotkeys saved yet. Add one above.</p>'
        : savedHotkeys 
            .map((hk, i) => {
              const label = Oro.getHotkeyName(hk);
              const title = label ? `${label} — ${hk}` : hk;
              return `<span class="hotkey-chip" data-index="${i}">
              <span class="mono" title="${Oro.escape(title)}">${label ? `${Oro.escape(label)} · ` : ""}${Oro.shortHotkey(hk, 10)}</span>
              <button type="button" class="chip-remove" data-index="${i}" aria-label="Remove">×</button>
            </span>`;
            })
            .join("");

    chipsEl.querySelectorAll(".chip-remove").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.dataset.index);
        const hk = savedHotkeys[idx];
        if (hk) Oro.setHotkeyName(hk, "");
        savedHotkeys.splice(idx, 1);
        persist();
        syncUI();
      });
    });
  }

  function persist() {
    Oro.saveMyHotkeys(savedHotkeys);
  }

  function addHotkeys(incoming) {
    const parsed = Oro.parseHotkeys(incoming);
    if (!parsed.length) return 0;
    let label = nameInput ? nameInput.value.trim() : "";
    if (!label && parsed.length === 1) {
      label = Oro.getHotkeyName(parsed[0]);
    }
    if (label && parsed.length === 1) {
      Oro.setHotkeyName(parsed[0], label);
    }
    savedHotkeys = Oro.mergeHotkeys(savedHotkeys, parsed);
    persist();
    syncUI();
    if (nameInput) nameInput.value = "";
    return parsed.length;
  }

  function isAgentEliminated(agent) {
    return Boolean(agent?.eliminated_at || agent?.status_detail?.eliminated_at);
  }

  function visibleAgents(agents) {
    return (agents || []).filter((a) => !isAgentEliminated(a));
  }

  function sortedVisibleAgents(agents) {
    return visibleAgents(agents).sort(
      (a, b) => (a.rank ?? 999999) - (b.rank ?? 999999),
    );
  }

  function qualifiedAgents(agents) {
    return sortedVisibleAgents(agents).filter((a) => a.is_active_qualifier);
  }

  function agentsInRecentRace(agents) {
    return sortedVisibleAgents(agents).filter(
      (a) => a.in_recent_race || a.qual_rank != null || a.recent_race_number != null,
    );
  }

  function tableDisplayAgents(miner) {
    const all = sortedVisibleAgents(miner.agents);
    const qualified = qualifiedAgents(miner.agents);
    const inRace = agentsInRecentRace(miner.agents);
    const displayed = qualified.length ? qualified : inRace;
    const primary = displayed[0] || null;
    const showMore = displayed.length > 0 && all.length > displayed.length;
    return { all, displayed, primary, showMore };
  }

  function statusCell(agent) {
    const parts = [];
    if (agent.is_current_top) parts.push('<span class="badge gold">Top</span>');
    if (agent.is_active_qualifier) parts.push('<span class="badge green">Qualifier</span>');
    if (agent.is_miner_banned) parts.push('<span class="badge red">Banned</span>');
    if (agent.is_discarded) parts.push('<span class="badge">Discarded</span>');
    if (!parts.length) parts.push('<span class="text-muted">—</span>');
    return parts.join(" ");
  }

  function stateCell(agent) {
    if (agent.enrich_error) {
      return `<span class="hint" title="${Oro.escape(agent.enrich_error)}">Error</span>`;
    }
    const st = agent.status_detail;
    if (!st) return '<span class="text-muted">—</span>';
    return `<span title="${Oro.escape(st.state)}">${Oro.escape(st.state)}</span>`;
  }

  function evalCell(agent) {
    const st = agent.status_detail;
    if (!st) return "—";
    return `${st.success_count ?? 0}/${st.required_successes ?? "—"}`;
  }

  function minerForHotkey(miners, registered, hk, index) {
    return (
      miners.find((m) => m.miner_hotkey?.toLowerCase() === hk.toLowerCase()) ||
      miners[index] || {
        miner_hotkey: hk,
        agents: [],
        agent_count: 0,
        on_leaderboard: false,
      }
    );
  }

  const MINER_TABLE_OPTIONS = {
    sortable: true,
    columnTypes: UNIFIED_SORT_TYPES,
    tableClass: "miner-table",
  };

  function statusSegment(agent) {
    const parts = [];
    if (agent.is_active_qualifier) parts.push("Qual");
    if (agent.is_current_top) parts.push("Top");
    if (agent.is_miner_banned) parts.push("Banned");
    if (agent.is_discarded) parts.push("Disc");
    return parts.join(" · ");
  }

  function viewSourceCell(agent) {
    const btn = Oro.viewSourceButton(agent);
    if (!btn.includes("view-source-btn")) return btn;
    return btn
      .replace('class="view-source-btn"', 'class="view-source-btn table-action-btn"')
      .replace(">View Source<", ">Source<");
  }

  function agentNameCell(agent) {
    const name = agent.agent_name || "—";
    return `<span class="agent-name-pill" title="${Oro.escape(name)}">${Oro.escape(name)}</span>`;
  }

  function agentQualifyingScore(agent) {
    return agent.qualifying_score ?? agent.final_score;
  }

  function agentQualRankHtml(agent) {
    const rank = agent.qual_rank;
    const total = agent.qual_rank_total;
    if (rank == null || total == null) {
      return '<span class="text-muted">—</span>';
    }
    const race = agent.recent_race_number;
    const tip = race != null ? `Race #${race} qualifying rank` : "Recent race qualifying rank";
    return `<span class="agent-qual-rank" title="${Oro.escape(tip)}">${rank}/${total}</span>`;
  }

  function agentRaceRankHtml(agent) {
    const rank = agent.race_rank ?? agent.status_detail?.race_rank ?? null;
    const total = agent.race_rank_total ?? agent.qual_rank_total ?? null;
    if (rank == null) {
      return '<span class="text-muted">—</span>';
    }
    const race = agent.recent_race_number;
    const tip =
      race != null
        ? `Race #${race} rank by race score`
        : "Current race rank by race score";
    if (total != null) {
      return `<span class="agent-race-rank" title="${Oro.escape(tip)}">${rank}/${total}</span>`;
    }
    return `<span class="agent-race-rank" title="${Oro.escape(tip)}">${rank}</span>`;
  }

  function agentRowTooltip(agent) {
    const st = agent.status_detail;
    const raceScore = st?.race_score ?? agent.race_score;
    const submittedIso = Oro.agentSubmittedAt(agent);
    return [
      agent.agent_version_id,
      statusSegment(agent),
      st?.state,
      submittedIso ? `Submitted ${Oro.fmtTimeExact(submittedIso)}` : null,
      `Qualifying ${Oro.score(agentQualifyingScore(agent))}`,
      agent.qual_rank != null && agent.qual_rank_total != null
        ? `Qual rank ${agent.qual_rank}/${agent.qual_rank_total}`
        : null,
      agent.race_rank != null && agent.race_rank_total != null
        ? `Race rank ${agent.race_rank}/${agent.race_rank_total}`
        : null,
      `Race ${Oro.score(raceScore)}`,
      `Eval ${evalCell(agent)}`,
    ]
      .filter(Boolean)
      .join(" · ");
  }

  function agentSubtableRow(agent) {
    const st = agent.status_detail;
    const raceScore = st?.race_score ?? agent.race_score;
    const isQual = agent.is_active_qualifier;
    const rowClass = isQual ? "agent-subrow agent-subrow--qual" : "agent-subrow";
    const sort = agentSortMeta(agent);
    return `<tr class="${rowClass}" title="${Oro.escape(agentRowTooltip(agent))}">
      <td class="agent-col-name" data-sort-value="${sort.name}">${agentNameCell(agent)}</td>
      <td class="agent-col-ver" data-sort-value="${sort.version}">v${agent.version_number}</td>
      <td class="agent-col-qual-score" data-sort-value="${sort.qualScore}">${Oro.score(agentQualifyingScore(agent))}</td>
      <td class="agent-col-qual-rank num" data-sort-value="${sort.qualRank}">${agentQualRankHtml(agent)}</td>
      <td class="agent-col-race-score" data-sort-value="${sort.raceScore}">${Oro.score(raceScore)}</td>
      <td class="agent-col-race-num num" data-sort-value="${sort.raceRank}">${agentRaceRankHtml(agent)}</td>
      <td class="agent-col-src">${viewSourceCell(agent)}</td>
      <td class="agent-col-more"></td>
    </tr>`;
  }

  function agentSortMeta(agent) {
    const st = agent?.status_detail;
    const raceScore = st?.race_score ?? agent?.race_score;
    const qualScore = agentQualifyingScore(agent);
    return {
      name: (agent?.agent_name || "").toLowerCase(),
      version: agent?.version_number ?? 0,
      qualScore: qualScore != null && !Number.isNaN(Number(qualScore)) ? Number(qualScore) : -1,
      qualRank: agent?.qual_rank ?? 999999,
      raceScore: raceScore != null && !Number.isNaN(Number(raceScore)) ? Number(raceScore) : -1,
      raceRank: agent?.race_rank ?? st?.race_rank ?? 999999,
    };
  }

  function agentHeaderCells() {
    return AGENT_SUB_COLUMNS.map((label, i) => {
      const type = AGENT_SUB_SORT_TYPES[i] || "none";
      if (type === "none") {
        return `<th scope="col" class="agent-sub-th">${label}</th>`;
      }
      return `<th scope="col" class="agent-sub-th sortable-th" data-col-index="${i}" data-sort-type="${type}" tabindex="0" role="columnheader" aria-sort="none">${label}<span class="sort-icon" aria-hidden="true"></span></th>`;
    }).join("");
  }

  function agentDataCells(agent, showMore, hotkey) {
    const st = agent.status_detail;
    const raceScore = st?.race_score ?? agent.race_score;
    const hk = Oro.escape(hotkey || "");
    const moreCell = showMore
      ? `<button type="button" class="agents-view-btn table-action-btn" data-hotkey="${hk}">Agents</button>`
      : "";
    const sort = agentSortMeta(agent);
    return `
      <td class="agent-col-name" data-sort-value="${sort.name}">${agentNameCell(agent)}</td>
      <td class="agent-col-ver" data-sort-value="${sort.version}">v${agent.version_number}</td>
      <td class="agent-col-qual-score" data-sort-value="${sort.qualScore}">${Oro.score(agentQualifyingScore(agent))}</td>
      <td class="agent-col-qual-rank num" data-sort-value="${sort.qualRank}">${agentQualRankHtml(agent)}</td>
      <td class="agent-col-race-score" data-sort-value="${sort.raceScore}">${Oro.score(raceScore)}</td>
      <td class="agent-col-race-num num" data-sort-value="${sort.raceRank}">${agentRaceRankHtml(agent)}</td>
      <td class="agent-col-src">${viewSourceCell(agent)}</td>
      <td class="agent-col-more">${moreCell}</td>`;
  }

  function agentsSubtableHtml(agents, options = {}) {
    const { showMore = false, hotkey = "", includeHeader = true } = options;
    const hk = Oro.escape(hotkey);
    const header = includeHeader
      ? `<thead><tr>${agentHeaderCells()}</tr></thead>`
      : "";
    const rows = agents.map(agentSubtableRow).join("");
    const moreRow =
      showMore && includeHeader
        ? `<tr class="agents-more-row">
          <td colspan="${AGENT_SUB_COLUMNS.length}" class="agent-col-more-cell">
            <button type="button" class="agents-view-btn table-action-btn" data-hotkey="${hk}">Agents</button>
          </td>
        </tr>`
        : "";
    return `<table class="agents-subtable sortable-table">
      ${header}
      <tbody>${rows}${moreRow}</tbody>
    </table>`;
  }

  function viewAgentsButton(hotkey) {
    const hk = Oro.escape(hotkey || "");
    return `<button type="button" class="agents-view-btn table-action-btn" data-hotkey="${hk}">Agents</button>`;
  }

  function emptyAgentColumnsHtml(message, hotkey) {
    const msg = Oro.escape(message);
    const spanCols = AGENT_COL_COUNT - 2;
    return `
      <td colspan="${spanCols}" class="agents-cell agents-cell--empty" data-sort-value="-1">
        <span class="agents-empty agents-empty--inline">${msg}</span>
      </td>
      <td class="agent-col-src"><span class="text-muted">—</span></td>
      <td class="agent-col-more">${viewAgentsButton(hotkey)}</td>`;
  }

  function agentsCellsHtml(miner) {
    const { all, displayed, primary } = tableDisplayAgents(miner);
    const hk = miner.miner_hotkey || "";

    if (!all.length) {
      return emptyAgentColumnsHtml("No agents on the current leaderboard", hk);
    }

    if (!primary) {
      return emptyAgentColumnsHtml("No qualifying agents", hk);
    }

    const showViewAgents = all.length > 0;
    return agentDataCells(primary, showViewAgents, hk);
  }

  function unifiedMinerTableHtml(bodyRows) {
    const allHeaders = [...UNIFIED_MINER_HEADERS, ...AGENT_SUB_COLUMNS];
    const head = allHeaders
      .map((label, i) => {
        const type = UNIFIED_SORT_TYPES[i] || "none";
        const sortable = type !== "none";
        if (!sortable) {
          return `<th scope="col">${label}</th>`;
        }
        return `<th scope="col" class="sortable-th" data-col-index="${i}" data-sort-type="${type}" tabindex="0" role="columnheader" aria-sort="none">${label}<span class="sort-icon" aria-hidden="true"></span></th>`;
      })
      .join("");

    const body =
      bodyRows ||
      `<tr><td colspan="${UNIFIED_COL_COUNT}" class="empty-row">No registered miners on subnet 15.</td></tr>`;

    return `<table class="sortable-table miner-table miner-table-unified" data-table-key="my-miners-main">
      <thead><tr class="miner-head-row">${head}</tr></thead>
      <tbody>${body}</tbody>
    </table>`;
  }

  function minerDisplayUid(miner) {
    if (miner?.uid != null && miner.uid !== "") {
      return { uid: miner.uid, last: false };
    }
    if (miner?.last_uid != null && miner.last_uid !== "") {
      return { uid: miner.last_uid, last: true };
    }
    return { uid: null, last: false };
  }

  function minerUidSortValue(miner) {
    const { uid } = minerDisplayUid(miner);
    return uid ?? 999999;
  }

  function minerUidHtml(miner) {
    const { uid, last } = minerDisplayUid(miner);
    if (uid == null) return '<span class="text-muted">—</span>';
    const url = `https://taomarketcap.com/subnets/15/registration?query=${encodeURIComponent(uid)}`;
    const title = last
      ? `Last UID ${uid} (deregistered) — TaoMarketCap SN15 registration`
      : `UID ${uid} — TaoMarketCap SN15 registration`;
    const cls = last ? "miner-uid-link miner-uid-link--last" : "miner-uid-link";
    return `<a href="${url}" target="_blank" rel="noopener noreferrer" class="${cls}" title="${Oro.escape(title)}">${Oro.escape(String(uid))}</a>`;
  }

  function minerRegIndexHtml(miner) {
    const idx = miner?.registration_index;
    const total = miner?.registration_index_total;
    if (idx == null) return '<span class="text-muted">—</span>';
    const url = "https://taomarketcap.com/subnets/15/registration";
    const tip =
      total != null
        ? `#${idx} on TaoMarketCap To be Removed list (${total} registered)`
        : `#${idx} on TaoMarketCap To be Removed list`;
    return `<a href="${url}" target="_blank" rel="noopener noreferrer" class="miner-reg-index-link" title="${Oro.escape(tip)}">${Oro.escape(String(idx))}</a>`;
  }

  function minerRegIndexSortValue(miner) {
    return miner?.registration_index ?? 999999;
  }

  function minerEmissionSortValue(miner) {
    if (miner?.emission_alpha == null) return -1;
    return Number(miner.emission_alpha);
  }

  function minerEmissionHtml(miner) {
    if (miner?.emission == null && miner?.emission_alpha == null) {
      return '<span class="text-muted">—</span>';
    }
    const hk = miner.miner_hotkey || "";
    const url = hk
      ? `https://taostats.io/hotkey/${encodeURIComponent(hk)}#subnet15`
      : "https://taostats.io/subnets/15/metagraph";
    const val = miner.emission ?? String(miner.emission_alpha ?? 0);
    return `<a href="${url}" target="_blank" rel="noopener noreferrer" class="miner-emission-link" title="TaoStats metagraph emission (α)">α ${Oro.escape(val)}</a>`;
  }

  function minerNameCellHtml(miner) {
    const hotkeyTitle = Oro.escape(miner.miner_hotkey || "");
    const name = Oro.displayHotkeyName(miner);
    const sortVal = (name || miner.miner_hotkey || "").toLowerCase();
    const nameHtml = name
      ? `<span class="miner-name">${Oro.escape(name)}</span>`
      : `<span class="miner-name miner-name--missing">—</span>`;
    return { html: nameHtml, sortVal, title: hotkeyTitle };
  }

  function minerRowPrefix(miner) {
    const { html: nameHtml, sortVal, title: hotkeyTitle } = minerNameCellHtml(miner);
    return `
        <td class="miner-col miner-col-reg-index num" data-sort-value="${minerRegIndexSortValue(miner)}">${minerRegIndexHtml(miner)}</td>
        <td class="miner-col miner-col-uid num" data-sort-value="${minerUidSortValue(miner)}">${minerUidHtml(miner)}</td>
        <td class="miner-col miner-col-emission num" data-sort-value="${minerEmissionSortValue(miner)}">${minerEmissionHtml(miner)}</td>
        <td class="miner-col miner-col-name" title="${hotkeyTitle}" data-sort-value="${sortVal}">${nameHtml}</td>
        <td class="miner-col miner-col-cooldown cooldown-cell">${minerCooldownHtml(miner)}</td>
        <td class="miner-col miner-col-status" data-sort-value="${miner.subnet_registered === true ? 1 : miner.subnet_registered === false ? 0 : -1}">${registrationStatusCell(miner)}</td>`;
  }

  function unifiedTableRows(registered, miners) {
    const rows = [];
    registered.forEach((hk, i) => {
      const miner = minerForHotkey(miners, registered, hk, i);
      const hasQualifier = qualifiedAgents(miner.agents).length > 0;
      const inRace = agentsInRecentRace(miner.agents).length > 0;
      let rowClass =
        hasQualifier || inRace ? "my-miner-row my-miner-row--qual" : "my-miner-row";
      if (isDeregistered(miner)) {
        rowClass += " my-miner-row--deregistered";
      }
      rows.push(
        `<tr class="${rowClass}" data-hotkey="${Oro.escape(miner.miner_hotkey)}">${minerRowPrefix(miner)}${agentsCellsHtml(miner)}</tr>`,
      );
    });
    if (!rows.length) {
      return `<tr><td colspan="${UNIFIED_COL_COUNT}" class="empty-row">No miners to show in table.</td></tr>`;
    }
    return rows.join("");
  }

  function patchRowAgentCells(row, miner) {
    const { all, primary } = tableDisplayAgents(miner);
    const hk = miner.miner_hotkey || "";
    const html = primary
      ? agentDataCells(primary, all.length > 0, hk)
      : emptyAgentColumnsHtml(
          all.length ? "No qualifying agents" : "No agents on the current leaderboard",
          hk,
        );
    const temp = document.createElement("tbody");
    temp.innerHTML = `<tr>${html}</tr>`;
    const newCells = temp.querySelector("tr")?.children;
    if (!newCells) return;

    while (row.children.length > MINER_COL_COUNT) {
      row.removeChild(row.lastElementChild);
    }
    for (const cell of newCells) {
      row.appendChild(cell);
    }
  }

  function patchMinerRowCells(row, miner) {
    const regCell = row.querySelector(".miner-col-reg-index");
    if (regCell) {
      regCell.innerHTML = minerRegIndexHtml(miner);
      regCell.setAttribute("data-sort-value", String(minerRegIndexSortValue(miner)));
    }
    const uidCell = row.querySelector(".miner-col-uid");
    if (uidCell) {
      uidCell.innerHTML = minerUidHtml(miner);
      uidCell.setAttribute("data-sort-value", String(minerUidSortValue(miner)));
    }
    const emissionCell = row.querySelector(".miner-col-emission");
    if (emissionCell) {
      emissionCell.innerHTML = minerEmissionHtml(miner);
      emissionCell.setAttribute("data-sort-value", String(minerEmissionSortValue(miner)));
    }
    const nameCell = row.querySelector(".miner-col-name");
    if (nameCell) {
      const { html, sortVal, title } = minerNameCellHtml(miner);
      nameCell.innerHTML = html;
      nameCell.setAttribute("data-sort-value", sortVal);
      nameCell.title = title;
    }
    const statusCell = row.querySelector(".miner-col-status");
    if (statusCell) {
      statusCell.innerHTML = registrationStatusCell(miner);
      statusCell.setAttribute(
        "data-sort-value",
        String(
          miner.subnet_registered === true ? 1 : miner.subnet_registered === false ? 0 : -1,
        ),
      );
    }
    const cooldownCell = row.querySelector(".cooldown-cell");
    if (cooldownCell) {
      cooldownCell.innerHTML = minerCooldownHtml(miner);
    }
    patchRowAgentCells(row, miner);
  }

  function patchUnifiedTableInPlace(miners, hotkeys) {
    const tbody = document.querySelector("#my-miners-table-wrap tbody");
    if (!tbody) return false;

    const keys = tableHotkeys(miners, hotkeys);
    const rows = [...tbody.querySelectorAll("tr[data-hotkey]")];
    if (rows.length !== keys.length) return false;

    const rowByHotkey = new Map(
      rows.map((row) => [String(row.dataset.hotkey || "").toLowerCase(), row]),
    );
    const byHotkey = new Map(
      miners.map((m) => [String(m.miner_hotkey || "").toLowerCase(), m]),
    );

    for (const hk of keys) {
      const row = rowByHotkey.get(hk.toLowerCase());
      const miner =
        byHotkey.get(hk.toLowerCase()) || minerForHotkey(miners, keys, hk, 0);
      if (!row || !miner) return false;
      patchMinerRowCells(row, miner);
    }

    renderDeregisteredStrip(miners);
    Oro.bindViewSourceButtons(tbody);
    refreshCooldownClocks();
    return true;
  }

  function minerTableWalletBarHtml() {
    return `<div id="wallet-summary" class="miner-table-wallet-bar wallet-summary" aria-label="TaoStats wallet summary">
      <a class="wallet-table-stat wallet-card-balance" id="wallet-card-balance" href="https://taostats.io/account/5FpctiJuen1Y12E79A8VU5w6wkZyTfRFoFoCMCdpmHietnw9" target="_blank" rel="noopener noreferrer">
        <span class="wallet-table-stat-label">Balance</span>
        <span class="wallet-tao wallet-tao--balance" id="wallet-balance-tao"><span class="wallet-tao-symbol">τ</span> —</span>
      </a>
      <div class="wallet-table-stat wallet-card-breakdown">
        <span class="wallet-table-stat-label">Breakdown</span>
        <span class="wallet-tao wallet-tao--alpha" id="wallet-alpha-tao"><span class="wallet-tao-symbol">τ</span> —</span>
      </div>
      <div class="wallet-table-stat wallet-card-change">
        <span class="wallet-table-stat-label">24h Change</span>
        <span class="wallet-tao wallet-tao--change" id="wallet-change-tao"><span class="wallet-tao-symbol">τ</span> —</span>
      </div>
    </div>`;
  }

  function renderUnifiedTable(registered, miners) {
    return `<section class="panel my-miners-unified page-fill-panel">
      ${minerTableWalletBarHtml()}
      <div id="miner-table-sort-hold" class="miner-table-sort-hold hidden" aria-live="polite">
        <span>Live updates paused while you sort.</span>
        <button type="button" class="btn btn-sm" id="miner-table-resume-updates">Resume updates</button>
      </div>
      <div class="scroll scroll-lg" id="my-miners-table-wrap">
        ${unifiedMinerTableHtml(unifiedTableRows(registered, miners))}
      </div>
    </section>`;
  }

  function renderUnifiedTableWithState(miners, hotkeys, viewState, { applyDefaultSort = false } = {}) {
    const host = minerTableHost();
    const keys = tableHotkeys(miners, hotkeys);
    if (host) host.innerHTML = renderUnifiedTable(keys, miners);
    renderDeregisteredStrip(miners);
    enhanceTables(host, { viewState, applyDefaultSort });
    updateMinerTableSortHold();
    refreshCooldownClocks();
    void refreshWalletSummary();
  }

  function registrationStatusCell(miner) {
    if (miner.subnet_registered === true) {
      return '<span class="badge green">Registered</span>';
    }
    if (miner.subnet_registered === false) {
      return '<span class="badge red">Deregistered</span>';
    }
    return '<span class="text-muted">—</span>';
  }

  function refreshCooldownClocks() {
    Oro.startCooldownClock();
  }

  function patchMinerMeta(miners) {
    const byHotkey = new Map(
      miners.map((m) => [String(m.miner_hotkey || "").toLowerCase(), m]),
    );
    document.querySelectorAll("#my-miners-table-wrap tr[data-hotkey]").forEach((row) => {
      const miner = byHotkey.get(String(row.dataset.hotkey || "").toLowerCase());
      if (!miner) return;
      const cooldownCell = row.querySelector(".cooldown-cell");
      if (cooldownCell) {
        cooldownCell.innerHTML = minerCooldownHtml(miner);
      }
    });
    if (deregHotkeyModalOpen && selectedDeregHotkey) {
      const miner = byHotkey.get(selectedDeregHotkey.toLowerCase());
      const cooldownCell = Oro.$("dereg-hotkey-modal-content")?.querySelector(".cooldown-cell");
      if (miner && cooldownCell) {
        cooldownCell.innerHTML = minerCooldownHtml(miner);
      }
    }
    refreshCooldownClocks();
  }

  function renderUnifiedTableInto(miners, hotkeys, options = {}) {
    const { applyDefaultSort = !minerTableSortLocked } = options;
    const keys = keysForMinerTable(miners, hotkeys);
    const host = Oro.$("my-miners-content");
    const viewState = captureMinerTableView();
    renderDeregisteredStrip(miners);

    if (minerTableSortLocked && patchUnifiedTableInPlace(miners, hotkeys)) {
      if (viewState) restoreMinerTableView(viewState);
      return;
    }

    const wrap = Oro.$("my-miners-table-wrap");
    if (wrap) {
      wrap.innerHTML = unifiedMinerTableHtml(unifiedTableRows(keys, miners));
      enhanceTables(host, { viewState, applyDefaultSort });
      updateMinerTableSortHold();
      refreshCooldownClocks();
      return;
    }
    if (host) {
      renderUnifiedTableWithState(miners, hotkeys, viewState, { applyDefaultSort });
    }
  }

  function collectAgentIds(miners) {
    const ids = [];
    for (const m of miners) {
      const agents = visibleAgents(m.agents).sort(
        (a, b) => (b.final_score ?? 0) - (a.final_score ?? 0),
      );
      for (const a of agents.slice(0, 5)) {
        if (a.agent_version_id) ids.push(a.agent_version_id);
      }
    }
    return [...new Set(ids)].slice(0, 40);
  }

  function applyEnrichment(miners, byId) {
    for (const m of miners) {
      m.agents = (m.agents || []).map((a) => {
        const enriched = byId[a.agent_version_id];
        if (!enriched) return a;
        return {
          ...enriched,
          qual_rank: a.qual_rank,
          qual_rank_total: a.qual_rank_total,
          race_rank: a.race_rank,
          race_rank_total: a.race_rank_total,
          recent_race_number: a.recent_race_number,
          qualifying_score: a.qualifying_score ?? enriched.qualifying_score,
          race_score: a.race_score ?? enriched.race_score,
          in_recent_race: a.in_recent_race,
        };
      });
    }
  }

  function deregisteredModalRows(miners) {
    if (!miners.length) {
      return `<tr><td colspan="${DEREG_MODAL_COLUMNS.length}" class="empty-row">All saved hotkeys are registered on subnet 15.</td></tr>`;
    }
    return miners
      .map((miner) => {
        const registeredAt = miner.hotkey_registered_at
          ? Oro.escape(Oro.fmtTimeExact(miner.hotkey_registered_at))
          : '<span class="text-muted">—</span>';
        const deregisteredAt = miner.deregistered_at
          ? Oro.escape(Oro.fmtTimeExact(miner.deregistered_at))
          : '<span class="text-muted">—</span>';
        const agentCount = miner.agents?.length ?? miner.agent_count ?? 0;
        return `<tr>
          <td class="num" data-sort-value="${minerUidSortValue(miner)}">${minerUidHtml(miner)}</td>
          <td data-sort-value="${Oro.displayHotkeyName(miner).toLowerCase() || (miner.miner_hotkey || "").toLowerCase()}">${Oro.escape(Oro.displayHotkeyName(miner) || "—")}</td>
          <td class="mono hotkey-cell" title="${Oro.escape(miner.miner_hotkey)}" data-sort-value="${miner.miner_hotkey || ""}">${Oro.escape(miner.miner_hotkey)}</td>
          <td class="num" data-sort-value="${agentCount}">${agentCount}</td>
          <td data-sort-value="${miner.hotkey_registered_at || ""}">${registeredAt}</td>
          <td data-sort-value="${miner.deregistered_at || ""}">${deregisteredAt}</td>
          <td data-sort-value="0">${registrationStatusCell(miner)}</td>
        </tr>`;
      })
      .join("");
  }

  function renderDeregisteredModal() {
    const content = Oro.$("deregistered-modal-content");
    const meta = Oro.$("deregistered-modal-meta");
    if (!content) return;

    const deregistered = allDeregisteredMiners(loadedMiners, savedHotkeys);
    const total = savedHotkeys.length;
    const registered = total - deregistered.length;

    if (meta) {
      meta.textContent = `${deregistered.length} deregistered · ${registered} registered · ${total} total hotkey(s)`;
    }
    content.innerHTML = Oro.tableHtml(
      DEREG_MODAL_COLUMNS,
      deregisteredModalRows(deregistered),
      { sortable: true, columnTypes: DEREG_MODAL_SORT_TYPES },
    );
    enhanceTables(content);
  }

  function openDeregisteredModal() {
    const modal = Oro.$("deregistered-modal");
    if (!modal || !savedHotkeys.length) return;
    qualifiersModalOpen = false;
    addMinerModalOpen = false;
    deregHotkeyModalOpen = false;
    hotkeyAgentsModalOpen = false;
    hideOtherModals("deregistered-modal");
    modal.classList.remove("hidden");
    deregisteredModalOpen = true;
    document.body.classList.add("modal-open");
    renderDeregisteredModal();
  }

  function closeDeregisteredModal() {
    const modal = Oro.$("deregistered-modal");
    if (!modal) return;
    modal.classList.add("hidden");
    deregisteredModalOpen = false;
    if (!otherModalsOpen()) {
      document.body.classList.remove("modal-open");
    }
  }

  function collectQualifiedAgents(miners) {
    const rows = [];
    for (const miner of miners) {
      for (const agent of visibleAgents(miner.agents)) {
        if (agent.is_active_qualifier) {
          rows.push({ miner, agent });
        }
      }
    }
    rows.sort((a, b) => (a.agent.rank ?? 999999) - (b.agent.rank ?? 999999));
    return rows;
  }

  function qualifierModalRows(items) {
    if (!items.length) {
      return `<tr><td colspan="${QUALIFIER_MODAL_COLUMNS.length}" class="empty-row">No qualifying agents among your saved hotkeys.</td></tr>`;
    }
    return items
      .map(({ miner, agent }) => {
        const st = agent.status_detail;
        const raceScore = st?.race_score ?? agent.race_score;
        return `<tr class="row-qualifier">
          <td class="num" data-sort-value="${minerUidSortValue(miner)}">${minerUidHtml(miner)}</td>
          <td data-sort-value="${Oro.displayHotkeyName(miner).toLowerCase() || (miner.miner_hotkey || "").toLowerCase()}">${Oro.escape(Oro.displayHotkeyName(miner) || "—")}</td>
          <td class="mono hotkey-cell" title="${Oro.escape(miner.miner_hotkey)}" data-sort-value="${miner.miner_hotkey || ""}">${Oro.escape(miner.miner_hotkey)}</td>
          <td class="num" data-sort-value="${agent.rank ?? 999999}">#${agent.rank ?? "—"}</td>
          <td data-sort-value="${(agent.agent_name || "").toLowerCase()}"><strong>${Oro.escape(agent.agent_name)}</strong></td>
          <td class="num" data-sort-value="${agent.version_number ?? 0}">v${agent.version_number}</td>
          <td class="num green" data-sort-value="${agent.final_score ?? -1}">${Oro.score(agent.final_score)}</td>
          <td class="num" data-sort-value="${raceScore ?? -1}">${Oro.score(raceScore)}</td>
          <td data-sort-value="${agent.status_detail?.state || ""}">${stateCell(agent)}</td>
          <td class="num" data-sort-value="${agent.status_detail?.success_count ?? 0}">${evalCell(agent)}</td>
          <td>${statusCell(agent)}</td>
          <td>${Oro.viewSourceButton(agent)}</td>
          <td class="mono agent-id" title="${Oro.escape(agent.agent_version_id)}" data-sort-value="${agent.agent_version_id || ""}">${Oro.escape(agent.agent_version_id)}</td>
        </tr>`;
      })
      .join("");
  }

  function renderQualifiersModal() {
    const modal = Oro.$("qualifiers-modal");
    const content = Oro.$("qualifiers-modal-content");
    const meta = Oro.$("qualifiers-modal-meta");
    if (!modal || !content) return;

    const items = collectQualifiedAgents(loadedMiners);
    const hotkeysWithQual = new Set(items.map((x) => x.miner.miner_hotkey.toLowerCase())).size;

    if (meta) {
      meta.textContent = `${items.length} qualifying agent(s) across ${hotkeysWithQual} of your saved hotkey(s)`;
    }
    content.innerHTML = Oro.tableHtml(
      QUALIFIER_MODAL_COLUMNS,
      qualifierModalRows(items),
      { sortable: true, columnTypes: QUALIFIER_SORT_TYPES },
    );
    enhanceTables(content);
  }

  async function openQualifiersModal() {
    const modal = Oro.$("qualifiers-modal");
    if (!modal || !loadedMiners.length) return;

    modal.classList.remove("hidden");
    qualifiersModalOpen = true;
    deregisteredModalOpen = false;
    deregHotkeyModalOpen = false;
    hotkeyAgentsModalOpen = false;
    hideOtherModals("qualifiers-modal");
    document.body.classList.add("modal-open");

    renderQualifiersModal();

    const items = collectQualifiedAgents(loadedMiners);
    if (!items.length) return;

    const ids = [...new Set(items.map(({ agent }) => agent.agent_version_id).filter(Boolean))];
    const controller = new AbortController();
    const enrichTimeout = setTimeout(() => controller.abort(), 20000);
    try {
      const { agents: byId } = await Oro.api("/api/agents/enrich", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ agent_version_ids: ids, include_code: false }),
        signal: controller.signal,
      });
      applyEnrichment(loadedMiners, byId);
    } catch {
      /* keep table rendered with existing data */
    } finally {
      clearTimeout(enrichTimeout);
      if (qualifiersModalOpen) renderQualifiersModal();
    }
  }

  function closeQualifiersModal() {
    const modal = Oro.$("qualifiers-modal");
    if (!modal) return;
    modal.classList.add("hidden");
    qualifiersModalOpen = false;
    if (!otherModalsOpen()) {
      document.body.classList.remove("modal-open");
    }
  }

  function openAddMinerModal() {
    const modal = Oro.$("add-miner-modal");
    if (!modal) return;
    Oro.closeGlobalModals();
    syncUI();
    modal.classList.remove("hidden");
    addMinerModalOpen = true;
    deregisteredModalOpen = false;
    deregHotkeyModalOpen = false;
    qualifiersModalOpen = false;
    hotkeyAgentsModalOpen = false;
    hideOtherModals("add-miner-modal");
    document.body.classList.add("modal-open");
    if (addInput) addInput.focus();
  }

  function closeAddMinerModal() {
    const modal = Oro.$("add-miner-modal");
    if (!modal) return;
    modal.classList.add("hidden");
    addMinerModalOpen = false;
    if (!otherModalsOpen()) {
      document.body.classList.remove("modal-open");
    }
  }

  function initAddMinerModal() {
    const openBtn = Oro.$("open-add-miner");
    if (openBtn) openBtn.addEventListener("click", openAddMinerModal);

    const modal = Oro.$("add-miner-modal");
    if (!modal) return;

    modal.querySelectorAll("[data-close-add-miner]").forEach((el) => {
      el.addEventListener("click", closeAddMinerModal);
    });
  }

  function initQualifiersModal() {
    const statBtn = Oro.$("race-qualifier-stat");
    if (statBtn) {
      statBtn.addEventListener("click", () => {
        if (!statBtn.disabled) void openQualifiersModal();
      });
    }

    const modal = Oro.$("qualifiers-modal");
    if (modal) {
      modal.querySelectorAll("[data-close-modal]").forEach((el) => {
        el.addEventListener("click", closeQualifiersModal);
      });
    }
  }

  function initDeregisteredModal() {
    const regBtn = Oro.$("my-reg-stat");
    if (regBtn) {
      regBtn.addEventListener("click", () => {
        if (!regBtn.disabled) openDeregisteredModal();
      });
    }

    const strip = Oro.$("deregistered-hotkeys-strip");
    if (strip) {
      strip.addEventListener("click", (e) => {
        const btn = e.target.closest(".deregistered-hotkey-name");
        if (!btn?.dataset.hotkey) return;
        openDeregisteredHotkeyModal(btn.dataset.hotkey);
      });
    }

    const listModal = Oro.$("deregistered-modal");
    if (listModal) {
      listModal.querySelectorAll("[data-close-dereg-modal]").forEach((el) => {
        el.addEventListener("click", closeDeregisteredModal);
      });
    }

    const detailModal = Oro.$("dereg-hotkey-modal");
    if (detailModal) {
      detailModal.querySelectorAll("[data-close-dereg-hotkey]").forEach((el) => {
        el.addEventListener("click", closeDeregisteredHotkeyModal);
      });
    }

    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      if (addMinerModalOpen) closeAddMinerModal();
      else if (qualifiersModalOpen) closeQualifiersModal();
      else if (hotkeyAgentsModalOpen) closeHotkeyAgentsModal();
      else if (deregHotkeyModalOpen) closeDeregisteredHotkeyModal();
      else if (deregisteredModalOpen) closeDeregisteredModal();
    });
  }

  function initHotkeyAgentsModal() {
    const host = Oro.$("my-miners-content");
    if (host) {
      host.addEventListener("click", (e) => {
        const btn = e.target.closest(".agents-view-btn");
        if (!btn?.dataset.hotkey) return;
        e.preventDefault();
        openHotkeyAgentsModal(btn.dataset.hotkey);
      });
    }

    const modal = Oro.$("hotkey-agents-modal");
    if (modal) {
      modal.querySelectorAll("[data-close-hotkey-agents]").forEach((el) => {
        el.addEventListener("click", closeHotkeyAgentsModal);
      });
    }
  }

  async function enrichInBackground(miners) {
    const ids = collectAgentIds(miners);
    if (!ids.length) return;
    try {
      const { agents: byId } = await Oro.api("/api/agents/enrich", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ agent_version_ids: ids, include_code: false }),
      });
      applyEnrichment(miners, byId);
      loadedMiners = miners;
      renderUnifiedTableInto(miners, savedHotkeys);
      if (qualifiersModalOpen) renderQualifiersModal();
      if (deregisteredModalOpen) renderDeregisteredModal();
      if (deregHotkeyModalOpen && selectedDeregHotkey) {
        const miner = findMinerByHotkey(selectedDeregHotkey);
        if (miner) renderDeregisteredHotkeyDetail(miner);
      }
      if (hotkeyAgentsModalOpen && selectedHotkeyAgents) {
        const miner = findMinerByHotkey(selectedHotkeyAgents);
        if (miner) renderHotkeyAgentsDetail(miner);
      }
    } catch {
      /* keep fast view if enrich fails */
    }
  }

  async function refreshSubmitTimes() {
    if (!savedHotkeys.length || !loadedMiners.length) return;
    try {
      const data = await Oro.api("/api/my-miners/submit-times", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ hotkeys: savedHotkeys }),
      });
      for (const row of data.miners || []) {
        const miner = loadedMiners.find(
          (m) => m.miner_hotkey?.toLowerCase() === row.miner_hotkey?.toLowerCase(),
        );
        if (miner) {
          if (row.last_submit_at != null && row.last_submit_at !== "") {
            miner.last_submit_at = row.last_submit_at;
          }
          if ("can_submit" in row) miner.can_submit = row.can_submit;
          if (row.next_allowed_at) miner.next_allowed_at = row.next_allowed_at;
          else delete miner.next_allowed_at;
          if (row.cooldown_source) miner.cooldown_source = row.cooldown_source;
        }
      }
      patchMinerMeta(loadedMiners);
    } catch {
      /* ignore background refresh errors */
    }
  }

  function patchRegIndexCells() {
    const byHotkey = new Map(
      loadedMiners.map((m) => [String(m.miner_hotkey || "").toLowerCase(), m]),
    );
    document.querySelectorAll("#my-miners-table-wrap tr[data-hotkey]").forEach((row) => {
      const miner = byHotkey.get(String(row.dataset.hotkey || "").toLowerCase());
      const cell = row.querySelector(".miner-col-reg-index");
      if (!miner || !cell) return;
      const html = minerRegIndexHtml(miner);
      const sortVal = minerRegIndexSortValue(miner);
      if (cell.innerHTML !== html) cell.innerHTML = html;
      cell.setAttribute("data-sort-value", String(sortVal));
    });
  }

  function patchEmissionCells() {
    const byHotkey = new Map(
      loadedMiners.map((m) => [String(m.miner_hotkey || "").toLowerCase(), m]),
    );
    document.querySelectorAll("#my-miners-table-wrap tr[data-hotkey]").forEach((row) => {
      const miner = byHotkey.get(String(row.dataset.hotkey || "").toLowerCase());
      const cell = row.querySelector(".miner-col-emission");
      if (!miner || !cell) return;
      const html = minerEmissionHtml(miner);
      const sortVal = minerEmissionSortValue(miner);
      if (cell.innerHTML !== html) cell.innerHTML = html;
      cell.setAttribute("data-sort-value", String(sortVal));
    });
  }

  async function refreshMetagraphEmissions() {
    if (!savedHotkeys.length || !loadedMiners.length) return;
    try {
      const data = await Oro.api("/api/taostats/metagraph");
      const byHotkey = data.by_hotkey || {};
      let changed = false;
      for (const miner of loadedMiners) {
        const key = String(miner.miner_hotkey || "").toLowerCase();
        const row = byHotkey[key];
        if (!row) {
          if (miner.emission != null || miner.emission_alpha != null) {
            delete miner.emission;
            delete miner.emission_alpha;
            changed = true;
          }
          continue;
        }
        const alpha = row.emission_alpha;
        const formatted = row.emission;
        if (miner.emission !== formatted || miner.emission_alpha !== alpha) {
          miner.emission = formatted;
          miner.emission_alpha = alpha;
          changed = true;
        }
      }
      if (changed) patchEmissionCells();
    } catch {
      /* optional background data */
    }
  }

  async function refreshRegistrationIndex() {
    if (!savedHotkeys.length || !loadedMiners.length) return;
    try {
      const data = await Oro.api("/api/tmc/registration-index");
      const byHotkey = data.by_hotkey || {};
      const total = data.total || 0;
      let changed = false;
      for (const miner of loadedMiners) {
        const key = String(miner.miner_hotkey || "").toLowerCase();
        const idx = byHotkey[key];
        if (idx == null) continue;
        if (miner.registration_index !== idx || miner.registration_index_total !== total) {
          miner.registration_index = idx;
          miner.registration_index_total = total;
          changed = true;
        }
      }
      if (changed) patchRegIndexCells();
    } catch {
      /* keep last known index */
    }
  }

  async function refreshRegistrationTimes() {
    if (!savedHotkeys.length || !loadedMiners.length) return;
    try {
      const data = await Oro.api("/api/my-miners/registration-times", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ hotkeys: savedHotkeys }),
      });
      for (const row of data.miners || []) {
        const miner = loadedMiners.find(
          (m) => m.miner_hotkey?.toLowerCase() === row.miner_hotkey?.toLowerCase(),
        );
        if (!miner) continue;
        if (row.hotkey_registered_at) miner.hotkey_registered_at = row.hotkey_registered_at;
        if (row.deregistered_at) miner.deregistered_at = row.deregistered_at;
        if (row.uid != null) miner.uid = row.uid;
        if (row.last_uid != null) miner.last_uid = row.last_uid;
      }
      if (minerTableSortLocked) {
        patchRegistrationCells(loadedMiners);
      } else {
        renderUnifiedTableInto(loadedMiners, savedHotkeys, { applyDefaultSort: true });
      }
      if (deregisteredModalOpen) renderDeregisteredModal();
      if (deregHotkeyModalOpen && selectedDeregHotkey) {
        const miner = findMinerByHotkey(selectedDeregHotkey);
        if (miner) renderDeregisteredHotkeyDetail(miner);
      }
    } catch {
      /* optional background data */
    }
  }

  function patchRegistrationCells(miners) {
    const byHotkey = new Map(
      miners.map((m) => [String(m.miner_hotkey || "").toLowerCase(), m]),
    );
    document.querySelectorAll("#my-miners-table-wrap tr[data-hotkey]").forEach((row) => {
      const miner = byHotkey.get(String(row.dataset.hotkey || "").toLowerCase());
      if (!miner) return;
      const uidCell = row.querySelector(".miner-col-uid");
      if (uidCell) {
        uidCell.innerHTML = minerUidHtml(miner);
        uidCell.setAttribute("data-sort-value", String(minerUidSortValue(miner)));
      }
      const statusCell = row.querySelector(".miner-col-status");
      if (statusCell) {
        statusCell.innerHTML = registrationStatusCell(miner);
        statusCell.setAttribute(
          "data-sort-value",
          String(
            miner.subnet_registered === true ? 1 : miner.subnet_registered === false ? 0 : -1,
          ),
        );
      }
    });
    renderDeregisteredStrip(miners);
  }

  async function loadTables({ quiet = false } = {}) {
    if (!savedHotkeys.length) {
      Oro.clearMyQualifierStat();
      Oro.clearMyRegStat();
      renderDeregisteredStrip([]);
      Oro.$("my-miners-content").innerHTML =
        '<p class="empty">Click <strong>Add miner</strong> to add your hotkeys.</p>';
      return;
    }

    const contentEl = Oro.$("my-miners-content");
    const hasTable = Boolean(contentEl?.querySelector(".miner-table"));
    const showLoading = !quiet && !hasTable;
    const loadSeq = ++tablesLoadSeq;

    if (showLoading && contentEl) {
      contentEl.innerHTML = '<p class="empty">Loading tables…</p>';
    }

    try {
      const data = await Oro.api("/api/my-miners?enrich=false", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ hotkeys: savedHotkeys }),
      });
      if (loadSeq !== tablesLoadSeq) return;

      Oro.showError(null);
      Oro.setUpdated(data.fetched_at);
      Oro.setMyQualifierStat(data.my_summary);
      Oro.setMyRegStat(data.my_summary);

      const miners = data.miners || [];
      await Oro.loadHotkeyRegistry();
      loadedMiners = miners;
      const viewState = hasTable ? captureMinerTableView() : null;

      if (
        quiet &&
        minerTableSortLocked &&
        hasTable &&
        patchUnifiedTableInPlace(miners, savedHotkeys)
      ) {
        renderDeregisteredStrip(miners);
        if (viewState) restoreMinerTableView(viewState);
        enrichInBackground(miners);
        return;
      }

      const tableKeys = keysForMinerTable(miners, savedHotkeys);

      if (contentEl) {
        contentEl.innerHTML = renderUnifiedTable(tableKeys, miners);
        renderDeregisteredStrip(miners);
        enhanceTables(contentEl, { viewState, applyDefaultSort: true });
        updateMinerTableSortHold();
        refreshCooldownClocks();
        void refreshWalletSummary();
      }

      if (!quiet) enrichInBackground(miners);
      void refreshSubmitTimes();
      void refreshRegistrationTimes();
      void refreshRegistrationIndex();
      void refreshMetagraphEmissions();
      startSubmitRefresh();
      startRegIndexPolling();
      startMetagraphPolling();
    } catch (e) {
      if (loadSeq !== tablesLoadSeq) return;
      Oro.showError(e.message);
      if (!hasTable) {
        Oro.clearMyQualifierStat();
        Oro.clearMyRegStat();
        if (contentEl) {
          contentEl.innerHTML =
            '<p class="empty">Could not load miners. Check the server is running and try again.</p>';
        }
      }
    }
  }

  function saveAllAndLoad() {
    const fromBulk = Oro.parseHotkeys(bulkInput.value);
    savedHotkeys = Oro.mergeHotkeys(savedHotkeys, fromBulk);
    persist();
    syncUI();
    loadTables();
    startMinersPolling();
    startSubmitRefresh();
    startRegIndexPolling();
    startMetagraphPolling();
    closeAddMinerModal();
  }

  function initHotkeyForm() {
    const addBtn = Oro.$("add-hotkey");
    if (addBtn) {
      addBtn.addEventListener("click", () => {
        const n = addHotkeys(addInput.value);
        if (n) {
          addInput.value = "";
          Oro.showError(null);
        } else {
          Oro.showError(
            "Could not parse a valid hotkey. It should start with 5 and be ~48 characters.",
          );
        }
      });
    }

    if (addInput) {
      addInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          Oro.$("add-hotkey")?.click();
        }
      });
    }

    const saveBtn = Oro.$("save-hotkeys");
    if (saveBtn) saveBtn.addEventListener("click", saveAllAndLoad);

    const clearBtn = Oro.$("clear-hotkeys");
    if (clearBtn) {
      clearBtn.addEventListener("click", () => {
        savedHotkeys = [];
        if (addInput) addInput.value = "";
        if (nameInput) nameInput.value = "";
        if (bulkInput) bulkInput.value = "";
        localStorage.removeItem(Oro.HOTKEY_NAMES_KEY);
        persist();
        syncUI();
        Oro.clearMyQualifierStat();
        Oro.clearMyRegStat();
        loadedMiners = [];
        stopMinersPolling();
        closeQualifiersModal();
        closeDeregisteredModal();
        closeDeregisteredHotkeyModal();
        renderDeregisteredStrip([]);
        Oro.$("my-miners-content").innerHTML =
          '<p class="empty">All hotkeys cleared. Click <strong>Add miner</strong> to add hotkeys.</p>';
      });
    }
  }

  function initCooldownReport() {
    document.addEventListener("dblclick", (e) => {
      const cell = e.target.closest(".cooldown-cell");
      const row = cell?.closest("tr[data-hotkey]");
      const hotkey = row?.dataset?.hotkey;
      if (!cell || !hotkey) return;

      const pasted = prompt(
        "Paste the oro submit error, or enter remaining seconds.\n" +
          "Example: Error: Cooldown active. Please wait 32098 seconds",
      );
      if (!pasted?.trim()) return;

      const body = { hotkey };
      const asInt = Number.parseInt(pasted.trim(), 10);
      if (String(asInt) === pasted.trim()) body.remaining_seconds = asInt;
      else body.error_message = pasted.trim();

      void (async () => {
        try {
          const data = await Oro.api("/api/my-miners/report-cooldown", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          });
          const miner = loadedMiners.find(
            (m) => m.miner_hotkey?.toLowerCase() === hotkey.toLowerCase(),
          );
          if (miner) {
            if ("can_submit" in data) miner.can_submit = data.can_submit;
            if (data.next_allowed_at) miner.next_allowed_at = data.next_allowed_at;
            if (data.cooldown_source) miner.cooldown_source = data.cooldown_source;
          }
          patchMinerMeta(loadedMiners);
          Oro.showError(null);
        } catch (err) {
          Oro.showError(err.message || "Could not record cooldown");
        }
      })();
    });
  }

  initAddMinerModal();
  initHotkeyForm();
  initQualifiersModal();
  initDeregisteredModal();
  initHotkeyAgentsModal();
  initMinerTableSortHold();
  initCooldownReport();
  syncUI();
  let submitRefreshTimer = null;
  let minersPollTimer = null;
  let regIndexPollTimer = null;
  let metagraphPollTimer = null;

  function startMetagraphPolling() {
    if (metagraphPollTimer) clearInterval(metagraphPollTimer);
    metagraphPollTimer = setInterval(() => {
      void refreshMetagraphEmissions();
    }, 120000);
  }

  function stopMetagraphPolling() {
    if (metagraphPollTimer) {
      clearInterval(metagraphPollTimer);
      metagraphPollTimer = null;
    }
  }

  function startRegIndexPolling() {
    if (regIndexPollTimer) clearInterval(regIndexPollTimer);
    regIndexPollTimer = setInterval(() => {
      void refreshRegistrationIndex();
    }, 2000);
  }

  function stopRegIndexPolling() {
    if (regIndexPollTimer) {
      clearInterval(regIndexPollTimer);
      regIndexPollTimer = null;
    }
  }

  function startSubmitRefresh() {
    if (submitRefreshTimer) clearInterval(submitRefreshTimer);
    submitRefreshTimer = setInterval(() => {
      void refreshSubmitTimes();
    }, Oro.SUBMIT_REFRESH_MS);
  }

  function startMinersPolling() {
    if (minersPollTimer) clearInterval(minersPollTimer);
    minersPollTimer = setInterval(() => {
      if (!savedHotkeys.length) return;
      if (minerTableSortLocked) {
        void refreshSubmitTimes();
        void refreshRegistrationIndex();
        void refreshMetagraphEmissions();
        return;
      }
      void loadTables({ quiet: true });
    }, Oro.POLL_MS * 3);
  }

  function initMinerTableSortHold() {
    document.addEventListener("oro:table-sorted", (e) => {
      const table = e.target;
      if (!table?.classList?.contains("miner-table")) return;
      if (!table.closest("#my-miners-table-wrap")) return;
      setMinerTableSortLocked(true);
      minerTableViewState = captureMinerTableView();
    });

    document.addEventListener("click", (e) => {
      if (e.target?.id !== "miner-table-resume-updates") return;
      setMinerTableSortLocked(false);
      void loadTables({ quiet: true });
    });
  }

  function stopMinersPolling() {
    if (minersPollTimer) {
      clearInterval(minersPollTimer);
      minersPollTimer = null;
    }
  }

  Oro.loadHotkeyRegistry().then(() => {
    syncUI();
    startWalletPolling();
    if (savedHotkeys.length) {
      loadTables();
      startSubmitRefresh();
      startMinersPolling();
      startRegIndexPolling();
      startMetagraphPolling();
    }
  });
})();
