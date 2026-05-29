(function () {
  const PAGE_SIZE = 100;
  let offset = 0;
  let search = "";
  let total = 0;
  let minersByHotkey = new Map();
  let modalHotkey = null;
  let modalOpen = false;

  const MINER_HEADERS = ["", "Hotkey", "Agents", "Best score", "Best rank", "Qualifier", "Banned"];
  const MINER_SORT = ["none", "text", "num", "num", "num", "text", "text"];
  const DEFAULT_SORT_COL = 3;
  const DEFAULT_SORT_DIR = "descending";

  const TABLE_COLGROUP = `<colgroup>
    <col class="col-expand" />
    <col class="col-hotkey" />
    <col class="col-agents" />
    <col class="col-score" />
    <col class="col-rank" />
    <col class="col-qual" />
    <col class="col-banned" />
  </colgroup>`;

  function rankPill(rank) {
    if (rank == null || rank === "" || Number.isNaN(Number(rank))) {
      return '<span class="data-pill data-pill--rank">—</span>';
    }
    const n = Number(rank);
    let tier = "";
    if (n === 1) tier = " data-pill--gold";
    else if (n <= 3) tier = " data-pill--silver";
    else if (n <= 10) tier = " data-pill--blue";
    return `<span class="data-pill data-pill--rank${tier}">#${n}</span>`;
  }

  function scorePill(score) {
    return `<span class="data-pill data-pill--score">${Oro.score(score)}</span>`;
  }

  function countPill(count) {
    return `<span class="data-pill data-pill--count">${count ?? 0}</span>`;
  }

  function yesNoPill(yes) {
    return yes
      ? '<span class="data-pill data-pill--yes">Yes</span>'
      : '<span class="data-pill data-pill--dash">—</span>';
  }

  function renderMinerRow(m) {
    const rank = m.best_rank;
    const rowTier =
      rank === 1 ? " all-miners-row--champion" : rank != null && rank <= 3 ? " all-miners-row--podium" : "";

    return `<tr class="all-miners-row${rowTier}" data-hotkey="${Oro.escape(m.miner_hotkey)}" tabindex="0" role="button" title="Click for full miner details">
      <td class="col-expand">
        <button type="button" class="expand-btn" aria-label="Open miner details">
          <span class="expand-btn-icon" aria-hidden="true"></span>
        </button>
      </td>
      <td class="col-hotkey" data-sort-value="${(m.miner_hotkey || "").toLowerCase()}">
        <span class="hotkey-text mono" title="${Oro.escape(m.miner_hotkey)}">${Oro.escape(Oro.shortHotkey(m.miner_hotkey, 11))}</span>
      </td>
      <td class="num col-agents" data-sort-value="${m.agent_count ?? 0}">${countPill(m.agent_count)}</td>
      <td class="num col-score" data-sort-value="${m.best_final_score ?? -1}">${scorePill(m.best_final_score)}</td>
      <td class="num col-rank" data-sort-value="${m.best_rank ?? 999999}">${rankPill(m.best_rank)}</td>
      <td class="col-qual" data-sort-value="${m.has_active_qualifier ? 1 : 0}">${yesNoPill(m.has_active_qualifier)}</td>
      <td class="col-banned" data-sort-value="${m.is_miner_banned ? 1 : 0}">${m.is_miner_banned ? '<span class="data-pill data-pill--danger">Yes</span>' : '<span class="data-pill data-pill--dash">—</span>'}</td>
    </tr>`;
  }

  function agentModalRows(agents) {
    if (!agents.length) {
      return '<p class="hint">No agents on the current leaderboard.</p>';
    }
    const rows = agents
      .map((a) => {
        const st = a.is_active_qualifier
          ? '<span class="badge green">Qualifier</span>'
          : a.eliminated_at
            ? '<span class="badge">Eliminated</span>'
            : "—";
        return `<tr>
          <td class="num">${rankPill(a.rank)}</td>
          <td><strong>${Oro.escape(a.agent_name)}</strong> <span class="agent-ver">v${a.version_number}</span></td>
          <td class="num">${scorePill(a.final_score)}</td>
          <td>${st}</td>
          <td class="mono agent-id" title="${Oro.escape(a.agent_version_id)}">${Oro.escape(a.agent_version_id)}</td>
        </tr>`;
      })
      .join("");
    return Oro.tableHtml(["Rank", "Agent", "Score", "Status", "Version ID"], rows, {
      sortable: true,
      columnTypes: ["num", "text", "num", "text", "text"],
      tableClass: "nested-agents-table",
    });
  }

  function renderMinerModal(miner) {
    const title = Oro.$("all-miner-modal-title");
    const meta = Oro.$("all-miner-modal-meta");
    const content = Oro.$("all-miner-modal-content");
    if (!content || !miner) return;

    if (title) title.textContent = Oro.shortHotkey(miner.miner_hotkey, 16);
    if (meta) meta.textContent = miner.miner_hotkey || "";

    const agents = [...(miner.agents || [])].sort(
      (a, b) => (a.rank ?? 999999) - (b.rank ?? 999999),
    );

    content.innerHTML = `
      <dl class="miner-modal-grid">
        <div><dt>Hotkey</dt><dd class="mono">${Oro.escape(miner.miner_hotkey)}</dd></div>
        <div><dt>Agents</dt><dd>${countPill(miner.agent_count)}</dd></div>
        <div><dt>Best score</dt><dd>${scorePill(miner.best_final_score)}</dd></div>
        <div><dt>Best rank</dt><dd>${rankPill(miner.best_rank)}</dd></div>
        <div><dt>Qualifier</dt><dd>${yesNoPill(miner.has_active_qualifier)}</dd></div>
        <div><dt>Banned</dt><dd>${miner.is_miner_banned ? '<span class="data-pill data-pill--danger">Yes</span>' : '<span class="data-pill data-pill--dash">—</span>'}</dd></div>
        <div><dt>Current top</dt><dd>${miner.has_current_top ? "Yes" : "—"}</dd></div>
      </dl>
      <h3 class="miner-modal-agents-title">All agents (${agents.length})</h3>
      ${agentModalRows(agents)}`;

    Oro.initSortableTables(content);
    Oro.bindViewSourceButtons(content);
  }

  function openMinerModal(hotkey) {
    const miner = minersByHotkey.get(String(hotkey || "").toLowerCase());
    if (!miner) return;
    const modal = Oro.$("all-miner-modal");
    if (!modal) return;

    modalHotkey = miner.miner_hotkey;
    modalOpen = true;
    modal.classList.remove("hidden");
    document.body.classList.add("modal-open");
    renderMinerModal(miner);
  }

  function closeMinerModal() {
    const modal = Oro.$("all-miner-modal");
    if (!modal) return;
    modal.classList.add("hidden");
    modalOpen = false;
    modalHotkey = null;
    if (!document.querySelector(".modal:not(.hidden)")) {
      document.body.classList.remove("modal-open");
    }
  }

  function bindTableInteractions(host) {
    host.querySelectorAll(".all-miners-row").forEach((row) => {
      row.addEventListener("click", (e) => {
        if (e.target.closest(".expand-btn")) {
          e.stopPropagation();
        }
        openMinerModal(row.dataset.hotkey);
      });
      row.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          openMinerModal(row.dataset.hotkey);
        }
      });
    });
  }

  function initMinerModal() {
    const modal = Oro.$("all-miner-modal");
    if (!modal) return;
    modal.querySelectorAll("[data-close-all-miner]").forEach((el) => {
      el.addEventListener("click", closeMinerModal);
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && modalOpen) closeMinerModal();
    });
  }

  async function load() {
    try {
      const url = `/api/miners?search=${encodeURIComponent(search)}&limit=${PAGE_SIZE}&offset=${offset}`;
      const data = await Oro.api(url);
      Oro.showError(null);
      Oro.setUpdated(data.fetched_at);
      total = data.total;

      minersByHotkey = new Map(
        (data.miners || []).map((m) => [String(m.miner_hotkey || "").toLowerCase(), m]),
      );

      const pageNum = Math.floor(offset / PAGE_SIZE) + 1;
      const pageTotal = Math.max(1, Math.ceil(total / PAGE_SIZE));
      Oro.$("miners-count").textContent = `${total.toLocaleString()} miners`;
      Oro.$("page-info").textContent = `${offset + 1}–${Math.min(offset + PAGE_SIZE, total)} of ${total.toLocaleString()} · page ${pageNum}/${pageTotal}`;
      Oro.$("prev-page").disabled = offset <= 0;
      Oro.$("next-page").disabled = offset + PAGE_SIZE >= total;

      const host = Oro.$("all-miners-table");
      host.innerHTML = Oro.tableHtml(
        MINER_HEADERS,
        data.miners.map(renderMinerRow).join(""),
        {
          sortable: true,
          columnTypes: MINER_SORT,
          tableClass: "all-miners-table",
          colgroup: TABLE_COLGROUP,
        },
      );
      Oro.initSortableTables(host);
      const table = host.querySelector("table.all-miners-table");
      if (table) Oro.sortTableByColumn(table, DEFAULT_SORT_COL, DEFAULT_SORT_DIR);
      bindTableInteractions(host);

      if (modalOpen && modalHotkey) {
        const miner = minersByHotkey.get(modalHotkey.toLowerCase());
        if (miner) renderMinerModal(miner);
        else closeMinerModal();
      }
    } catch (e) {
      Oro.showError(e.message);
    }
  }

  Oro.$("search-btn").addEventListener("click", () => {
    search = Oro.$("miner-search").value;
    offset = 0;
    load();
  });
  Oro.$("miner-search").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      search = e.target.value;
      offset = 0;
      load();
    }
  });
  Oro.$("prev-page").addEventListener("click", () => {
    offset = Math.max(0, offset - PAGE_SIZE);
    load();
  });
  Oro.$("next-page").addEventListener("click", () => {
    offset += PAGE_SIZE;
    load();
  });

  initMinerModal();
  Oro.startPagePolling(load);
})();
