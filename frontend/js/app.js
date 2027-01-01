// Start: who is signed in, and which panel they get.
import { adminPages } from "./admin.js";
import { call } from "./api.js";
import { bankPages } from "./bank.js";
import { esc, toast } from "./ui.js";

const app = document.getElementById("app");
const BANKS = { BCB: "Byte City Bank", DOEL: "Doel Wallet", NEON: "Neon Bank", OHB: "Old Harbour Bank", SKY: "Skyline Bank" };
const REFRESH = 5000;
let timer;

function signIn(up = false) {
  clearInterval(timer);
  app.innerHTML = `<main class="sign"><div><h1>Golden Hour</h1><p class="soft">Saves stolen money before it turns into cash.</p></div><section class="card"><h2>${up ? "Sign up your bank" : "Sign in"}</h2><form>
    ${up ? `<label>Your name <input name="name" required minlength="2" autocomplete="name"></label><label>Bank <select name="bank">${Object.entries(BANKS).map(([id, n]) => `<option value="${id}">${n}</option>`).join("")}</select></label>` : ""}
    <label>Email <input name="email" type="email" required autocomplete="username"></label><label>Password <input name="password" type="password" required ${up ? 'minlength="8"' : ""} autocomplete="${up ? "new" : "current"}-password"></label>
    <p class="error" role="alert"></p><button class="main">${up ? "Ask for access" : "Sign in"}</button></form></section><button class="link" id="other">${up ? "I already have an account" : "Sign up a bank"}</button></main>`;
  app.querySelector("#other").onclick = () => signIn(!up);
  app.querySelector("form").onsubmit = async e => {
    e.preventDefault();
    try { await call(up ? "/signup" : "/signin", Object.fromEntries(new FormData(e.target))); start(); }
    catch (problem) { app.querySelector(".error").textContent = problem.message; }
  };
}

function frame(me, pages) {
  app.innerHTML = `<header class="top"><b>Golden Hour</b><nav>${Object.keys(pages).map(p => `<button data-page="${p}">${p}</button>`).join("")}</nav><span class="who">${esc(me.role === "ADMIN" ? "Admin" : `${me.name}, ${me.bank_name}`)}<button id="out">Sign out</button></span></header><main id="page"></main>`;
  app.querySelector("#out").onclick = async () => { await call("/signout", {}); signIn(); };
  const root = app.querySelector("#page");
  const show = async name => {
    clearInterval(timer);
    app.querySelectorAll("[data-page]").forEach(b => b.toggleAttribute("aria-current", b.dataset.page === name));
    const draw = () => pages[name](root).catch(problem => { if ([401, 403].includes(problem.status)) start(); else toast(problem.message); });
    await draw();
    if (["Activity", "Cases", "Freezes"].includes(name)) timer = setInterval(() => { if (!root.querySelector("#back") && document.visibilityState === "visible" && document.activeElement?.id !== "run") draw(); }, REFRESH);
  };
  app.querySelectorAll("[data-page]").forEach(b => { b.onclick = () => show(b.dataset.page); });
  if (Object.keys(pages).length) show(Object.keys(pages)[0]);
  return root;
}

async function start() {
  let me;
  try { me = await call("/me"); } catch { signIn(); return; }
  if (me.role === "ADMIN") { frame(me, adminPages); return; }
  if (me.status === "APPROVED" && me.bank_status === "APPROVED") { frame(me, bankPages); return; }
  const suspended = me.bank_status === "SUSPENDED", refused = me.status === "REJECTED";
  frame(me, {}).innerHTML = `<section class="card"><h1>${suspended ? "Your bank's portal is suspended" : refused ? "Access was refused" : "Waiting for approval"}</h1><p>${suspended || refused ? "Please contact the Golden Hour team." : "The Golden Hour team will check your request. Sign in again later."}</p><p class="soft">Cases are handled all the same.</p></section>`;
}

start();
