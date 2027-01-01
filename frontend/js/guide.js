// A page that explains the decisions. The points are those of backend/app/fraud/score.py and engine/release.py:
// change them there first, then here.
import { head } from "./ui.js";

const FREEZE = [
  [3, "Most of the money left again within 90 minutes"],
  [3, "Stolen money of another case reached this account too"],
  [2, "The money came from an account already in the trail"],
  [2, "The payment is far above what the account usually receives"],
  [2, "Other first-time payers sent larger amounts the same night"],
  [2, "Earlier that night, money from a stranger also left at once"],
  [2, "The account was almost unused before"],
  [2, "The account first sent the payer a small sum, then received a large one"],
  [1, "The payer never dealt with this account before"],
  [1, "The account has no earlier months to compare with"],
  [1, "The payment is above the bank's usual largest payment"],
  [1, "The payment is large for the payer too"],
  [1, "The SIM was changed in the last 72 hours, or the phone is shared with another account in the trail (1 each)"],
  [1, "The caller says it was theft, or confirms it in a formal statement (1 each)"],
  [-3, "The payer has dealt with this account before"],
  [-4, "A shop or agent with a steady past, and an ordinary amount"],
  [-4, "A student account that pays a university in the fee season"],
  [-5, "The caller describes a quarrel, not theft"],
];
const RELEASE = [
  [3, "The payer sent similar amounts at least twice before"],
  [3, "The amount is ordinary for this business or agent"],
  [3, "A student account that pays a university in the fee season"],
  [1, "The payer paid this account before, or the owner's story fits the regular payments (1 each)"],
  [-1, "The owner's story has no support in the records, or the SIM was changed recently (1 each)"],
  [-2, "The payer never paid this account before"],
  [-3, "The owner's story differs from the records"],
  [-3, "The payer had just received the money from a stranger"],
  [-6, "The payment carried stolen money in another case"],
];
const table = (rows, good) => `<div class="scroll"><table class="signs"><thead><tr><th>Points</th><th>Sign</th></tr></thead><tbody>${rows.map(([n, text]) => `<tr><td class="num ${n > 0 === good ? "down" : "up"}">${n > 0 ? "+" : ""}${n}</td><td>${text}</td></tr>`).join("")}</tbody></table></div>`;

export async function guide(root, role) {
  root.innerHTML = `${head("How decisions are made", "The language model reads messages and files. Fixed rules decide about money, so every decision can be checked.")}
    <section class="card"><h2>A theft report, step by step</h2><ol class="plain">
      <li><b>Read the message.</b> The language model turns it into a short form: what the person wants, what they claim, how much. This is treated as a claim, not a fact.</li>
      <li><b>Find the payment.</b> It is looked up in the bank's records. If it is not clear which payment is meant, the customer is asked.</li>
      <li><b>Follow the money.</b> Each transfer is followed from bank to bank. The trail stops at an honest receiver.</li>
      <li><b>Score each account.</b> Signs add or remove points, as listed below.</li>
      <li><b>Find the bank's rule.</b> The document of the bank that holds the money decides what is needed: a trace, a police report, a statement or an approval.</li>
      <li><b>Freeze and confirm.</b> Only what is still there is frozen, under that document.</li>
      <li><b>Explain.</b> The customer and the bank are told what was done and why. Doubts are listed in the case.</li></ol></section>
    <div class="two"><section class="card"><h2>When an account is frozen</h2><p>An account is frozen from <b>4 points</b>. One sign gives at most 3, so one sign is never enough, and a caller's word alone never freezes money.</p>${table(FREEZE, false)}</section>
      <div class="stack"><section class="card"><h2>When frozen money is released</h2><p>Owning the account is not enough. The records must support the owner's explanation with <b>3 points</b> or more.</p>${table(RELEASE, true)}</section>
      <section class="card"><h2>Officer corrections</h2><p>When an officer marks a decision as wrong, later cases at that bank with a similar account and similar signs move by 2 points. At most two corrections count in one decision, and the case shows them.</p></section>
      <section class="card"><h2>${role === "ADMIN" ? "Who can see what" : "What you can see"}</h2>${role === "ADMIN"
        ? `<p><b>Administrators</b> see every case, all failures and the cost. They approve officers and can suspend a bank's portal.</p><p style="margin:0"><b>Bank officers</b> see the cases of their own bank. They manage its notices and can correct decisions on its accounts. For other banks they see the amounts and the path, with account numbers shortened.</p>`
        : `<p style="margin:0">You see your own customers and accounts in full. For other banks you see the amounts and the path, with account numbers shortened. They see your accounts in the same way.</p>`}</section></div></div>`;
}
