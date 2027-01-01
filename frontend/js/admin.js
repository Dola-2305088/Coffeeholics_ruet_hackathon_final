// Admin panel: banks, activity, failures and cost.
import { call } from "./api.js";
import { showCase } from "./case.js";
import { caseTable, dollars, esc, onCaseClick, realTime, runPicker, tag, toast } from "./ui.js";

let run = null;

async function change(path, status, again) {
  try { await call(path, { status }); toast("Saved"); again(); } catch (problem) { toast(problem.message); }
}

async function banks(root) {
  const d = await call("/admin/overview"), again = () => banks(root);
  const people = bank => d.users.filter(u => u.bank === bank).map(u => `<div class="between" style="padding:3px 0"><span>${esc(u.name)} <span class="soft small">${esc(u.email)}</span></span>
    <span>${u.status === "PENDING" ? `<button class="tiny" data-user="${u.id}" data-to="APPROVED">Approve</button> <button class="tiny danger" data-user="${u.id}" data-to="REJECTED">Refuse</button>` : tag(u.status)}</span></div>`).join("") || `<span class="soft">Nobody has signed up</span>`;
  root.innerHTML = `<section class="card"><h1>Banks</h1><p class="soft">Suspending a bank closes its portal at once. The AI keeps handling every case.</p><div class="scroll"><table><thead><tr><th>Bank</th><th>State</th><th>Officers</th><th></th></tr></thead><tbody>
    ${d.banks.map(b => `<tr><td><b>${esc(b.name)}</b><div class="soft small">${b.id}</div></td><td>${tag(b.status)}</td><td>${people(b.id)}</td><td class="num">${b.status === "APPROVED" ? `<button class="tiny danger" data-bank="${b.id}" data-to="SUSPENDED">Suspend</button>` : b.status === "NONE" ? "" : `<button class="tiny" data-bank="${b.id}" data-to="APPROVED">Approve</button>`}</td></tr>`).join("")}</tbody></table></div></section>`;
  root.querySelectorAll("[data-bank]").forEach(b => { b.onclick = () => change(`/admin/banks/${b.dataset.bank}`, b.dataset.to, again); });
  root.querySelectorAll("[data-user]").forEach(b => { b.onclick = () => change(`/admin/users/${b.dataset.user}`, b.dataset.to, again); });
}

async function activity(root) {
  const d = await call("/admin/overview");
  if (run === null) run = d.runs[0]?.uid || "";
  const cases = await call(`/admin/cases${run ? `?run=${encodeURIComponent(run)}` : ""}`);
  const count = name => cases.filter(c => c.outcome === name).length;
  const open = id => showCase(root, { path: "/admin/case", id, back: () => activity(root), open });
  root.innerHTML = `<section class="card"><div class="between"><h1>Activity across all banks</h1>${runPicker(d.runs, run)}</div>
    <div class="stats" style="margin-top:14px"><div><b>${cases.length}</b>messages handled</div><div><b>${cases.filter(c => c.status === "OPEN").length}</b>in work</div><div><b>${count("RECOVERED") + count("PARTIAL")}</b>with money saved</div><div><b>${cases.filter(c => c.unsure?.length).length}</b>marked unsure</div><div><b>${dollars(cases.reduce((a, c) => a + c.cost, 0))}</b>LLM cost</div></div></section>
    <section class="card">${caseTable(cases, { cost: true })}</section>`;
  root.querySelector("#run").onchange = e => { run = e.target.value; activity(root); };
  onCaseClick(root, open);
}

async function failures(root) {
  const d = await call("/admin/overview");
  root.innerHTML = `<section class="card"><h1>What failed</h1><p class="soft">Bank outages, refused requests and our own errors. The system retries by itself.</p>
    ${d.failures.length ? `<div class="scroll"><table><thead><tr><th>When</th><th>Where</th><th>What</th><th>Case</th></tr></thead><tbody>${d.failures.map(f => `<tr><td>${realTime(f.real)}</td><td>${esc(f.source)}</td><td>${esc(f.message)}</td><td class="small">${esc((f.case_id || "").split("/")[1])}</td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">Nothing has failed.</p>`}</section>`;
}

async function cost(root) {
  const d = await call("/admin/overview"), t = d.totals;
  const cases = (await call("/admin/cases")).filter(c => c.cost > 0).sort((a, b) => b.cost - a.cost);
  root.innerHTML = `<section class="card"><h1>LLM cost</h1><p class="soft">Estimated from tokens and list prices, also while a free tier is used.</p><div class="stats"><div><b>${dollars(t.cost)}</b>in total</div><div><b>${dollars(t.cases ? t.cost / t.cases : 0)}</b>for each message</div><div><b>${t.llm_calls}</b>calls</div><div><b>${Number(t.tokens).toLocaleString("en-US")}</b>tokens</div></div>
    <div class="scroll" style="margin-top:16px"><table><thead><tr><th>Model</th><th class="num">Calls</th><th class="num">Average time</th><th class="num">Cost</th></tr></thead><tbody>${d.models.map(m => `<tr><td>${esc(m.model)}</td><td class="num">${m.calls}</td><td class="num">${(m.ms / 1000).toFixed(1)} s</td><td class="num">${dollars(m.cost)}</td></tr>`).join("") || `<tr><td colspan="4" class="empty">No LLM calls yet</td></tr>`}</tbody></table></div></section>
    <section class="card"><h2>Cases by cost</h2>${caseTable(cases.slice(0, 50), { cost: true })}</section>`;
  onCaseClick(root, id => showCase(root, { path: "/admin/case", id, back: () => cost(root), open: other => showCase(root, { path: "/admin/case", id: other, back: () => cost(root) }) }));
}

export const adminPages = { Activity: activity, Banks: banks, Failures: failures, "LLM cost": cost };
