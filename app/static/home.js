(async function () {
  async function load() {
    try {
      const data = await Oro.api("/api/dashboard?limit=50");
      Oro.showError(null);
      Oro.setUpdated(data.fetched_at);

      const { top, race, running, pending, leaderboard } = data;
      Oro.setHtml(
        "stats",
        `
        <div class="stat stat-hero"><label>Score to beat</label><div class="val">${Oro.pct(top.challenge_threshold)}</div>
          <div class="sub">Top ${Oro.score(top.top_score)}</div></div>
        <div class="stat"><label>Current race</label><div class="val">#${race.race.race_number}</div>
          <div class="sub">${race.race.status.replace(/_/g, " ")}</div></div>
        <div class="stat"><label>Running</label><div class="val green">${running.length}</div></div>
        <div class="stat"><label>Agents on network</label><div class="val">${leaderboard.total.toLocaleString()}</div></div>`,
      );

      Oro.setHtml(
        "running-list",
        running.length
          ? running
              .map(
                (e) => `<div class="eval-item"><strong>${Oro.escape(e.agent_name)}</strong> v${e.version_number}
              <span class="badge green">${e.progress_percent.toFixed(1)}%</span>
              <div class="mono">${Oro.shortHotkey(e.miner_hotkey)} - ${e.phase}</div></div>`,
              )
              .join("")
          : '<p class="empty">No running evaluations</p>',
      );

      Oro.setHtml(
        "pending-list",
        pending.items.length
          ? pending.items
              .map(
                (i) => `<div class="eval-item"><strong>${Oro.escape(i.agent_name)}</strong> v${i.version_number}
              <div class="mono">${Oro.shortHotkey(i.miner_hotkey)} - ${i.completed_successes}/${i.required_successes}</div></div>`,
              )
              .join("")
          : '<p class="empty">No pending evaluations</p>',
      );

      Oro.setText(
        "leaderboard-meta",
        `Top ${leaderboard.entries.length} of ${leaderboard.total.toLocaleString()}`,
      );
      const lbHost = Oro.$("leaderboard-preview");
      Oro.setHtml(
        "leaderboard-preview",
        Oro.tableHtml(
          ["Rank", "Agent", "Miner", "Score"],
          leaderboard.entries
            .slice(0, 30)
            .map(
              (e) => `<tr>
            <td class="num" data-sort-value="${e.rank ?? 999999}">#${e.rank}</td>
            <td data-sort-value="${(e.agent_name || "").toLowerCase()}">${Oro.escape(e.agent_name)} v${e.version_number}</td>
            <td class="mono" data-sort-value="${e.miner_hotkey || ""}">${Oro.shortHotkey(e.miner_hotkey)}</td>
            <td class="num green" data-sort-value="${e.final_score ?? -1}">${Oro.score(e.final_score)}</td></tr>`,
            )
            .join(""),
          { sortable: true, columnTypes: ["num", "text", "text", "num"] },
        ),
      );
      Oro.initSortableTables(lbHost);
    } catch (e) {
      Oro.showError(e.message);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    Oro.startPagePolling(load);
  });
})();
