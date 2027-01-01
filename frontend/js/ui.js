// Small helpers shared by both panels. All text from the server goes through esc().
export const esc = value => String(value ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
export const taka = n => `${Number(n || 0).toLocaleString("en-US")} Tk`;
export const dollars = n => `$${Number(n || 0).toFixed(4)}`;
export const clock = at => (at || "").slice(11, 16);
export const realTime = seconds => new Date(seconds * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

const LOOK = {
  RECOVERED: ["good", "Recovered"], RELEASED: ["good", "Released"], ANSWERED: ["", "Answered"], PARTIAL: ["gold", "Partly recovered"],
  LOST: ["bad", "Lost"], REJECTED: ["", "Not acted on"], DUPLICATE: ["", "Duplicate"], RELEASE_REFUSED: ["", "Freeze stays"],
  OPEN: ["ice", "In progress"], STOPPED: ["", "Run stopped"], ACTIVE: ["ice", "Active"], UNDER_REVIEW: ["gold", "Under review"], LAPSED: ["bad", "Lapsed"],
  APPROVED: ["good", "Approved"], SUSPENDED: ["bad", "Suspended"], PENDING: ["gold", "Waiting for approval"], NONE: ["", "No account yet"], RUNNING: ["ice", "Running"], ENDED: ["", "Ended"],
};
export const KIND = { THEFT: "Theft report", RELEASE: "Release request", PRIVACY: "Asked about another account", ENQUIRY: "Question or message" };

export function tag(name) {
  const [look, word] = LOOK[name] || ["", name];
  return `<span class="tag ${look}">${esc(word)}</span>`;
}

export const caseTags = c => `${tag(c.status === "CLOSED" ? c.outcome || "ANSWERED" : c.status)}
  ${c.urgent ? `<span class="tag bad">Urgent</span>` : ""} ${c.unsure?.length ? `<span class="tag gold">Unsure</span>` : ""}`;

export const head = (title, text, right = "") => `<div class="between"><div class="head"><h1>${title}</h1><p>${text}</p></div>${right}</div>`;

export const stats = pairs => `<dl class="stats">${pairs.map(([word, value]) => `<div><dt>${word}</dt><dd>${value}</dd></div>`).join("")}</dl>`;

export function toast(text) {
  const box = document.getElementById("toast");
  box.textContent = text;
  box.classList.add("on");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => box.classList.remove("on"), 3000);
}

export function runPicker(runs, chosen) {
  const options = runs.map(r => `<option value="${esc(r.uid)}" ${r.uid === chosen ? "selected" : ""}>${esc(r.run_id)}, started ${realTime(r.created)}${r.status === "RUNNING" ? " (running)" : ""}</option>`);
  return `<select id="run" aria-label="Run"><option value="">All runs</option>${options.join("")}</select>`;
}

// ---- the list of cases, with its filters ----
const FILTERS = { all: ["All", () => true], open: ["In progress", c => c.status === "OPEN"], urgent: ["Urgent", c => c.urgent], unsure: ["Unsure", c => c.unsure?.length] };
const chosen = { filter: "all", text: "" };

export function caseList(cases) {
  const shown = cases.filter(FILTERS[chosen.filter][1]);
  return `<div class="tools"><div class="pick" role="group" aria-label="Show">${Object.entries(FILTERS).map(([key, [word, fits]]) =>
    `<button data-filter="${key}" aria-pressed="${key === chosen.filter}">${word} (${cases.filter(fits).length})</button>`).join("")}</div>
    <input id="find" type="search" placeholder="Find a case, customer or bank" aria-label="Find a case, customer or bank" value="${esc(chosen.text)}"></div>
    ${cases.length && !shown.length ? `<p class="empty">No case fits this filter.</p>` : caseTable(shown)}<p class="empty" id="nothing" hidden>No case fits this search.</p>`;
}

export function onCaseList(root, { open, again }) {
  const find = root.querySelector("#find"), rows = [...root.querySelectorAll("tr[data-case]")];
  const search = () => {
    chosen.text = find.value;
    const text = find.value.trim().toLowerCase();
    rows.forEach(r => { r.hidden = !r.textContent.toLowerCase().includes(text); });
    root.querySelector("#nothing").hidden = !rows.length || rows.some(r => !r.hidden);
  };
  find.oninput = search;
  root.addEventListener("placed", search);
  root.querySelectorAll("[data-filter]").forEach(b => { b.onclick = () => { chosen.filter = b.dataset.filter; again(); }; });
  onCaseClick(root, open);
}

export function caseTable(cases) {
  if (!cases.length) return `<p class="empty">No cases yet. They appear here as soon as customers write.</p>`;
  const rows = cases.map(c => `<tr class="go" data-case="${esc(c.id)}">
    <td class="num" style="text-align:left">${clock(c.opened)}</td>
    <td><button class="link">${esc(c.title)}</button><div class="soft small">${esc(c.city_case_id)} ${esc(c.customer)}, ${esc(KIND[c.kind] || c.kind)}</div></td>
    <td>${caseTags(c)}</td>
    <td>${esc((c.banks || []).join(", "))}</td>
    <td class="num">${c.stolen ? taka(c.stolen) : ""}</td><td class="num">${c.stolen ? taka(c.frozen) : ""}</td>
    <td class="num">${dollars(c.cost)}</td></tr>`);
  return `<div class="scroll"><table><thead><tr><th>Time</th><th>Case</th><th>State</th><th>Banks</th><th class="num">Stolen</th><th class="num">Frozen</th><th class="num">LLM cost</th></tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}

export function onCaseClick(root, open) {
  root.querySelectorAll("[data-case]").forEach(row => row.addEventListener("click", () => open(row.dataset.case)));
}
