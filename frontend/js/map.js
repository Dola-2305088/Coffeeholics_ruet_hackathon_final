// The money map: one lane per bank, money moving left to right, frozen money in blue. Colours are in style.css, for both themes.
import { esc, taka } from "./ui.js";

const NAMES = { BCB: "Byte City Bank", DOEL: "Doel Wallet", NEON: "Neon Bank", OHB: "Old Harbour Bank", SKY: "Skyline Bank", CASH: "Taken as cash" };
const LEFT = 130, BOX_W = 148, BOX_H = 54, GAP_X = 92, GAP_Y = 14;

function columns(map) {
  const depth = {};
  map.nodes.filter(n => n.victim).forEach(n => { depth[n.account] = 0; });
  for (const move of map.moves) {                    // moves are in time order
    depth[move.target] = Math.max(depth[move.target] || 0, (depth[move.source] || 0) + 1);
  }
  const last = Math.max(1, ...Object.values(depth));
  if ("CASH" in depth) depth.CASH = last;
  return { depth, last };
}

export function moneyMap(map) {
  if (!map.moves.length) return "";
  const { depth, last } = columns(map);
  const lanes = Object.keys(NAMES).filter(bank => map.nodes.some(n => n.bank === bank));
  const place = {};
  let y = 8, backs = "";
  lanes.forEach((bank, i) => {
    const perColumn = {};
    const nodes = map.nodes.filter(n => n.bank === bank);
    nodes.forEach(n => {
      const column = depth[n.account] || 0, row = perColumn[column] = (perColumn[column] ?? -1) + 1;
      place[n.account] = { x: LEFT + column * (BOX_W + GAP_X), y: y + 12 + row * (BOX_H + GAP_Y) };
    });
    const height = 24 + (Math.max(...Object.values(perColumn)) + 1) * (BOX_H + GAP_Y) - GAP_Y;
    backs += `<rect class="lane ${i % 2 ? "odd" : ""}" x="0" y="${y}" width="100%" height="${height}"/><text x="12" y="${y + height / 2 + 4}" font-weight="600">${NAMES[bank]}</text>`;
    y += height;
  });
  const width = LEFT + (last + 1) * (BOX_W + GAP_X) - GAP_X + 16;

  const arrows = map.moves.map(m => {
    const a = place[m.source], b = place[m.target];
    const x1 = a.x + BOX_W, y1 = a.y + BOX_H / 2, x2 = b.x, y2 = b.y + BOX_H / 2, mid = (x1 + x2) / 2;
    return `<path d="M${x1} ${y1} C${mid} ${y1} ${mid} ${y2} ${x2 - 7} ${y2}" class="arrow" marker-end="url(#tip)"/>
      <text x="${x2 - 36}" y="${y2 - 9}" text-anchor="middle" class="amount">${m.amount.toLocaleString("en-US")}</text>`;
  });
  const boxes = map.nodes.map(n => {
    const { x, y: top } = place[n.account];
    const share = n.received ? Math.min(1, n.frozen / n.received) : 0;
    const line = n.victim ? "Victim" : n.bank === "CASH" ? taka(map.cashed) : n.honest ? "Ordinary account" : n.frozen ? `${taka(n.frozen)} frozen` : n.left ? `${taka(n.left)} not frozen` : "Passed on";
    const look = n.victim ? "victim" : n.bank === "CASH" ? "cash" : n.frozen ? "frozen" : "";
    return `<g><rect x="${x}" y="${top}" width="${BOX_W}" height="${BOX_H}" rx="3" class="box ${look}"/>
      ${share ? `<rect x="${x + 1}" y="${top + BOX_H - 7}" width="${(BOX_W - 2) * share}" height="6" class="held"/>` : ""}
      <text x="${x + 11}" y="${top + 21}" font-weight="600">${esc(n.bank === "CASH" ? "Cash" : n.account)}</text><text x="${x + 11}" y="${top + 38}">${line}</text></g>`;
  });
  return `<div class="scroll"><svg class="map" viewBox="0 0 ${width} ${y + 8}" role="img" aria-label="Map of the stolen money: ${taka(map.stolen)} stolen, ${taka(map.frozen)} frozen, ${taka(map.cashed)} taken as cash">
    <defs><marker id="tip" viewBox="0 0 8 8" refX="5" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L8 4L0 8z" class="tip"/></marker></defs>${backs}${arrows.join("")}${boxes.join("")}</svg></div>
    <p class="key"><span class="victim">Victim</span><span class="frozen">Money frozen here; the bar shows how much of it</span><span class="cash">Taken out as cash</span><span>Other accounts</span></p>`;
}
