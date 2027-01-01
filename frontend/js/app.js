// Start: who is signed in, which panel they get, and which page is open.
// The open page is in the address (#/cases or #/cases/<case id>), so Back, Forward and reload work.
import { adminPages } from "./admin.js";
import { call } from "./api.js";
import { bankPages } from "./bank.js";
import { esc, toast } from "./ui.js";

const app = document.getElementById("app");
const BANKS = { BCB: "Byte City Bank", DOEL: "Doel Wallet", NEON: "Neon Bank", OHB: "Old Harbour Bank", SKY: "Skyline Bank" };
const REFRESH = 5000;
let timer, drawing = 0;

// ---- theme ----
const themeButton = `<button class="tiny" data-theme-switch></button>`;
function nameTheme() {
  const dark = document.documentElement.dataset.theme === "dark";
  app.querySelectorAll("[data-theme-switch]").forEach(b => { b.textContent = dark ? "Use light theme" : "Use dark theme"; });
}
app.addEventListener("click", e => {
  if (!e.target.closest("[data-theme-switch]")) return;
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem("theme", next); } catch { /* the choice then lasts until the page is closed */ }
  nameTheme();
});

// ---- sign-in ----
function stop() {
  clearInterval(timer);
  drawing++;                                          // an answer still on its way is not drawn any more
  window.onhashchange = null;
}

function signIn(up = false) {
  stop();
  app.innerHTML = `<main class="sign"><div class="brand">Golden Hour<small>Fraud response for the banks of Byte City</small></div>
    <section class="card"><h1 style="margin-bottom:14px">${up ? "Request access" : "Sign in"}</h1><form>
    ${up ? `<label>Your name <input name="name" required minlength="2" autocomplete="name"></label><label>Bank <select name="bank">${Object.entries(BANKS).map(([id, n]) => `<option value="${id}">${n}</option>`).join("")}</select></label>` : ""}
    <label>Email <input name="email" type="email" required autocomplete="username"></label>
    <label>Password <input name="password" type="password" required ${up ? 'minlength="8"' : ""} autocomplete="${up ? "new" : "current"}-password">${up ? `<span class="soft small" style="font-weight:400">At least 8 characters</span>` : ""}</label>
    <p class="error" role="alert"></p><button class="main">${up ? "Send request" : "Sign in"}</button></form></section>
    <p class="soft small">${up ? "An administrator approves each request before the bank's cases can be seen." : "For administrators and approved bank officers."}</p>
    <div class="between"><button class="link" id="other">${up ? "I already have an account" : "Request access for your bank"}</button>${themeButton}</div></main>`;
  nameTheme();
  app.querySelector("#other").onclick = () => signIn(!up);
  app.querySelector("form").onsubmit = async e => {
    e.preventDefault();
    const button = e.target.querySelector("button.main");
    button.disabled = true;
    try {
      await call(up ? "/signup" : "/signin", Object.fromEntries(new FormData(e.target)));
      await start();
    } catch (problem) { app.querySelector(".error").textContent = problem.message; button.disabled = false; }
  };
}

// ---- the frame around every page ----
function frame(me, pages) {
  stop();
  const names = Object.keys(pages);
  app.innerHTML = `<div class="shell"><div class="side"><div class="brand">Golden Hour<small>${me.role === "ADMIN" ? "Administration" : esc(me.bank_name)}</small></div>
    <nav aria-label="Pages">${names.map(p => `<a href="#/${p}">${esc(pages[p].title)}</a>`).join("")}</nav>
    <div class="account"><div>${esc(me.name)}<br><span class="soft small">${me.role === "ADMIN" ? "Administrator" : "Bank officer"}</span></div>${themeButton}<button class="tiny" id="out">Sign out</button></div></div>
    <main id="page" tabindex="-1" style="outline:0"></main></div>`;
  nameTheme();
  app.querySelector("#out").onclick = async () => {
    try { await call("/signout", {}); } catch (problem) { toast(problem.message); return; }
    history.replaceState(null, "", "/");
    signIn();
  };
  const root = app.querySelector("#page");
  if (names.length) {
    window.onhashchange = () => show(root, pages);
    show(root, pages);
  }
  return root;
}

function where(pages) {
  const [, page, id] = location.hash.split("/");
  const name = Object.hasOwn(pages, page || "") ? page : Object.keys(pages)[0];
  let item = null;
  try { item = id ? decodeURIComponent(id) : null; } catch { /* a broken address opens the list */ }
  return { name, id: item };
}

async function show(root, pages) {
  clearInterval(timer);
  const { name, id } = where(pages), page = pages[name], mine = ++drawing;
  let last = "";
  app.querySelectorAll(".side nav a").forEach(a => a.toggleAttribute("aria-current", a.hash === `#/${name}`));
  document.title = `${page.title} - Golden Hour`;
  const draw = async () => {
    // Each page is built aside and put in place when it is complete, so a slow answer can't cover a newer page.
    const box = document.createElement("div");
    box.className = "page";
    const view = { id, open: other => { location.hash = `#/${name}/${encodeURIComponent(other)}`; }, back: () => { location.hash = `#/${name}`; }, again: draw };
    try { await (id && page.item ? page.item : page.list)(box, view); } catch (problem) {
      if (mine !== drawing) return;
      if ([401, 403].includes(problem.status)) { start(); return; }
      if (last) { toast(problem.message); return; }
      box.innerHTML = `<section class="card"><h1>This page could not be opened</h1><p>${esc(problem.message)}</p><button id="retry">Try again</button></section>`;
      box.querySelector("#retry").onclick = draw;
    }
    if (mine !== drawing || box.innerHTML === last) return;
    last = box.innerHTML;
    root.replaceChildren(box);
    box.dispatchEvent(new Event("placed"));
  };
  await draw();
  if (mine !== drawing) return;
  scrollTo(0, 0);
  if (page.live && !id) timer = setInterval(() => {
    const busy = root.contains(document.activeElement) && document.activeElement.matches("input, select, textarea");
    if (document.visibilityState === "visible" && !busy) draw();
  }, REFRESH);
}

async function start() {
  let me;
  try { me = await call("/me"); } catch { signIn(); return; }
  if (me.role === "ADMIN") { frame(me, adminPages); return; }
  if (me.status === "APPROVED" && me.bank_status === "APPROVED") { frame(me, bankPages); return; }
  const suspended = me.bank_status === "SUSPENDED", refused = me.status === "REJECTED";
  frame(me, {}).innerHTML = `<section class="card"><h1>${suspended ? "Your bank's portal is suspended" : refused ? "Access was refused" : "Waiting for approval"}</h1><p style="margin-top:8px">${suspended || refused ? "Please contact the Golden Hour administrator." : "An administrator will check your request. Open this page again later."}</p><p class="soft">The system keeps handling your bank's cases in the meantime.</p><button id="check">Check again</button></section>`;
  app.querySelector("#check").onclick = start;
}

start();
