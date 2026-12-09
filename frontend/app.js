"use strict";

const API_BASE = "/api";

const PRESETS = {
  "Clear offside — goal disallowed": {
    match_minute: 63,
    category: "goal",
    subtype: "offside",
    description: "Striker runs through and scores from a defence-splitting pass.",
    on_field_decision: "goal awarded",
    signals: { attacker_x: 87.5, second_last_defender_x: 85.0, attack_direction: "increasing" },
  },
  "Onside — goal confirmed": {
    match_minute: 21,
    category: "goal",
    subtype: "offside",
    description: "Winger times the run and finishes; tight call at the moment of the through-ball.",
    on_field_decision: "goal awarded",
    signals: { attacker_x: 80.0, second_last_defender_x: 82.0, attack_direction: "increasing" },
  },
  "Deliberate handball — penalty awarded": {
    match_minute: 78,
    category: "penalty_decision",
    subtype: "handball",
    description: "Defender blocks a goal-bound shot with an outstretched hand inside the penalty area.",
    on_field_decision: "no penalty given",
    signals: { deliberate: true },
  },
  "DOGSO — red card upgrade": {
    match_minute: 41,
    category: "direct_red_card",
    subtype: "denying_obvious_goalscoring_opportunity",
    description: "Last defender drags down the striker just outside the box with the goal at their mercy.",
    on_field_decision: "yellow card shown",
    signals: {
      distance_to_goal: 15.0,
      distance_to_ball: 1.5,
      defenders_between_offense_and_goal: 0,
      direction_of_play_towards_goal: true,
    },
  },
  "Mistaken identity — wrong player carded": {
    match_minute: 72,
    category: "mistaken_identity",
    subtype: "identity_mistake",
    description: "Referee shows a yellow card to squad number 4, but replays show number 14 committed the foul.",
    on_field_decision: "yellow card shown to player #4",
    signals: { carded_correct_player: false },
  },
  "Ambiguous serious foul — should stay inconclusive": {
    match_minute: 50,
    category: "direct_red_card",
    subtype: "serious_foul_play",
    description: "Coming-together of two players competing for a bouncing ball; contact level unclear.",
    on_field_decision: "no card given",
    signals: { excessive_force: false, endangers_safety: false, contact_with_studs_or_high_boot: false },
  },
};

const $ = (id) => document.getElementById(id);

function populatePresets() {
  const select = $("preset");
  for (const name of Object.keys(PRESETS)) {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    select.appendChild(option);
  }
}

function loadPreset() {
  const name = $("preset").value;
  if (!name) return;
  $("incident-json").value = JSON.stringify(PRESETS[name], null, 2);
}

function setStatus(text, isError = false) {
  const el = $("status");
  el.textContent = text;
  el.style.color = isError ? "var(--red)" : "var(--muted)";
}

function renderList(elementId, items, emptyText) {
  const el = $(elementId);
  el.innerHTML = "";
  if (!items.length) {
    const li = document.createElement("li");
    li.textContent = emptyText;
    li.style.opacity = "0.6";
    el.appendChild(li);
    return;
  }
  for (const item of items) {
    const li = document.createElement("li");
    li.textContent = item;
    el.appendChild(li);
  }
}

function renderDecision(decision) {
  $("result-panel").hidden = false;

  $("outcome-value").textContent = decision.outcome.replaceAll("_", " ");
  $("confidence-badge").textContent = `confidence ${(decision.confidence * 100).toFixed(0)}%`;
  $("rationale").textContent = decision.rationale;

  renderList("facts-observed", decision.fact_breakdown.observed, "none");
  renderList("facts-inferred", decision.fact_breakdown.inferred, "none");
  renderList("facts-unknown", decision.fact_breakdown.unknown, "none");

  const lawList = $("law-refs");
  lawList.innerHTML = "";
  if (!decision.law_references.length) {
    lawList.innerHTML = "<li style='opacity:0.6'>none cited</li>";
  } else {
    for (const law of decision.law_references) {
      const li = document.createElement("li");
      li.innerHTML = `<strong>${law.law_number}</strong> — ${law.title}<br>${law.snippet}`;
      lawList.appendChild(li);
    }
  }

  const criticEl = $("critic-report");
  criticEl.className = "critic-report " + (decision.critic_report.passed ? "passed" : "failed");
  const issuesHtml = decision.critic_report.issues.length
    ? "<ul>" + decision.critic_report.issues.map((i) => `<li>[${i.severity}] ${i.code}: ${i.message}</li>`).join("") + "</ul>"
    : "";
  criticEl.innerHTML = `<strong>${decision.critic_report.passed ? "PASSED" : "FAILED"}</strong> — ` +
    `checked ${decision.critic_report.checked_claims} claim(s), ` +
    `${decision.critic_report.checked_law_citations} law citation(s). ` +
    `Revisions: ${decision.revisions}.` + issuesHtml;

  const traceEl = $("trace");
  traceEl.innerHTML = "";
  for (const step of decision.trace) {
    const li = document.createElement("li");
    li.innerHTML = `<span class="node-name">${step.step}. ${step.node}</span><span>${step.summary}</span>`;
    traceEl.appendChild(li);
  }
}

async function analyzeIncident() {
  const raw = $("incident-json").value.trim();
  if (!raw) {
    setStatus("Paste or load an incident first.", true);
    return;
  }

  let incident;
  try {
    incident = JSON.parse(raw);
  } catch (err) {
    setStatus(`Invalid JSON: ${err.message}`, true);
    return;
  }

  $("analyze").disabled = true;
  setStatus("Running agent (classify → evidence → laws → reason → critic)...");

  try {
    const response = await fetch(`${API_BASE}/incidents/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(incident),
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail ? JSON.stringify(body.detail) : `HTTP ${response.status}`);
    }
    const decision = await response.json();
    renderDecision(decision);
    setStatus("Done.");
    await refreshHistory();
  } catch (err) {
    setStatus(`Error: ${err.message}`, true);
  } finally {
    $("analyze").disabled = false;
  }
}

async function refreshHistory() {
  try {
    const response = await fetch(`${API_BASE}/incidents?limit=20`);
    const items = await response.json();
    const tbody = document.querySelector("#history-table tbody");
    tbody.innerHTML = "";
    for (const item of items) {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${item.outcome.replaceAll("_", " ")}</td>
        <td>${(item.confidence * 100).toFixed(0)}%</td>
        <td>${item.passed_critic ? "yes" : "no"}</td>
        <td>${new Date(item.created_at).toLocaleString()}</td>`;
      tbody.appendChild(tr);
    }
  } catch (err) {
    console.error("Failed to load history", err);
  }
}

populatePresets();
loadPreset();
$("load-preset").addEventListener("click", loadPreset);
$("analyze").addEventListener("click", analyzeIncident);
$("refresh-history").addEventListener("click", refreshHistory);
refreshHistory();
