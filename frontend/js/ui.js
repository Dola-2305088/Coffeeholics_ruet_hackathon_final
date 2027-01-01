// Small helpers shared by both panels. All text from the server goes through esc().
export const esc = value => String(value ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
export const taka = n => `${Number(n || 0).toLocaleString("en-US")} Tk`;
export const dollars = n => `$${Number(n || 0).toFixed(4)}`;
export const clock = at => (at || "").slice(11, 16);
export const realTime = seconds => new Date(seconds * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

const LOOK = {
  RECOVERED: ["good", "Recovered"], RELEASED: ["good", "Released"], ANSWERED: ["", "Answered"], PARTIAL: ["gold", "Partly recovered"],
  LOST: ["bad", "Lost"], REJECTED: ["", "Not acted on"], DUPLICATE: ["", "Duplicate"], RELEASE_REFUSED: ["", "Freeze stays"],
  OPEN: ["ice", "Working"], STOPPED: ["", "Run stopped"], ACTIVE: ["ice", "Active"], UNDER_REVIEW: ["gold", "Under review"], LAPSED: ["bad", "Lapsed"],
  APPROVED: ["good", "Approved"], SUSPENDED: ["bad", "Suspended"], PENDING: ["gold", "Waiting for approval"], NONE: ["", "No account yet"], RUNNING: ["ice", "Running"], ENDED: ["", "Ended"],
};
export const KIND = { THEFT: "Theft report", RELEASE: "Release request", PRIVACY: "Asked about another account", ENQUIRY: "Question or message" };

export function tag(name) {
  const [look, word] = LOOK[name] || ["", name];
  return `<span class="tag ${look}">${esc(word)}</span>`;
}

export function toast(text) {
  const box = document.getElementById("toast");
  box.textContent = text;
  box.classList.add("on");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => box.classList.remove("on"), 2600);
}

export function runPicker(runs, chosen) {
  const options = runs.map(r => `<option value="${esc(r.uid)}" ${r.uid === chosen ? "selected" : ""}>${esc(r.run_id)}, started ${realTime(r.created)}${r.status === "RUNNING" ? " (running)" : ""}</option>`);
  return `<select id="run" aria-label="Run"><option value="">All runs</option>${options.join("")}</select>`;
}

export function caseTable(cases, { cost = false } = {}) {
  if (!cases.length) return `<p class="empty">No cases yet. They appear here as soon as customers write.</p>`;
  const rows = cases.map(c => `<tr class="go" data-case="${esc(c.id)}">
    <td class="num">${clock(c.opened)}</td>
    <td><button class="link">${esc(c.title)}</button><div class="soft small">${esc(c.customer)}, ${esc(KIND[c.kind] || c.kind)}</div></td>
    <td>${tag(c.status === "CLOSED" ? c.outcome || "ANSWERED" : c.status)}
      ${c.urgent ? `<span class="tag bad">Urgent: money can still move</span>` : ""}
      ${c.unsure?.length ? `<span class="tag gold">Unsure</span>` : ""}</td>
    <td>${esc((c.banks || []).join(", "))}</td>
    <td class="num">${c.stolen ? `${taka(c.frozen)} of ${taka(c.stolen)}` : ""}</td>
    ${cost ? `<td class="num">${dollars(c.cost)}</td>` : ""}</tr>`);
  return `<div class="scroll"><table><thead><tr><th>Time</th><th>Case</th><th>State</th><th>Banks</th><th class="num">Frozen</th>${cost ? `<th class="num">LLM cost</th>` : ""}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}

export function onCaseClick(root, open) {
  root.querySelectorAll("[data-case]").forEach(row => row.addEventListener("click", () => open(row.dataset.case)));
}
