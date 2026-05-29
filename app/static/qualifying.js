(function () {
  let raceData = null;
  let searchQuery = "";
  let viewMode = "qualifiers";

  const TOP_HEADERS = ["Rank", "Agent", "Miner", "Race score", "Qual score", "Notes"];
  const TOP_SORT = ["num", "text", "text", "num", "num", "none"];
  const QUAL_HEADERS = ["#", "Agent", "Miner", "Type", "Qual score", "vs threshold", "Notes"];
  const QUAL_SORT = ["num", "text", "text", "text", "num", "text", "text"];

  function filteredQualifiers() {
    if (!raceData?.qualifiers) return [];
    const q = searchQuery.trim().toLowerCase();
    let list = [...raceData.qualifiers];
    list.sort((a, b) => (b.qualifying_score ?? 0) - (a.qualifying_score ?? 0));
    if (q) {
      list = list.filter(
        (x) =>
          x.agent_name.toLowerCase().includes(q) ||
          x.miner_hotkey.toLowerCase().includes(q),
      );
    }
    return list;
  }

  function filteredTopAgents() {
    if (!raceData?.qualifiers) return [];
    const q = searchQuery.trim().toLowerCase();
    const r = raceData.race;
    let list = Oro.sortTopAgents(raceData.qualifiers, r.winner_agent_version_id);
    if (q) {
      list = list.filter(
        (x) =>
          x.agent_name.toLowerCase().includes(q) ||
          x.miner_hotkey.toLowerCase().includes(q),
      );
    }
    return list;
  }

  function render() {
    if (!raceData?.race) return;
    const r = raceData.race;
    const badge = Oro.$("race-status-badge");
    if (badge) {
      badge.textContent = Oro.raceStatusLabel(r.status);
      badge.className = `badge ${r.status.includes("OPEN") ? "green" : ""}`;
    }

    if (viewMode === "top") {
      const top = filteredTopAgents();
      Oro.setText(
        "qualifying-meta",
        `${top.length} top agent(s) - Race #${r.race_number}${
          r.winner_agent_name ? ` - Winner: ${r.winner_agent_name}` : ""
        }`,
      );

      const rows = top.map((q, i) => {
        const isWinner = q.agent_version_id === r.winner_agent_version_id;
        return `<tr class="${isWinner ? "highlight row-qualifier" : ""}">
          <td class="num" data-sort-value="${q.race_rank ?? i + 1}">${q.race_rank != null ? q.race_rank : i + 1}</td>
          <td data-sort-value="${(q.agent_name || "").toLowerCase()}"><strong>${Oro.escape(q.agent_name)}</strong> v${q.version_number}${isWinner ? " (winner)" : ""}</td>
          <td class="mono" title="${Oro.escape(q.miner_hotkey)}" data-sort-value="${q.miner_hotkey || ""}">${Oro.shortHotkey(q.miner_hotkey)}</td>
          <td class="num green" data-sort-value="${q.race_score ?? -1}">${Oro.score(q.race_score)}</td>
          <td class="num" data-sort-value="${q.qualifying_score ?? -1}">${Oro.score(q.qualifying_score)}</td>
          <td>${isWinner ? '<span class="badge gold">Winner</span>' : "-"}</td>
        </tr>`;
      });

      const host = Oro.$("qualifiers-table");
      Oro.setHtml(
        "qualifiers-table",
        Oro.tableHtml(TOP_HEADERS, rows.join(""), { sortable: true, columnTypes: TOP_SORT }),
      );
      Oro.initSortableTables(host);
    } else {
      Oro.setText(
        "qualifying-meta",
        `${filteredQualifiers().length} qualifiers shown - threshold ${Oro.pct(r.qualifying_threshold)}`,
      );

      const rows = filteredQualifiers().map((q, i) => {
        const passed =
          q.qualifying_score != null && q.qualifying_score >= r.qualifying_threshold;
        return `<tr>
          <td data-sort-value="${i + 1}">${i + 1}</td>
          <td data-sort-value="${(q.agent_name || "").toLowerCase()}"><strong>${Oro.escape(q.agent_name)}</strong> v${q.version_number}</td>
          <td class="mono" title="${Oro.escape(q.miner_hotkey)}" data-sort-value="${q.miner_hotkey || ""}">${Oro.shortHotkey(q.miner_hotkey)}</td>
          <td data-sort-value="${q.qualification_type || ""}">${Oro.escape(q.qualification_type)}</td>
          <td class="num ${passed ? "green" : ""}" data-sort-value="${q.qualifying_score ?? -1}">${Oro.score(q.qualifying_score)}</td>
          <td data-sort-value="${passed ? 1 : 0}">${passed ? "Passed" : q.qualifying_score != null ? "Below" : "-"}</td>
          <td data-sort-value="${q.is_discarded ? 1 : 0}">${q.is_discarded ? "Discarded" : "-"}</td>
        </tr>`;
      });

      const host = Oro.$("qualifiers-table");
      Oro.setHtml(
        "qualifiers-table",
        Oro.tableHtml(QUAL_HEADERS, rows.join(""), { sortable: true, columnTypes: QUAL_SORT }),
      );
      Oro.initSortableTables(host);
    }

    Oro.setUpdated(new Date().toISOString());
  }

  async function loadSelection(value) {
    Oro.showError(null);
    const str = String(value);
    const num = str.startsWith("top:") ? Number(str.slice(4)) : Number(str);
    if (Number.isNaN(num)) return;

    viewMode = str.startsWith("top:") ? "top" : "qualifiers";
    try {
      raceData = await Oro.api(`/api/races/by-number/${num}`);
      if (!raceData?.race) {
        throw new Error("Race data is missing from the API response");
      }
      render();
    } catch (e) {
      Oro.showError(e.message);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const search = Oro.$("qual-search");
    if (search) {
      search.addEventListener("input", (e) => {
        searchQuery = e.target.value;
        render();
      });
    }

    const refresh = Oro.$("refresh-race");
    Oro.initRaceSelector("race-select", loadSelection)
      .then(({ load }) => {
        if (typeof load === "function") load();
        if (refresh) refresh.addEventListener("click", load);
        Oro.startPagePolling(() => {
          if (typeof load === "function") load();
        });
      })
      .catch((e) => Oro.showError(e.message));
  });
})();
