// Bank portal: this bank's cases, freezes, notices and documents.
import { call } from "./api.js";
import { showCase } from "./case.js";
import { caseTable, clock, esc, onCaseClick, realTime, runPicker, tag, taka, toast } from "./ui.js";

let run = null, only = "";

async function cases(root) {
  const runs = await call("/bank/runs");
  if (run === null) run = runs[0]?.uid || "";
  const all = await call(`/bank/cases${run ? `?run=${encodeURIComponent(run)}` : ""}`);
  const shown = all.filter(c => only === "urgent" ? c.urgent : only === "unsure" ? c.unsure?.length : true);
  const open = id => showCase(root, { path: "/bank/case", id, officer: true, back: () => cases(root), open });
  const changes = (runs.find(r => r.uid === run)?.rules || []).map(c => `<p class="note gold">Rule changed in this run: <b>${esc(c.withdrawn)}</b> was replaced by <b>${esc(c.document)}</b>, ${esc(c.title)}.</p>`).join("");
  root.innerHTML = `<section class="card"><div class="between"><h1>Cases that involve your bank</h1>${runPicker(runs, run)}</div>${changes}
    <p style="margin-top:12px"><button class="tiny" data-only="">All (${all.length})</button> <button class="tiny" data-only="urgent">Urgent (${all.filter(c => c.urgent).length})</button> <button class="tiny" data-only="unsure">Unsure (${all.filter(c => c.unsure?.length).length})</button></p>${caseTable(shown, { cost: true })}</section>`;
  root.querySelector("#run").onchange = e => { run = e.target.value; cases(root); };
  root.querySelectorAll("[data-only]").forEach(b => { b.onclick = () => { only = b.dataset.only; cases(root); }; });
  onCaseClick(root, open);
}

async function freezes(root) {
  const runs = await call("/bank/runs");
  if (run === null) run = runs[0]?.uid || "";
  const list = await call(`/bank/freezes${run ? `?run=${encodeURIComponent(run)}` : ""}`);
  const held = list.filter(f => f.status === "ACTIVE").reduce((a, f) => a + f.amount, 0);
  root.innerHTML = `<section class="card"><div class="between"><h1>Freezes at your bank</h1>${runPicker(runs, run)}</div><div class="stats" style="margin:14px 0"><div><b>${taka(held)}</b>held now</div><div><b>${list.length}</b>freezes</div></div>
    ${list.length ? `<div class="scroll"><table><thead><tr><th>Since</th><th>Account</th><th class="num">Amount</th><th>State</th><th>Kind</th><th>Document</th><th>Case</th></tr></thead><tbody>${list.map(f => `<tr class="go" data-case="${esc(f.case)}"><td>${clock(f.since)}</td><td>${esc(f.account)}</td><td class="num">${taka(f.amount)}</td><td>${tag(f.status)}</td><td>${f.kind === "PERMANENT" ? "Permanent" : "Temporary"}</td><td>${esc(f.basis)}</td><td><button class="link">${esc(f.city_case_id)}</button></td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">No freezes in this run.</p>`}</section>`;
  root.querySelector("#run").onchange = e => { run = e.target.value; freezes(root); };
  const open = id => showCase(root, { path: "/bank/case", id, officer: true, back: () => freezes(root), open });
  onCaseClick(root, open);
}

async function notices(root) {
  const list = await call("/bank/notices"), again = () => notices(root);
  root.innerHTML = `<section class="card"><h1>Your notices</h1><p class="soft">The AI uses these to answer your customers from the next message on. A notice can never allow a freeze.</p>
    <form id="add"><textarea name="text" rows="2" required minlength="3" placeholder="For example: On Thursday our branches close at 2 PM."></textarea><button class="main" style="margin-top:8px">Add notice</button></form></section>
    <section class="card">${list.map(n => `<form class="judged" data-id="${n.id}"><textarea name="text" rows="2" required>${esc(n.text)}</textarea><div class="between" style="margin-top:6px"><span class="soft small">${esc(n.author)}, ${realTime(n.updated)}</span><span><button class="tiny">Save change</button> <button type="button" class="tiny danger" data-remove>Remove</button></span></div></form>`).join("") || `<p class="empty">No notices yet.</p>`}</section>`;
  const send = (path, body, method, done) => call(path, body, method).then(() => { toast(done); again(); }).catch(p => toast(p.message));
  root.querySelector("#add").onsubmit = e => { e.preventDefault(); send("/bank/notices", { text: e.target.text.value }, "POST", "Notice added"); };
  root.querySelectorAll("form[data-id]").forEach(f => {
    f.onsubmit = e => { e.preventDefault(); send(`/bank/notices/${f.dataset.id}`, { text: f.text.value }, "PUT", "Notice changed"); };
    f.querySelector("[data-remove]").onclick = () => send(`/bank/notices/${f.dataset.id}`, null, "DELETE", "Notice removed");
  });
}

async function documents(root) {
  const list = await call("/bank/documents");
  root.innerHTML = `<section class="card"><h1>Bank documents</h1><p class="soft">Read only. These decide when money can be frozen.</p>${list.map(d => `<details class="judged"><summary>${esc(d.id)}: ${esc(d.title)} <span class="soft">in force from ${esc(d.effective)}</span></summary><pre class="doc">${esc(d.text)}</pre></details>`).join("")}</section>`;
}

async function corrections(root) {
  const list = await call("/bank/corrections");
  root.innerHTML = `<section class="card"><h1>Officer corrections</h1><p class="soft">Open a case and choose "This decision is wrong" to add one. Later cases with similar signs use it and show it.</p>
    ${list.map(c => `<div class="judged"><b>No. ${c.id}: ${esc(c.account)}</b> <span class="tag">${esc(c.decision.toLowerCase().replaceAll("_", " "))}</span><p>${esc(c.reason)}</p><span class="soft small">${esc(c.officer)}, ${realTime(c.created)}</span></div>`).join("") || `<p class="empty">No corrections yet.</p>`}</section>`;
}

export const bankPages = { Cases: cases, Freezes: freezes, Notices: notices, Corrections: corrections, Documents: documents };
