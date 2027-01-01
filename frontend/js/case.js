// One case, step by step. Used by both panels; the server decides what each of them receives.
import { call } from "./api.js";
import { moneyMap } from "./map.js";
import { KIND, clock, dollars, esc, tag, taka, toast } from "./ui.js";

const WORDS = {
  MESSAGE: "Message", UNDERSTAND: "Understood", CASE: "Case", CHECK: "Lookup", TRACE: "Trace", DECISION: "Decision", RULE: "Bank rule", ACTION: "Action",
  RESULT: "Result", ANSWER: "Caller", FILE: "File", WATCH: "Watch", UNSURE: "Unsure", LINK: "Linked", PROBLEM: "Problem", SYSTEM: "System", CLOSED: "Closed", REPLY: "Reply", CORRECTION: "Correction",
};

function facts(value) {
  if (!value || typeof value !== "object") return esc(value);
  return Object.entries(value).filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && !v.length))
    .map(([k, v]) => `<div><b>${esc(k.replaceAll("_", " "))}:</b> ${typeof v === "object" ? esc(JSON.stringify(v)) : esc(v)}</div>`).join("");
}

function signList(signs) {
  return `<ul class="signs">${signs.map(s => `<li><b class="${s.points > 0 ? "up" : "down"}">${s.points > 0 ? "+" : ""}${s.points}</b><span>${esc(s.text)}</span></li>`).join("")}</ul>`;
}

function stepRow(step) {
  const signs = step.detail?.signs;
  const inside = signs ? signList(signs) : facts(step.detail);
  return `<li class="${step.failed ? "failed" : ""}"><time>${clock(step.at)}</time><span class="soft">${WORDS[step.kind] || step.kind}</span>
    <div>${esc(step.title)}${step.bank ? ` <span class="soft small">${esc(step.bank)}</span>` : ""}${inside ? `<details><summary>Details</summary><div class="facts">${inside}</div></details>` : ""}</div></li>`;
}

function judged(a, mayCorrect) {
  const word = "release" in a ? (a.release ? "released" : "freeze kept") : a.freeze ? "suspicious, freeze" : a.honest ? "ordinary, no freeze" : "not sure, no freeze";
  return `<div class="judged"><div class="between"><h3>${esc(a.account)}: ${word}</h3><span class="soft small">Score ${a.score}</span></div>${signList(a.signs)}
    ${mayCorrect ? `<details><summary>This decision is wrong</summary><form class="correct" data-account="${esc(a.account)}"><textarea name="reason" required minlength="5" rows="2" placeholder="Why is it wrong? Later similar cases will use this."></textarea><button class="tiny" style="margin-top:6px">Save correction</button></form></details>` : ""}</div>`;
}

export async function showCase(root, { path, id, back, officer, open }) {
  const d = await call(`${path}?id=${encodeURIComponent(id)}`), c = d.case;
  const cost = d.llm_calls.map(l => `<tr><td>${esc(l.purpose)}</td><td>${esc(l.model)}</td><td class="num">${l.tokens_in + l.tokens_out}</td><td class="num">${dollars(l.cost)}</td><td>${l.ok ? "ok" : esc(l.error)}</td></tr>`).join("");
  root.innerHTML = `
    <div><button id="back" class="tiny">Back to all cases</button></div>
    <section class="card"><div class="between"><div><h1>${esc(c.title)}</h1><p class="soft">${esc(KIND[c.kind])} ${esc(c.city_case_id || "")} from ${esc(c.customer)}, ${clock(c.opened)}${c.closed ? ` to ${clock(c.closed)}` : ""}</p></div>
      <div>${tag(c.status === "CLOSED" ? c.outcome || "ANSWERED" : c.status)} ${c.urgent ? `<span class="tag bad">Urgent: money can still move</span>` : ""}</div></div>
      <div class="stats">${c.stolen ? `<div><b>${taka(d.map.stolen)}</b>stolen</div><div><b>${taka(d.map.frozen)}</b>frozen</div><div><b>${taka(d.map.cashed)}</b>taken as cash</div>` : ""}<div><b>${dollars(c.cost)}</b>estimated LLM cost</div></div></section>
    ${c.unsure?.length ? `<section class="note gold"><b>What the system was unsure about</b>${c.unsure.map(u => `<div>${esc(u)}</div>`).join("")}</section>` : ""}
    ${d.sharing_note ? `<section class="note small">${esc(d.sharing_note)}</section>` : ""}
    ${d.map.moves.length ? `<section class="card"><h2>Where the money went</h2>${moneyMap(d.map)}</section>` : ""}
    <div class="two"><section class="card"><h2>Step by step</h2><ol class="steps">${d.steps.map(stepRow).join("")}</ol></section>
      <div style="display:grid;gap:18px;align-content:start">
        ${d.message || d.to_caller || d.to_bank ? `<section class="card"><h2>Explanations</h2>${d.message ? `<h3>The customer wrote</h3><p class="quote">${esc(d.message)}</p>` : ""}${d.to_caller ? `<h3>We told the customer</h3><p class="quote">${esc(d.to_caller)}</p>` : ""}${d.to_bank ? `<h3>We told the bank</h3><p class="quote">${esc(d.to_bank)}</p>` : ""}</section>` : ""}
        ${d.assessments.length ? `<section class="card"><h2>Why we decided this</h2>${d.assessments.map(a => judged(a, officer)).join("")}</section>` : ""}
        ${d.freezes.length ? `<section class="card"><h2>Freezes</h2>${d.freezes.map(f => `<p><b>${esc(f.account)}</b>, ${taka(f.amount)} ${tag(f.status)}<br><span class="soft small">${esc(f.id)}, ${f.kind.toLowerCase()}, under ${esc(f.basis)}</span></p>`).join("")}</section>` : ""}
        ${d.links.length ? `<section class="card"><h2>Linked cases</h2>${d.links.map(l => `<p><button class="link" data-link="${esc(l.case)}">${esc(l.city_case_id || "Case")}</button><br><span class="small">${esc(l.why)}</span></p>`).join("")}</section>` : ""}
        ${cost ? `<section class="card"><h2>LLM calls</h2><div class="scroll"><table><thead><tr><th>For</th><th>Model</th><th class="num">Tokens</th><th class="num">Cost</th><th>State</th></tr></thead><tbody>${cost}</tbody></table></div></section>` : ""}
      </div></div>`;
  root.querySelector("#back").onclick = back;
  root.querySelectorAll("[data-link]").forEach(b => { b.onclick = () => open(b.dataset.link); });
  root.querySelectorAll("form.correct").forEach(form => {
    form.onsubmit = async e => {
      e.preventDefault();
      try {
        await call(`/bank/case/correction?id=${encodeURIComponent(id)}`, { account: form.dataset.account, reason: form.reason.value });
        toast("Saved. Later similar cases will use it.");
        open(id);
      } catch (problem) { toast(problem.message); }
    };
  });
}
