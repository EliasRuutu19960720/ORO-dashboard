(function () {
  let raceData = null;
  let searchQuery = "";
  let viewMode = "race";
  let currentRaceNumber = null;
  let evaluationsByAgent = {};
  let evaluationsRaceNumber = null;
  let evaluationsRaceId = null;
  let evalLoadQueue = new Set();
  let evalLoading = false;
  let latestRace = { number: null, id: null, status: null };
  let pollTimer = null;
  const RACE_HEADERS = [
    "Rank",
    "Agent",
    "Miner",
    "Race score",
    "Qual score",
    "View source",
    "Evaluating",
  ];
  const RACE_SORT_TYPES = ["num", "text", "text", "num", "num", "none", "none"];
  let evalPollTimer = null;
  let loadingRace = false;
  let loadGeneration = 0;
  let evalRefreshing = false;
  /** @type {Record<string, { progress_percent?: number, agent_version_id?: string }>} */
  let runningEvalByAgent = {};

  function evalTargetRace() {
    return {
      number: latestRace.number ?? raceData?.race?.race_number ?? currentRaceNumber,
      id: latestRace.id ?? raceData?.race?.race_id ?? null,
    };
  }

  function isLiveRace() {
    const status = latestRace.status || raceData?.race?.status || "";
    return /OPEN|RUNNING|IN_PROGRESS/i.test(status);
  }

  function raceEntries() {
    if (!raceData?.qualifiers) return [];
    const q = searchQuery.trim().toLowerCase();
    let list =
      viewMode === "top"
        ? Oro.sortTopAgents(raceData.qualifiers, raceData.race?.winner_agent_version_id)
        : [...raceData.qualifiers];

    if (viewMode !== "top") {
      list.sort((a, b) => {
        const aq = a.qualifying_score ?? -1;
        const bq = b.qualifying_score ?? -1;
        if (bq !== aq) return bq - aq;
        return (b.race_score ?? 0) - (a.race_score ?? 0);
      });
    }

    if (q) {
      list = list.filter(
        (x) =>
          x.agent_name.toLowerCase().includes(q) ||
          x.miner_hotkey.toLowerCase().includes(q),
      );
    }
    return list;
  }

  function agentsForEvaluation(agents) {
    let list = agents.filter((a) => a.agent_version_id);
    list.sort((a, b) => {
      const aq = a.qualifying_score ?? -1;
      const bq = b.qualifying_score ?? -1;
      if (bq !== aq) return bq - aq;
      return (b.race_score ?? 0) - (a.race_score ?? 0);
    });
    return list.slice(0, Oro.MAX_EVAL_AGENTS);
  }

  function normalizeProgressPercent(raw) {
    if (raw == null || raw === "") return null;
    const n = Number(raw);
    if (Number.isNaN(n)) return null;
    let pct = n;
    if (pct > 0 && pct <= 1) pct *= 100;
    return Math.min(100, Math.max(0, pct));
  }

  /** Completion % from evaluated problem cells (pass/fail/eliminated vs pending). */
  function evalPercentFromGrid(evalData) {
    if (!evalData?.categories?.length) return null;
    let done = 0;
    let total = 0;
    for (const cat of evalData.categories) {
      for (const c of cat.cells || []) {
        total += 1;
        const st = c.status || "pending";
        if (st !== "pending" && st !== "empty") done += 1;
      }
    }
    if (!total) return null;
    return (done / total) * 100;
  }

  function evalProgressPercent(agentId, evalData) {
    const apiPct =
      normalizeProgressPercent(evalData?.progress_percent) ??
      normalizeProgressPercent(runningEvalByAgent[agentId]?.progress_percent);
    if (apiPct != null) return apiPct;
    return evalPercentFromGrid(evalData);
  }

  function formatEvalPercent(pct) {
    const n = Number(pct);
    if (Number.isNaN(n)) return "…";
    if (Math.abs(n - Math.round(n)) < 0.0005) return `${Math.round(n)}%`;
    return `${n.toFixed(2)}%`;
  }

  function renderEvalProgressBar(pct, options = {}) {
    const { label = "", indeterminate = false } = options;
    const hasPct = pct != null && !Number.isNaN(Number(pct)) && !indeterminate;
    const exact = hasPct ? Math.min(100, Math.max(0, Number(pct))) : null;
    const display = hasPct ? formatEvalPercent(exact) : label || "…";
    const width = hasPct ? `${exact}%` : "42%";
    const indetClass = !hasPct ? " eval-progress-fill--indeterminate" : "";
    const ariaNow = hasPct ? exact : 0;
    return `<div class="eval-progress-wrap">
      <div class="eval-progress-header">
        <span class="eval-progress-label">${Oro.escape(display)}</span>
      </div>
      <div class="eval-progress-track" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${ariaNow}" aria-label="Evaluation progress ${hasPct ? display : ""}">
        <div class="eval-progress-fill${indetClass}" style="width:${width}"></div>
      </div>
    </div>`;
  }

  function renderEvalGrid(evalData, agentId) {
    const pct = evalProgressPercent(agentId, evalData);
    const loading = !evalData && evalLoadQueue.has(agentId);

    if (loading) {
      return renderEvalProgressBar(pct, {
        label: pct == null ? "Loading…" : undefined,
        indeterminate: pct == null,
      });
    }

    if (evalData?.error) {
      return `<span class="hint" title="${Oro.escape(evalData.error)}">Error</span>`;
    }

    if (pct != null) {
      return renderEvalProgressBar(pct);
    }

    if (evalData?.evaluating || runningEvalByAgent[agentId]) {
      return renderEvalProgressBar(null, { label: "Evaluating…", indeterminate: true });
    }

    if (isLiveRace()) {
      return renderEvalProgressBar(0, { label: "Queued" });
    }

    if (!evalData) {
      return '<span class="hint">No evaluation data</span>';
    }

    return '<span class="hint">—</span>';
  }

  async function syncRunningEvaluations() {
    if (!isLiveRace()) {
      runningEvalByAgent = {};
      return;
    }
    try {
      const data = await Oro.api("/api/evaluations/running");
      const target = evalTargetRace();
      const map = {};
      for (const row of data.running || []) {
        const aid = row.agent_version_id;
        if (!aid) continue;
        if (target.id && row.race_id && row.race_id !== target.id) continue;
        map[aid] = row;
      }
      runningEvalByAgent = map;
    } catch {
      /* keep previous running snapshot */
    }
  }

  function renderEmptyTable(message) {
    Oro.setHtml(
      "race-results-table",
      Oro.tableHtml(
        RACE_HEADERS,
        `<tr><td colspan="7" class="empty-row">${Oro.escape(message)}</td></tr>`,
        { sortable: true, columnTypes: RACE_SORT_TYPES },
      ),
    );
  }

  function render() {
    const tableEl = Oro.$("race-results-table");
    if (!tableEl) return;

    if (!raceData?.race) {
      renderEmptyTable("Select a race to load results.");
      return;
    }

    const r = raceData.race;
    const evalRace = evalTargetRace();
    Oro.setText("race-status-badge", Oro.raceStatusLabel(r.status));

    if (viewMode === "top") {
      Oro.setText(
        "race-meta",
        `Top agents - Race #${r.race_number}${
          r.winner_agent_name
            ? ` - Winner: ${r.winner_agent_name} (${Oro.score(r.winner_score)})`
            : ""
        }`,
      );
    } else {
      const staleNote = raceData.stale ? " (cached)" : "";
      const liveNote = isLiveRace()
        ? ` · Evaluating = latest race #${evalRace.number} (live)`
        : evalRace.number
          ? ` · Evaluating = race #${evalRace.number}`
          : "";
      Oro.setText(
        "race-meta",
        (r.winner_agent_name
          ? `Winner: ${r.winner_agent_name} (${Oro.score(r.winner_score)})`
          : "Race in progress or no winner yet") +
          staleNote +
          liveNote,
      );
    }

    const entries = raceEntries();
    const rows = entries.length
      ? entries
          .map((q, i) => {
            const isWinner = q.agent_version_id === r.winner_agent_version_id;
            const aid = q.agent_version_id;
            const evalData = evaluationsByAgent[aid];
            return `<tr class="${isWinner ? "highlight row-qualifier" : ""}" data-agent-id="${Oro.escape(aid)}">
        <td class="num" data-sort-value="${i + 1}">${i + 1}</td>
        <td data-sort-value="${(q.agent_name || "").toLowerCase()}"><strong>${Oro.escape(q.agent_name)}</strong> v${q.version_number}${isWinner ? " (winner)" : ""}</td>
        <td class="mono" data-sort-value="${q.miner_hotkey || ""}">${Oro.shortHotkey(q.miner_hotkey)}</td>
        <td class="num green" data-sort-value="${q.race_score ?? -1}">${Oro.score(q.race_score)}</td>
        <td class="num" data-sort-value="${q.qualifying_score ?? -1}">${Oro.score(q.qualifying_score)}</td>
        <td>${Oro.viewSourceButton(q)}</td>
        <td class="eval-col">${renderEvalGrid(evalData, aid)}</td>
      </tr>`;
          })
          .join("")
      : `<tr><td colspan="7" class="empty-row">No agents match your search.</td></tr>`;

    const tableHost = Oro.$("race-results-table");
    Oro.setHtml(
      "race-results-table",
      Oro.tableHtml(RACE_HEADERS, rows, { sortable: true, columnTypes: RACE_SORT_TYPES }),
    );
    Oro.initSortableTables(tableHost);
    Oro.bindViewSourceButtons(tableHost);

    Oro.setUpdated(raceData.fetched_at || new Date().toISOString());
    updateEvaluationCells();
  }

  function updateEvaluationCells() {
    document.querySelectorAll("tr[data-agent-id]").forEach((row) => {
      const aid = row.dataset.agentId;
      const cell = row.querySelector(".eval-col");
      if (!aid || !cell) return;
      const html = renderEvalGrid(evaluationsByAgent[aid], aid);
      if (cell.innerHTML !== html) cell.innerHTML = html;
    });
  }

  function markEvalQueue(ids) {
    for (const id of ids) {
      if (id) evalLoadQueue.add(id);
    }
    void syncRunningEvaluations().then(() => updateEvaluationCells());
  }

  function clearEvalQueue(ids) {
    for (const id of ids) {
      evalLoadQueue.delete(id);
    }
  }

  async function loadEvaluations(raceNumber, raceId, agents, { force = false, live = false } = {}) {
    const subset = agentsForEvaluation(agents);
    const ids = subset.map((a) => a.agent_version_id).filter(Boolean);
    if (!ids.length) {
      evaluationsByAgent = {};
      evaluationsRaceNumber = null;
      evaluationsRaceId = null;
      evalLoadQueue.clear();
      return false;
    }

    const raceChanged =
      evaluationsRaceNumber !== raceNumber || evaluationsRaceId !== raceId;
    if (raceChanged) {
      evaluationsByAgent = {};
      evalLoadQueue.clear();
    }

    if (
      !force &&
      !live &&
      !raceChanged &&
      evaluationsRaceNumber === raceNumber &&
      Object.keys(evaluationsByAgent).length
    ) {
      return false;
    }

    evaluationsRaceNumber = raceNumber;
    evaluationsRaceId = raceId;
    let anyUpdated = false;
    evalLoading = true;
    markEvalQueue(ids);

    for (let i = 0; i < ids.length; i += Oro.EVAL_CHUNK_SIZE) {
      const chunk = ids.slice(i, i + Oro.EVAL_CHUNK_SIZE);
      markEvalQueue(chunk);
      try {
        const { evaluations } = await Oro.api("/api/agents/evaluation", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            agent_version_ids: chunk,
            race_number: raceNumber,
            race_id: raceId,
            live: live || force,
          }),
        });
        Object.assign(evaluationsByAgent, evaluations || {});
        clearEvalQueue(chunk);
        anyUpdated = true;
        updateEvaluationCells();
      } catch (e) {
        clearEvalQueue(chunk);
        if (!anyUpdated) {
          Oro.showError(`Evaluation load failed: ${e.message}`);
        }
      }
    }

    evalLoading = false;
    updateEvaluationCells();
    return anyUpdated;
  }

  async function syncLatestRace() {
    try {
      const data = await Oro.api("/api/races");
      const cur = (data.races || []).find((r) => r.is_current);
      if (cur) {
        latestRace = {
          number: cur.race_number,
          id: cur.race_id,
          status: cur.status,
        };
      }
    } catch {
      /* keep previous latestRace */
    }
  }

  async function refreshEvaluationsLive() {
    if (evalRefreshing || !raceData?.race || loadingRace) return;
    await syncLatestRace();
    const target = evalTargetRace();
    if (target.number == null) return;
    evalRefreshing = true;
    try {
      await syncRunningEvaluations();
      const changed = await loadEvaluations(
        target.number,
        target.id,
        raceData.qualifiers || [],
        { force: true, live: true },
      );
      if (changed) updateEvaluationCells();
      else updateEvaluationCells();
    } finally {
      evalRefreshing = false;
    }
  }

  function stopEvalPolling() {
    if (evalPollTimer) {
      clearInterval(evalPollTimer);
      evalPollTimer = null;
    }
  }

  function startEvalPolling() {
    stopEvalPolling();
    if (!raceData?.race) return;
    const interval = isLiveRace() ? Oro.EVAL_POLL_MS : Math.min(Oro.POLL_RACE_MS, 120000);
    void refreshEvaluationsLive();
    evalPollTimer = setInterval(() => {
      void refreshEvaluationsLive();
    }, interval);
  }

  async function loadSelection(value, { refreshEval = true } = {}) {
    const str = String(value);
    viewMode = str.startsWith("top:") ? "top" : "race";
    const num = str.startsWith("top:") ? Number(str.slice(4)) : Number(str);
    if (Number.isNaN(num)) return;

    const gen = ++loadGeneration;
    const raceChanged = currentRaceNumber !== num;
    currentRaceNumber = num;
    if (raceChanged) {
      evaluationsByAgent = {};
      evaluationsRaceNumber = null;
      evaluationsRaceId = null;
      evalLoadQueue.clear();
    }

    loadingRace = true;
    renderEmptyTable("Loading race results…");

    try {
      const data = await Oro.api(`/api/races/by-number/${num}`);
      if (gen !== loadGeneration) return;

      if (!data?.race) {
        throw new Error("Race data is missing from the API response");
      }
      raceData = data;
      raceData.fetched_at = raceData.fetched_at || new Date().toISOString();
      await syncLatestRace();
      if (gen !== loadGeneration) return;

      if (raceData.race.race_number === latestRace.number) {
        latestRace.id = raceData.race.race_id ?? latestRace.id;
        latestRace.status = raceData.race.status ?? latestRace.status;
      }
      Oro.showError(null);
      const agents = raceData.qualifiers || [];
      render();
      if (refreshEval || raceChanged) {
        const target = evalTargetRace();
        await loadEvaluations(target.number, target.id, agents, {
          force: raceChanged,
          live: isLiveRace(),
        });
        if (gen !== loadGeneration) return;
        updateEvaluationCells();
      }
      startEvalPolling();
    } catch (e) {
      if (gen !== loadGeneration) return;
      if (!raceData?.race) {
        Oro.showError(e.message);
        renderEmptyTable("Could not load this race. Try Refresh or pick another race.");
        syncSelectToLoadedRace();
      } else {
        Oro.showError(`Refresh failed: ${e.message}. Showing last loaded data.`);
        render();
        syncSelectToLoadedRace();
      }
    } finally {
      if (gen === loadGeneration) loadingRace = false;
    }
  }

  function syncSelectToLoadedRace() {
    const select = Oro.$("race-select");
    if (!select || !raceData?.race) return;
    const loaded = String(raceData.race.race_number);
    const topValue = `top:${loaded}`;
    if (select.value !== loaded && select.value !== topValue) {
      select.value = viewMode === "top" ? topValue : loaded;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    renderEmptyTable("Loading…");

    const search = Oro.$("race-search");
    if (search) {
      search.addEventListener("input", (e) => {
        searchQuery = e.target.value;
        render();
      });
    }

    const refresh = Oro.$("refresh-race");
    Oro.initRaceSelector("race-select", (v) => loadSelection(v, { refreshEval: true }))
      .then(({ load, races }) => {
        const current = (races || []).find((r) => r.is_current) || (races || [])[0];
        if (current) {
          latestRace = {
            number: current.race_number,
            id: current.race_id,
            status: current.status,
          };
        }

        const refreshRace = () => {
          const select = Oro.$("race-select");
          if (!select?.value) return;
          loadSelection(select.value, { refreshEval: false });
        };
        const refreshAll = () => {
          evaluationsByAgent = {};
          evaluationsRaceNumber = null;
          evaluationsRaceId = null;
          evalLoadQueue.clear();
          stopEvalPolling();
          if (typeof load === "function") load();
        };
        if (typeof load === "function") load();
        if (refresh) refresh.addEventListener("click", refreshAll);
        if (pollTimer) clearInterval(pollTimer);
        pollTimer = setInterval(refreshRace, Oro.POLL_MS);
      })
      .catch((e) => {
        Oro.showError(e.message);
        renderEmptyTable("Could not load race list. Check server logs and refresh.");
      });
  });
})();
