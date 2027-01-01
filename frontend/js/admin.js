// Admin panel: activity, banks and their officers, failures and cost.
import { call } from "./api.js";
import { showCase } from "./case.js";
import { guide } from "./guide.js";
import { caseList, caseTable, dollars, esc, head, onCaseClick, onCaseList, realTime, runPicker, stats, tag, toast } from "./ui.js";

let run = null;
const oneCase = (root, view) => showCase(root, { ...view, path: "/admin/case" });

async function activity(root, view) {
  const d = await call("/admin/overview");
  if (run === null) run = d.runs[0]?.uid || "";
  const cases = await call(`/admin/cases${run ? `?run=${encodeURIComponent(run)}` : ""}`);
  const count = name => cases.filter(c => c.outcome === name).length;
  const waiting = d.users.filter(u => u.status === "PENDING").length;
  root.innerHTML = `${head("Activity", "Every case at all five banks. The list updates by itself.", runPicker(d.runs, run))}
    ${waiting ? `<p class="note gold">${waiting} access ${waiting === 1 ? "request is" : "requests are"} waiting. <a href="#/banks" style="color:var(--ice)">Open banks and officers</a></p>` : ""}
    <section class="card">${stats([["Messages handled", cases.length], ["In progress", cases.filter(c => c.status === "OPEN").length], ["Money saved, full or part", count("RECOVERED") + count("PARTIAL")], ["Marked unsure", cases.filter(c => c.unsure?.length).length], ["LLM cost", dollars(cases.reduce((a, c) => a + c.cost, 0))]])}</section>
    <section class="card">${caseList(cases)}</section>`;
  root.querySelector("#run").onchange = e => { run = e.target.value; view.again(); };
  onCaseList(root, view);
}

async function banks(root, view) {
  const d = await call("/admin/overview");
  const change = async (path, status) => {
    try { await call(path, { status }); toast("Saved"); view.again(); } catch (problem) { toast(problem.message); }
  };
  const waiting = d.users.filter(u => u.status === "PENDING"), nameOf = id => d.banks.find(b => b.id === id)?.name || id;
  const people = bank => d.users.filter(u => u.bank === bank && u.status !== "PENDING").map(u => `<div style="padding:2px 0">${esc(u.name)} <span class="soft small">${esc(u.email)}</span> ${tag(u.status)}</div>`).join("") || `<span class="soft">None</span>`;
  root.innerHTML = `${head("Banks and officers", "Approve the people who may sign in, and suspend a bank's portal when needed.")}
    <section class="card"><h2>Access requests</h2>${waiting.length ? `<div class="scroll"><table><thead><tr><th>Name</th><th>Email</th><th>Bank</th><th></th></tr></thead><tbody>${waiting.map(u => `<tr><td>${esc(u.name)}</td><td>${esc(u.email)}</td><td>${esc(nameOf(u.bank))}</td><td class="num"><button class="tiny" data-user="${u.id}" data-to="APPROVED">Approve</button> <button class="tiny danger" data-user="${u.id}" data-to="REJECTED">Refuse</button></td></tr>`).join("")}</tbody></table></div>` : `<p class="soft">No requests are waiting.</p>`}</section>
    <section class="card"><h2>Banks</h2><p class="soft">A suspension closes the bank's portal at once. The system keeps handling that bank's cases.</p><div class="scroll"><table><thead><tr><th>Bank</th><th>Portal</th><th>Officers</th><th></th></tr></thead><tbody>
    ${d.banks.map(b => `<tr><td>${esc(b.name)}<div class="soft small">${esc(b.id)}</div></td><td>${tag(b.status)}</td><td>${people(b.id)}</td><td class="num">${b.status === "APPROVED" ? `<button class="tiny danger" data-bank="${esc(b.id)}" data-to="SUSPENDED">Suspend</button>` : b.status === "NONE" ? "" : `<button class="tiny" data-bank="${esc(b.id)}" data-to="APPROVED">${b.status === "SUSPENDED" ? "Open again" : "Approve"}</button>`}</td></tr>`).join("")}</tbody></table></div></section>`;
  root.querySelectorAll("[data-bank]").forEach(b => { b.onclick = () => change(`/admin/banks/${b.dataset.bank}`, b.dataset.to); });
  root.querySelectorAll("[data-user]").forEach(b => { b.onclick = () => change(`/admin/users/${b.dataset.user}`, b.dataset.to); });
}

async function failures(root, view) {
  const d = await call("/admin/overview");
  root.innerHTML = `${head("Failures", "Bank outages, refused requests and our own errors. Temporary failures are tried again by the system.")}
    <section class="card">${d.failures.length ? `<div class="scroll"><table><thead><tr><th>When</th><th>Where</th><th>What happened</th><th>Case</th></tr></thead><tbody>${d.failures.map(f => `<tr><td class="num" style="text-align:left">${realTime(f.real)}</td><td>${esc(f.source)}</td><td style="overflow-wrap:anywhere">${esc(f.message)}</td><td>${f.case_id ? `<button class="link" data-case="${esc(f.case_id)}">Open case</button>` : ""}</td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">Nothing has failed.</p>`}</section>`;
  onCaseClick(root, view.open);
}

async function cost(root, view) {
  const d = await call("/admin/overview"), t = d.totals;
  const cases = (await call("/admin/cases")).filter(c => c.cost > 0).sort((a, b) => b.cost - a.cost);
  root.innerHTML = `${head("LLM cost", "Estimated from tokens and list prices, also while a free tier is used.")}
    <section class="card">${stats([["Total", dollars(t.cost)], ["Average for each message", dollars(t.cases ? t.cost / t.cases : 0)], ["Calls", t.llm_calls], ["Tokens", Number(t.tokens).toLocaleString("en-US")]])}</section>
    <section class="card"><h2>By model</h2><div class="scroll"><table><thead><tr><th>Model</th><th class="num">Calls</th><th class="num">Average time</th><th class="num">Cost</th></tr></thead><tbody>${d.models.map(m => `<tr><td>${esc(m.model)}</td><td class="num">${m.calls}</td><td class="num">${(m.ms / 1000).toFixed(1)} s</td><td class="num">${dollars(m.cost)}</td></tr>`).join("") || `<tr><td colspan="4" class="empty">No LLM calls yet</td></tr>`}</tbody></table></div></section>
    <section class="card"><h2>Cases by cost</h2>${cases.length ? caseTable(cases.slice(0, 50)) : `<p class="empty">No case has used the LLM yet.</p>`}</section>`;
  onCaseClick(root, view.open);
}

export const adminPages = {
  activity: { title: "Activity", list: activity, item: oneCase, live: true },
  banks: { title: "Banks and officers", list: banks },
  failures: { title: "Failures", list: failures, item: oneCase, live: true },
  cost: { title: "LLM cost", list: cost, item: oneCase },
  guide: { title: "How decisions are made", list: root => guide(root, "ADMIN") },
};
