// Bank portal: this bank's cases, freezes, notices, corrections and documents.
import { call } from "./api.js";
import { showCase } from "./case.js";
import { guide } from "./guide.js";
import { caseList, clock, esc, head, onCaseClick, onCaseList, realTime, runPicker, stats, tag, taka, toast } from "./ui.js";

let run = null;
const oneCase = (root, view) => showCase(root, { ...view, path: "/bank/case", officer: true });
const inRun = path => path + (run ? `?run=${encodeURIComponent(run)}` : "");

async function cases(root, view) {
  const runs = await call("/bank/runs");
  if (run === null) run = runs[0]?.uid || "";
  const all = await call(inRun("/bank/cases"));
  const changes = (runs.find(r => r.uid === run)?.rules || []).map(c => `<p class="note gold">Rule changed in this run: <b>${esc(c.withdrawn)}</b> was replaced by <b>${esc(c.document)}</b>, ${esc(c.title)}.</p>`).join("");
  root.innerHTML = `${head("Cases", "Every case that involves your bank. The list updates by itself.", runPicker(runs, run))}${changes}<section class="card">${caseList(all)}</section>`;
  root.querySelector("#run").onchange = e => { run = e.target.value; view.again(); };
  onCaseList(root, view);
}

async function freezes(root, view) {
  const runs = await call("/bank/runs");
  if (run === null) run = runs[0]?.uid || "";
  const list = await call(inRun("/bank/freezes"));
  const held = list.filter(f => f.status === "ACTIVE").reduce((a, f) => a + f.amount, 0);
  root.innerHTML = `${head("Freezes", "Money held in accounts at your bank, and the document that allows it.", runPicker(runs, run))}
    <section class="card">${stats([["Held now", taka(held)], ["Freezes", list.length], ["Under review", list.filter(f => f.status === "UNDER_REVIEW").length]])}</section>
    <section class="card">${list.length ? `<div class="scroll"><table><thead><tr><th>Since</th><th>Account</th><th class="num">Amount</th><th>State</th><th>Kind</th><th>Document</th><th>Case</th></tr></thead><tbody>${list.map(f => `<tr class="go" data-case="${esc(f.case)}"><td>${clock(f.since)}</td><td>${esc(f.account)}</td><td class="num">${taka(f.amount)}</td><td>${tag(f.status)}</td><td>${f.kind === "PERMANENT" ? "Permanent" : "Temporary"}</td><td>${esc(f.basis)}</td><td><button class="link">${esc(f.city_case_id || "Open case")}</button></td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">No freezes in this run.</p>`}</section>`;
  root.querySelector("#run").onchange = e => { run = e.target.value; view.again(); };
  onCaseClick(root, view.open);
}

async function notices(root, view) {
  const list = await call("/bank/notices");
  root.innerHTML = `${head("Notices", "Information the system may use when it answers your customers, from the next message on. A notice can never allow a freeze.")}
    <section class="card"><form id="add"><label for="new"><b>New notice</b></label><textarea id="new" name="text" rows="2" required minlength="3" maxlength="2000" style="margin-top:6px" placeholder="For example: On Thursday our branches close at 2 PM."></textarea><button class="main" style="margin-top:8px">Add notice</button></form></section>
    <section class="card"><h2>Current notices</h2>${list.map(n => `<form class="judged" data-id="${n.id}"><textarea name="text" rows="2" required minlength="3" maxlength="2000" aria-label="Notice by ${esc(n.author)}">${esc(n.text)}</textarea><div class="between" style="margin-top:6px"><span class="soft small">${esc(n.author)}, ${realTime(n.updated)}</span><span><button class="tiny">Save change</button> <button type="button" class="tiny danger" data-remove>Remove</button></span></div></form>`).join("") || `<p class="empty">No notices yet.</p>`}</section>`;
  const send = (path, body, method, done) => call(path, body, method).then(() => { toast(done); view.again(); }).catch(p => toast(p.message));
  root.querySelector("#add").onsubmit = e => { e.preventDefault(); send("/bank/notices", { text: e.target.text.value }, "POST", "Notice added"); };
  root.querySelectorAll("form[data-id]").forEach(f => {
    f.onsubmit = e => { e.preventDefault(); send(`/bank/notices/${f.dataset.id}`, { text: f.text.value }, "PUT", "Notice changed"); };
    f.querySelector("[data-remove]").onclick = () => send(`/bank/notices/${f.dataset.id}`, null, "DELETE", "Notice removed");
  });
}

const DECISION = { FROZEN: "Decision was: freeze", NOT_FROZEN: "Decision was: no freeze", RELEASED: "Decision was: release", RELEASE_REFUSED: "Decision was: freeze stays" };

async function corrections(root, view) {
  const list = await call("/bank/corrections");
  root.innerHTML = `${head("Officer corrections", "Decisions your officers marked as wrong. Later cases with similar signs use them and show them.")}
    <p class="note">To add one, open a case, find the account under "Why this was decided" and choose "This decision is wrong".</p>
    <section class="card">${list.length ? `<div class="scroll"><table><thead><tr><th>No.</th><th>Account</th><th>Decision</th><th>Reason</th><th>Officer</th><th></th></tr></thead><tbody>${list.map(c => `<tr><td>${c.id}</td><td>${esc(c.account)}</td><td>${esc(DECISION[c.decision] || c.decision)}</td><td>${esc(c.reason)}</td><td>${esc(c.officer)}<div class="soft small">${realTime(c.created)}</div></td><td>${c.case_id ? `<button class="link" data-case="${esc(c.case_id)}">Open case</button>` : ""}</td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">No corrections yet.</p>`}</section>`;
  onCaseClick(root, view.open);
}

async function documents(root) {
  const list = await call("/bank/documents");
  root.innerHTML = `${head("Bank documents", "Your bank's documents and the city's, to read only. They decide when money can be frozen.")}
    <section class="card">${list.map(d => `<details class="judged"><summary>${esc(d.id)}: ${esc(d.title)} <span class="soft">in force from ${esc(d.effective)}</span></summary><pre class="doc">${esc(d.text)}</pre></details>`).join("")}</section>`;
}

export const bankPages = {
  cases: { title: "Cases", list: cases, item: oneCase, live: true },
  freezes: { title: "Freezes", list: freezes, item: oneCase, live: true },
  notices: { title: "Notices", list: notices },
  corrections: { title: "Corrections", list: corrections, item: oneCase },
  documents: { title: "Documents", list: documents },
  guide: { title: "How decisions are made", list: root => guide(root, "OFFICER") },
};
