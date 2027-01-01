// One case: summary, money map, decisions, explanations and every step. Used by both panels; the server decides what each of them receives.
import { call } from "./api.js";
import { moneyMap } from "./map.js";
import { KIND, caseTags, clock, dollars, esc, stats, tag, taka, toast } from "./ui.js";

const WORDS = {
  MESSAGE: "Message", UNDERSTAND: "Understood", CASE: "Case", CHECK: "Lookup", TRACE: "Trace", DECISION: "Decision", RULE: "Bank rule", ACTION: "Action",
  RESULT: "Result", ANSWER: "Caller", FILE: "File", WATCH: "Watch", UNSURE: "Unsure", LINK: "Linked", PROBLEM: "Problem", SYSTEM: "System", CLOSED: "Closed", REPLY: "Reply", CORRECTION: "Correction",
};
const GROUPS = { all: "All", decisions: "Decisions and rules", actions: "Actions", problems: "Problems" };
const GROUP_OF = { DECISION: "decisions", RULE: "decisions", UNSURE: "decisions", CORRECTION: "decisions", ACTION: "actions", RESULT: "actions", REPLY: "actions", CLOSED: "actions" };

function facts(value) {
  if (value === null || typeof value !== "object") return esc(value === true ? "yes" : value === false ? "no" : value);
  if (Array.isArray(value)) return value.every(v => v === null || typeof v !== "object") ? value.map(facts).join(", ") : value.map(v => `<div class="in">${facts(v)}</div>`).join("");
  return Object.entries(value).filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && !v.length))
    .map(([k, v]) => `<div><b>${esc(k.replaceAll("_", " "))}:</b> ${v && typeof v === "object" && !Array.isArray(v) ? `<div class="in">${facts(v)}</div>` : facts(v)}</div>`).join("");
}

// Points speak for a freeze in a theft case, and for the owner in a release request.
function signTable(a) {
  const release = "release" in a, good = n => n > 0 === release;
  return `<table class="signs"><thead><tr><th>Points</th><th>Sign</th></tr></thead><tbody>${a.signs.map(s => `<tr><td class="num ${good(s.points) ? "down" : "up"}">${s.points > 0 ? "+" : ""}${s.points}</td><td>${esc(s.text)}</td></tr>`).join("") || `<tr><td></td><td>No signs were found</td></tr>`}</tbody>
    <tfoot><tr><td class="num">${a.score}</td><td>Total. ${release ? "A release needs 3 or more." : "A freeze needs 4 or more."}</td></tr></tfoot></table>`;
}

function stepRow(step) {
  const inside = step.detail?.signs && "score" in step.detail ? signTable(step.detail) : step.detail ? facts(step.detail) : "";
  const groups = [GROUP_OF[step.kind], step.failed || step.kind === "PROBLEM" ? "problems" : ""].join(" ");
  return `<li class="${step.failed ? "failed" : ""}" data-groups="${groups}"><time>${clock(step.at)}</time><span class="soft kind">${esc(WORDS[step.kind] || step.kind)}</span>
    <div>${esc(step.title)}${step.bank ? ` <span class="soft small">${esc(step.bank)}</span>` : ""}${inside ? `<details><summary>Details</summary><div class="facts">${inside}</div></details>` : ""}</div></li>`;
}

function judged(a, mayCorrect) {
  const [look, word] = "release" in a ? (a.release ? ["good", "Released"] : ["ice", "Freeze stays"]) : a.freeze ? ["bad", "Suspicious: freeze"] : a.honest ? ["good", "Ordinary: no freeze"] : ["gold", "Not sure: no freeze"];
  return `<div class="judged"><div class="between"><h3>${esc(a.account)}</h3><span class="tag ${look}">${word}</span></div>${signTable(a)}
    ${mayCorrect ? `<details><summary>This decision is wrong</summary><form class="correct" data-account="${esc(a.account)}" style="margin-top:8px"><textarea name="reason" required minlength="5" maxlength="500" rows="3" aria-label="Why the decision on ${esc(a.account)} is wrong" placeholder="Why is it wrong? Later similar cases will use this."></textarea><button class="main tiny" style="margin-top:6px">Save correction</button></form></details>` : ""}</div>`;
}

export async function showCase(root, { path, id, back, officer, open, again }) {
  const d = await call(`${path}?id=${encodeURIComponent(id)}`), c = d.case;
  const explained = d.message || d.to_caller || d.to_bank;
  const cost = d.llm_calls.map(l => `<tr><td>${esc(l.purpose)}</td><td>${esc(l.model)}</td><td class="num">${(l.tokens_in || 0) + (l.tokens_out || 0)}</td><td class="num">${dollars(l.cost)}</td><td>${l.ok ? "OK" : esc(l.error)}</td></tr>`).join("");
  const parts = [["map", "Money map", d.map.moves.length], ["why", "Why this was decided", d.assessments.length], ["texts", "Messages", explained], ["frozen", "Freezes", d.freezes.length], ["linked", "Linked cases", d.links.length], ["steps", "Every step", d.steps.length], ["calls", "LLM calls", cost]].filter(p => p[2]);
  root.innerHTML = `
    <div><button id="back" class="tiny">Back to the list</button></div>
    <section class="card"><div class="between" style="align-items:flex-start;margin-bottom:14px"><div class="head"><h1>${esc(c.title)}</h1><p>${esc(KIND[c.kind] || c.kind)} ${esc(c.city_case_id || "")} from ${esc(c.customer)}, ${clock(c.opened)}${c.closed ? ` to ${clock(c.closed)}` : ""}</p></div><div>${caseTags(c)}</div></div>
      ${stats([...(c.stolen ? [["Stolen", taka(d.map.stolen)], ["Frozen", taka(d.map.frozen)], ["Taken as cash", taka(d.map.cashed)]] : []), ["Banks involved", esc((c.banks || []).join(", "))], ["LLM cost, estimated", dollars(c.cost)]])}
      <div class="jump">${parts.map(([to, word]) => `<button class="link" data-jump="${to}">${word}</button>`).join("")}</div></section>
    ${c.urgent ? `<section class="note gold"><b>Urgent:</b> money in this case can still move.</section>` : ""}
    ${c.unsure?.length ? `<section class="note gold"><b>What the system was unsure about</b><ul>${c.unsure.map(u => `<li>${esc(u)}</li>`).join("")}</ul></section>` : ""}
    ${d.sharing_note ? `<section class="note small">${esc(d.sharing_note)}</section>` : ""}
    ${d.map.moves.length ? `<section class="card" id="map"><h2>Money map</h2>${moneyMap(d.map)}</section>` : ""}
    <div class="two"><div class="stack">
        ${d.assessments.length ? `<section class="card" id="why"><h2>Why this was decided</h2>${d.assessments.map(a => judged(a, officer)).join("")}</section>` : ""}
        ${explained ? `<section class="card" id="texts"><h2>Messages</h2>${d.message ? `<h3>From the customer</h3><p class="quote">${esc(d.message)}</p>` : ""}${d.to_caller ? `<h3>Our answer to the customer</h3><p class="quote">${esc(d.to_caller)}</p>` : ""}${d.to_bank ? `<h3>Our report to the bank</h3><p class="quote">${esc(d.to_bank)}</p>` : ""}</section>` : ""}
        ${d.freezes.length ? `<section class="card" id="frozen"><h2>Freezes</h2><div class="scroll"><table><thead><tr><th>Account</th><th class="num">Amount</th><th>State</th><th>Document</th></tr></thead><tbody>${d.freezes.map(f => `<tr><td>${esc(f.account)}<div class="soft small">${esc(f.id)}</div></td><td class="num">${taka(f.amount)}</td><td>${tag(f.status)}</td><td>${esc(f.basis)}<div class="soft small">${f.kind === "PERMANENT" ? "Permanent" : "Temporary"}</div></td></tr>`).join("")}</tbody></table></div></section>` : ""}
        ${d.links.length ? `<section class="card" id="linked"><h2>Linked cases</h2>${d.links.map(l => `<p><button class="link" data-link="${esc(l.case)}">${esc(l.city_case_id || "Case")}</button><br><span class="small">${esc(l.why)}</span></p>`).join("")}</section>` : ""}
      </div><div class="stack">
        <section class="card" id="steps"><h2>Every step</h2><div class="pick" role="group" aria-label="Show steps" style="margin-bottom:8px">${Object.entries(GROUPS).map(([key, word]) => `<button data-group="${key}" aria-pressed="${key === "all"}">${word}</button>`).join("")}</div>
          <ol class="steps">${d.steps.map(stepRow).join("")}</ol><p class="empty" id="no-steps" hidden>No steps of this kind.</p></section>
        ${cost ? `<section class="card" id="calls"><h2>LLM calls</h2><div class="scroll"><table><thead><tr><th>For</th><th>Model</th><th class="num">Tokens</th><th class="num">Cost</th><th>State</th></tr></thead><tbody>${cost}</tbody></table></div></section>` : ""}
      </div></div>`;
  root.querySelector("#back").onclick = back;
  root.querySelectorAll("[data-jump]").forEach(b => { b.onclick = () => root.querySelector(`#${b.dataset.jump}`).scrollIntoView(); });
  root.querySelectorAll("[data-link]").forEach(b => { b.onclick = () => open(b.dataset.link); });
  const buttons = root.querySelectorAll("[data-group]"), steps = [...root.querySelectorAll("[data-groups]")];
  buttons.forEach(b => {
    b.onclick = () => {
      buttons.forEach(other => other.setAttribute("aria-pressed", other === b));
      steps.forEach(s => { s.hidden = b.dataset.group !== "all" && !s.dataset.groups.split(" ").includes(b.dataset.group); });
      root.querySelector("#no-steps").hidden = steps.some(s => !s.hidden);
    };
  });
  root.querySelectorAll("form.correct").forEach(form => {
    form.onsubmit = async e => {
      e.preventDefault();
      const button = form.querySelector("button");
      button.disabled = true;
      try {
        await call(`/bank/case/correction?id=${encodeURIComponent(id)}`, { account: form.dataset.account, reason: form.reason.value });
        toast("Saved. Later similar cases will use it.");
        again();
      } catch (problem) { toast(problem.message); button.disabled = false; }
    };
  });
}
