// TV mode: the whole day on one dark CrossFit Panda board (animated mascot), made to be read before the gym.
// Every block of the day sits on the same screen (header column + drill cards), always fully visible:
// nothing on the board blinks or cycles, you read it at your own pace. Hover a card to lift it, click
// it for a big view. The right rail lists my gear in Hebrew, lit when today's drills need it (hover a
// gear item to see which drills). A news ticker at the bottom scrolls the coach's own text.
// ‹ › move between dates. No clock, rounds, rest, spotlight or slideshow.
//
// Rendering rule (see .claude/skills/tv-mode): every frame is a pure function of the board time
// `t`. No timers or randomness inside render(); entrances use a settling spring.

import { program, mmss } from "./flow.js?v=c71a8da1";

const W = 1920, H = 1080;
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
// critically damped spring 0→1 (settles, no overshoot)
const spring = (p) => (p <= 0 ? 0 : p >= 1 ? 1 : (1 - (1 + 7 * p) * Math.exp(-7 * p)) / (1 - 8 * Math.exp(-7)));
// a little overshoot for "pop" elements
const back = (p) => { p = clamp(p); const c = 1.6; return 1 + (c + 1) * (p - 1) ** 3 + c * (p - 1) ** 2; };

// layout of the 1920×1080 stage
const PAD = 80, TOP = 244, BOTTOM = 92;      // board area: y TOP … H-BOTTOM (ticker below)
const HEAD_W = 390, HEAD_GAP = 36;                      // block header column
const RAIL_W = 290, RAIL_GAP = 40;                      // gear rail on the right
const CARDS_W = W - 2 * PAD - HEAD_W - HEAD_GAP - RAIL_W - RAIL_GAP;
const TICK_PX = 70;                                     // ticker speed, px/s
const CG = 22;                                          // gap between cards


let root, stage, state;

function el(html) { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstElementChild; }

function fit() {
  if (!stage) return;
  const s = Math.min(innerWidth / W, innerHeight / H);
  stage.style.transform = `translate(-50%, -50%) scale(${s})`;
}

// What the clock says for the whole block: AMRAP/EMOM length, or a for-time cap. Nothing else.
function timeBox(block) {
  const f = block.flow || {};
  let c = {};
  try { c = program(block).clock || {}; } catch { /* no flow */ }
  const cap = f.cap || c.cap;
  if (cap) return { lab: "Time cap", val: mmss(cap) };
  if ((f.type === "amrap" || f.type === "emom" || f.type === "intervals") && (f.duration || c.secs)) return { lab: "Time", val: mmss(f.duration || c.secs) };
  return null;
}

// Merged parts ("EMOM 4 · rest 2:00 · EMOM 4"): total time only if every part has a fixed length.
function totalBox(b) {
  if (b.parts.length === 1) return timeBox(b.block);
  let sum = 0;
  for (const [i, p] of b.parts.entries()) {
    const tb = timeBox(p.block);
    if (!tb || tb.lab !== "Time") return null;
    const [mm, ss] = tb.val.split(":").map(Number);
    sum += mm * 60 + ss + (i < b.parts.length - 1 ? p.rest : 0);
  }
  return { lab: "Total", val: mmss(sum) };
}

const shortName = (s) => String(s || "").replace(/\s*\(.*?\)/g, "");

function amtOf(b, m) {
  if (m.amt) return m.amt;
  const a = b.parts.flatMap((p) => p.block.items).find((it) => it.text === m.text)?.amount;
  if (!a?.big) return "";
  return a.unit && a.unit !== "reps" ? `${a.big} ${a.unit}` : `${a.big} reps`;
}

/** Pick one card size for the whole board so every block fits without scrolling.
 *  "tile": video on top, caption below. "row": small video left, caption right, in columns.
 *  heads[i] = measured height of block i's header column (it sets the block's minimum height). */
function layout(blocks, heads, gap, capAt) {
  const avail = H - TOP - BOTTOM - gap * (blocks.length - 1);
  const fits = (hs) => hs.reduce((a, x) => a + x, 0) <= avail;
  for (let v = 330; v >= 160; v -= 10) {
    const per = Math.max(1, Math.floor((CARDS_W + CG) / (v + 24 + CG)));
    const hs = blocks.map((b, i) => { const l = Math.ceil(b.moves.length / per); return Math.max(heads[i], l * (v + 24 + capAt(v)[i]) + (l - 1) * CG); });
    if (fits(hs)) return { mode: "tile", v, per, hs };
  }
  for (const cols of [2, 3]) {
    for (let v = 120; v >= 48; v -= 4) {
      const hs = blocks.map((b, i) => { const l = Math.ceil(b.moves.length / cols); return Math.max(heads[i], l * (v + 16) + (l - 1) * 10); });
      if (fits(hs)) return { mode: "row", v, cols, hs };
    }
  }
  return null;
}

// Header columns are measured for real (titles wrap), first at full size, then compact.
function measureHeads(html) {
  const box = el(`<section class="tv" style="visibility:hidden;pointer-events:none"><div class="tv-stage"><div class="tv-board"><div class="tv-blocks">${html.join("")}</div></div></div></section>`);
  document.body.append(box);
  const get = () => [...box.querySelectorAll(".tv-bh")].map((e) => Math.ceil(e.offsetHeight));
  const normal = get();
  box.querySelector(".tv-board").classList.add("dense");
  const dense = get();
  box.remove();
  return { normal, dense };
}

// Tile captions are measured for real at every candidate size (names and loads wrap differently).
function measureCaps(caps) {
  const box = el(`<section class="tv" style="visibility:hidden;pointer-events:none"><div class="tv-stage"><div class="tv-board mode-tile"><div class="tv-blocks">${caps.map((c) => `<div class="tv-cards">${c}</div>`).join("")}</div></div></div></section>`);
  document.body.append(box);
  const brd = box.querySelector(".tv-board"), groups = [...box.querySelectorAll(".tv-cards")];
  const cache = {};
  for (let v = 330; v >= 160; v -= 10) {
    brd.style.setProperty("--vid", `${v}px`);
    cache[v] = groups.map((g) => Math.max(0, ...[...g.querySelectorAll("figcaption")].map((f) => Math.ceil(f.offsetHeight))));
  }
  box.remove();
  return (v) => cache[v];
}

function board(ctx) {
  const { wod, track, blocks } = ctx;
  const d = new Date(wod.date + "T12:00:00");
  const dow = d.toLocaleDateString("en-GB", { weekday: "long" });
  const date = d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
  const heads = blocks.map((b, i) => {
    const tb = totalBox(b);
    const heading = b.moves.length === 1 && /^[\d×x\-–\s@%]+$/.test(b.title || "") ? `${shortName(b.moves[0].name)} ${b.title}` : (b.title || b.label);
    const long = Math.max(...String(heading).split(/\s+/).map((w) => w.length)) >= 9;
    return `<div class="tv-bh${long ? " long" : ""}" data-in="${0.35 + i * 0.15}">
              <p class="tv-lab"><span>${String(i + 1).padStart(2, "0")}</span>${heading.toLowerCase() === String(b.label).toLowerCase() ? "" : esc(b.label)}</p>
              <h2>${esc(heading)}</h2>
              ${b.parts.length > 1 ? `<ol class="tv-parts">${b.parts.map((p, j) => `<li><i>${"ABCDEFGH"[j]}</i>${esc(p.title)}</li>${j < b.parts.length - 1 && p.rest ? `<li class="rest">Rest ${esc(mmss(p.rest))}</li>` : ""}`).join("")}</ol>` : ""}
              ${b.block.name ? `<p class="tv-name-q">“${esc(b.block.name)}”</p>` : ""}
              ${b.tags.length ? `<p class="tv-tags">${b.tags.map((t) => `<span>${esc(t)}</span>`).join("")}</p>` : ""}
              ${tb ? `<p class="tv-cap"><span>${esc(tb.lab)}</span><b>${esc(tb.val)}</b></p>` : ""}
            </div>`;
  });
  const caption = (b, m) => `<figcaption>${m.when ? `<em class="tv-when">${esc(m.when)}</em>` : ""}<b class="tv-amt">${esc(amtOf(b, m))}</b><span class="tv-nm">${esc(shortName(m.name))}</span><span class="tv-load">${esc(m.load || "")}</span></figcaption>`;
  let L = null, dense = false;
  if (blocks.length) {
    const m = measureHeads(heads);
    const capAt = measureCaps(blocks.map((b) => b.moves.map((mv) => `<figure class="tv-card">${caption(b, mv)}</figure>`).join("")));
    L = layout(blocks, m.normal, 34, capAt);
    if (!L) { dense = true; L = layout(blocks, m.dense, 18, capAt); }
    if (!L) {
      // still too tall (5–6 blocks): smallest rows, then shrink the whole board evenly to fit
      const hs = m.dense.map((h, i) => Math.max(h, Math.ceil(blocks[i].moves.length / 3) * 74 - 10));
      const need = hs.reduce((a, x) => a + x, 0) + 18 * (blocks.length - 1);
      L = { mode: "row", v: 48, cols: 3, hs, shrink: Math.min(1, (H - TOP - BOTTOM) / need) };
    }
  }
  let k = 0;   // global card index
  const kit = ctx.kit || [];
  const notes = (ctx.notes || []).map((l) => (/:$/.test(l) ? `<b>${esc(l)}</b>` : `<span>${esc(l)}</span>`)).join("<i>·</i>");
  const node = el(`<div class="tv-board${L ? ` mode-${L.mode}` : ""}${dense ? " dense" : ""}" style="--vid:${L?.v || 0}px;--cols:${L?.cols || 1}">
      <div class="tv-glow" aria-hidden="true"></div>
      <div class="tv-grid" aria-hidden="true"></div>
      <div class="tv-mascot" aria-hidden="true">
        <i class="tv-ring"></i>
        <div class="tv-disc"><i class="tv-glint"></i></div>
        <div class="tv-head"><div class="tv-face"><img class="tv-skull" src="img/panda-skull.png" alt=""><img class="tv-jaw" src="img/panda-jaw.png" alt=""><i class="tv-lid l"></i><i class="tv-lid r"></i><i class="tv-eye l"></i><i class="tv-eye r"></i></div></div>
      </div>
      <i class="tv-rule" aria-hidden="true"></i>
      <header class="tv-top">
        <div class="tv-brand" data-in="0.25"><img class="tv-word" src="img/panda-word-w.png" alt="CrossFit Panda"><span>Daily WOD</span></div>
        <nav class="tv-nav" data-in="0.1">
          <button class="tv-arrow" data-act="prev" ${ctx.nav?.hasPrev ? "" : "disabled"} aria-label="Previous day">‹</button>
          <div class="tv-date"><span>${esc(dow)}</span><b>${esc(date)}</b></div>
          <button class="tv-arrow" data-act="next" ${ctx.nav?.hasNext ? "" : "disabled"} aria-label="Next day">›</button>
        </nav>
        ${(ctx.tracks || []).length > 1
          ? `<div class="tv-tabs" role="tablist" data-in="0.3">${ctx.tracks.map((t, i) => `<button class="tv-tab" role="tab" data-act="track" data-i="${i}" aria-selected="${i === ctx.trackAt}">${esc(t)}</button>`).join("")}</div>`
          : track?.title ? `<p class="tv-track" data-in="0.3">${esc(track.title)}</p>` : ""}
      </header>
      <aside class="tv-kit" data-in="0.45" dir="rtl" aria-label="מה להביא">
        <ul>${kit.map((g) => `<li class="tv-gear${g.drills.length ? " need" : ""}" data-gear="${esc(g.id)}" title="${esc(g.name)}: ${esc(g.why || "")}">
            <span class="tv-gi">${g.icon}</span>
            <span class="tv-gt"><b>${esc(g.he)}</b></span>
            
          </li>`).join("")}</ul>
      </aside>
      ${notes ? `<div class="tv-ticker" data-in="0.6"><p class="tv-tk-lab">Coach</p><div class="tv-tk-win"><div class="tv-tk-run"><p>${notes}<i>◆</i></p><p aria-hidden="true">${notes}<i>◆</i></p></div></div></div>` : ""}
      <div class="tv-blocks"${L?.shrink < 1 ? ` style="transform:scale(${L.shrink.toFixed(3)});width:${((W - 2 * PAD - RAIL_W - RAIL_GAP) / L.shrink).toFixed(0)}px;transform-origin:0 0;bottom:auto"` : ""}>
        ${blocks.map((b, i) => {
          return `<section class="tv-blk" style="height:${L.hs[i]}px">
            ${heads[i]}
            <div class="tv-cards" style="--per:${L.per || L.cols}">
              ${b.moves.map((m) => {
                const j = k++;
                return `<figure class="tv-card" data-card="${j}" data-eq="${esc((m.mv?.equipment || []).join(" "))}" data-pop="${0.5 + i * 0.15 + Math.min(j, 12) * 0.06}" tabindex="0" role="button" aria-label="${esc(shortName(m.name))}">
                  <div class="tv-vid">${m.slot ? `<i class="tv-slot">${esc(m.slot)}</i>` : ""}</div>
                  ${caption(b, m)}
                </figure>`;
              }).join("")}
            </div>
          </section>`;
        }).join("") || `<p class="tv-empty" data-in="0.3">No workout posted for this day.</p>`}
      </div>
    </div>`);

  const moves = blocks.flatMap((b) => b.moves);
  moves.forEach((m, j) => node.querySelector(`[data-card="${j}"] .tv-vid`).prepend(ctx.clip(m.mv)));
  const run = node.querySelector(".tv-tk-run");
  let runW = 0;
  document.fonts?.ready.then(() => (runW = 0));   // re-measure once the fonts are in

  const mascot = node.querySelector(".tv-mascot");
  const ring = node.querySelector(".tv-ring");
  const glint = node.querySelector(".tv-glint");
  const eyes = node.querySelectorAll(".tv-eye");
  const face = node.querySelector(".tv-face");
  const jaw = node.querySelector(".tv-jaw");
  const lids = node.querySelectorAll(".tv-lid");
  const rule = node.querySelector(".tv-rule");

  function render(t) {
    animateIn(node, t);
    // mascot: springs in, then lives: looks around, blinks, chomps, and roars every 8 s (head thrust, jaw drop, shake, eyes flare)
    const p = spring(clamp(t / 1.1));
    mascot.style.opacity = clamp(t / 0.3);
    mascot.style.transform = `translateY(${(1 - p) * -60}px) rotate(${(1 - p) * -18}deg) scale(${0.6 + 0.4 * p})`;
    const m = mascotPose(t);
    face.style.transform = `translateY(${m.ty}px) rotateX(${m.rx}deg) rotateY(${m.ry}deg) rotate(${m.rz}deg) scale(${m.s})`;
    jaw.style.transform = `translateY(${m.jaw}%) rotate(${m.jrz}deg)`;
    lids.forEach((x) => (x.style.transform = `${x.classList.contains("l") ? "rotate(14deg)" : "rotate(-12deg)"} scaleY(${m.lid})`));
    eyes.forEach((x) => (x.style.opacity = (0.1 + 0.9 * m.glow).toFixed(3)));
    ring.style.transform = `rotate(${m.ring}deg)`;
    const g = (t + 1) % 7;
    glint.style.transform = `translateX(${-160 + clamp(g / 1.4) * 320}%) rotate(20deg)`;
    rule.style.transform = `scaleX(${spring(clamp((t - 0.2) / 1.2))})`;
    // news ticker: the coach's text scrolls right to left, seamlessly (two copies side by side)
    if (run) {
      if (!runW) runW = run.firstElementChild.offsetWidth;
      if (runW) run.style.transform = `translateX(${-((Math.max(0, t - 1.5) * TICK_PX) % runW).toFixed(1)}px)`;
    }
  }
  return { node, render, moves, blocks };
}

// The mascot's pose at time t (pure function). Roar: wind-up 0–0.35 s, jaw snaps open by 0.55 s, held with a shake to 1.5 s, closes by 2.1 s.
const ROAR_AT = 2.0, ROAR_EVERY = 8;
function mascotPose(t) {
  const r = t < ROAR_AT ? -1 : (t - ROAR_AT) % ROAR_EVERY;
  const nRoars = t < ROAR_AT ? 0 : Math.floor((t - ROAR_AT) / ROAR_EVERY);
  const wind = r >= 0 && r < 0.35 ? Math.sin((r / 0.35) * Math.PI) : 0;
  const open = r < 0.35 ? 0 : r < 0.55 ? 1 - (1 - (r - 0.35) / 0.2) ** 3 : r < 1.5 ? 1 : r < 2.1 ? 1 - smooth((r - 1.5) / 0.6) : 0;
  const idle = 1 - open;
  // idle: slow look around + a little chomp/pant
  const ry = idle * (17 * Math.sin(t * 0.55) + 5 * Math.sin(t * 1.3 + 1));
  const rx = idle * 5 * Math.sin(t * 0.9) - 9 * open + 8 * wind;
  const shake = open * (r < 1.5 ? 2.6 : 0) * Math.sin(t * 48);
  const rz = idle * 4 * Math.sin(t * 0.45 + 2) + shake - 3 * wind;
  const pant = Math.max(0, Math.sin(t * 2.4)) ** 2;
  const jaw = -0.6 * wind + idle * 1.6 * pant + 6.2 * open;
  // blinks: every 3.7 s, with a double blink every third one
  const b = t % 3.7, b2 = Math.floor(t / 3.7) % 3 === 2 ? (b - 0.28) : -1;
  const lid = Math.max(b < 0.22 ? Math.sin((b / 0.22) * Math.PI) : 0, b2 >= 0 && b2 < 0.22 ? Math.sin((b2 / 0.22) * Math.PI) : 0) * idle;
  return {
    rx: rx.toFixed(2), ry: ry.toFixed(2), rz: rz.toFixed(2), jrz: (shake * 0.6).toFixed(2),
    s: (1 + 0.13 * open - 0.05 * wind + 0.01 * Math.sin(t * 1.6)).toFixed(4),
    ty: (-10 * open + 4 * wind + 2.5 * Math.sin(t * 0.9)).toFixed(2),
    jaw: jaw.toFixed(2), lid: lid.toFixed(3), glow: open,
    ring: (t * 40 + 360 * (nRoars + (r >= 0 ? smooth(clamp((r - 0.35) / 1.6)) : 0))).toFixed(1),
  };
}
const smooth = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x));

// Entrance animations, all pure functions of t.
function animateIn(node, t) {
  for (const e of node.querySelectorAll("[data-in]")) {
    const p = spring(clamp((t - +e.dataset.in) / 0.8));
    e.style.opacity = p;
    e.style.transform = `translateY(${(1 - p) * 30}px)`;
  }
  for (const e of node.querySelectorAll("[data-pop]")) {
    const p = clamp((t - +e.dataset.pop) / 0.7);
    e.style.opacity = clamp(p * 3);
    e.style.setProperty("--pop", back(p));
  }
}

// ---------------------------------------------------------------- player
export function openTV(ctx) {
  const keepFs = !!root;
  closeTV(true);
  const sc = board(ctx);
  root = el(`<section class="tv" role="dialog" aria-label="TV mode">
      <div class="tv-stage">
        <div class="tv-layer"></div>
      </div>
      <div class="tv-focus" hidden></div>
      <button class="tv-x" data-act="exit" aria-label="Exit TV mode">✕</button>
    </section>`);
  root.querySelector(".tv-layer").append(sc.node);
  document.body.append(root);
  document.body.classList.add("tv-on");
  stage = root.querySelector(".tv-stage");
  fit();
  sc.node.querySelectorAll("video").forEach((v) => {
    // the lazy loader sets src once the card is on screen; retry once if a load fails
    v.onerror = () => { if (!v.dataset.retried) { v.dataset.retried = "1"; setTimeout(() => { v.load(); v.play().catch(() => {}); }, 400); } };
  });

  state = { t: keepFs ? 0.2 : 0, last: performance.now(), raf: 0, frozen: false, focus: -1 };
  function frame(now) {
    if (!state.frozen) state.t += Math.min(0.1, (now - state.last) / 1000);
    state.last = now;
    sc.render(state.t);
    state.raf = requestAnimationFrame(frame);
  }
  state.raf = requestAnimationFrame(frame);

  const act = (a, i) => {
    if (a === "prev" && ctx.nav?.hasPrev) ctx.nav.go(-1);
    else if (a === "next" && ctx.nav?.hasNext) ctx.nav.go(1);
    else if (a === "track" && i !== ctx.trackAt) ctx.setTrack?.(i);
    else if (a === "exit") { closeTV(); ctx.onExit?.(); }
    else if (a === "f-close") closeFocus();
    else if (a === "f-prev") openFocus(state.focus - 1);
    else if (a === "f-next") openFocus(state.focus + 1);
  };

  // click a drill: a big view of it (large clip, amount, load, the coach's line); ← → browse, Esc closes
  const focus = root.querySelector(".tv-focus");
  const where = sc.blocks.flatMap((b) => b.moves.map((m) => b));
  function openFocus(j) {
    const n = sc.moves.length;
    if (!n) return;
    j = (j + n) % n;
    state.focus = j;
    const m = sc.moves[j], b = where[j];
    const gear = (ctx.kit || []).filter((g) => (m.mv?.equipment || []).includes(g.id));
    focus.innerHTML = `<div class="tv-f-panel" role="dialog" aria-label="${esc(shortName(m.name))}">
        <div class="tv-f-vid"></div>
        <div class="tv-f-txt">
          <p class="tv-f-blk">${esc(b.title || b.label)}</p>
          ${m.slot || m.when ? `<p class="tv-f-tags">${m.slot ? `<i>${esc(m.slot)}</i>` : ""}${m.when ? `<em>${esc(m.when)}</em>` : ""}</p>` : ""}
          <b class="tv-f-amt">${esc(amtOf(b, m))}</b>
          <h3>${esc(shortName(m.name))}</h3>
          ${m.load ? `<p class="tv-f-load">${esc(m.load)}</p>` : ""}
          ${m.text ? `<p class="tv-f-raw"><span>Coach wrote</span>${esc(m.text)}</p>` : ""}
          ${gear.length ? `<p class="tv-f-gear" dir="rtl">${gear.map((g) => `<span>${g.icon}${esc(g.he)}</span>`).join("")}</p>` : ""}
          <p class="tv-f-n">${j + 1} / ${n}</p>
        </div>
        <button class="tv-f-x" data-act="f-close" aria-label="Close">✕</button>
      </div>
      <button class="tv-f-arrow l" data-act="f-prev" aria-label="Previous drill">‹</button>
      <button class="tv-f-arrow r" data-act="f-next" aria-label="Next drill">›</button>`;
    const v = ctx.clip(m.mv);
    focus.querySelector(".tv-f-vid").append(v);
    const vid = v.tagName === "VIDEO" ? v : v.querySelector?.("video");
    if (vid) { if (!vid.src && vid.dataset.src) vid.src = vid.dataset.src; vid.play?.().catch(() => {}); }
    focus.hidden = false;
    root.classList.add("focus-on");
  }
  function closeFocus() { focus.hidden = true; focus.innerHTML = ""; state.focus = -1; root.classList.remove("focus-on"); }

  root.onclick = (e) => {
    const b = e.target.closest("[data-act]");
    if (b) { if (!b.disabled) act(b.dataset.act, +b.dataset.i); return; }
    if (e.target === focus) return closeFocus();                 // click outside the panel
    const card = e.target.closest(".tv-card");
    if (card) return openFocus(+card.dataset.card);
    const g = e.target.closest(".tv-gear");
    if (g) { const on = !g.classList.contains("pin"); root.querySelectorAll(".tv-gear.pin").forEach((x) => x.classList.remove("pin")); g.classList.toggle("pin", on); mark(on ? g.dataset.gear : null); }
  };
  // hover a gear item: the drills that need it light up (click pins it); hover a drill: its gear lights up
  const mark = (id) => sc.node.querySelectorAll(".tv-card").forEach((c) => c.classList.toggle("uses", !!id && c.dataset.eq.split(" ").includes(id)));
  const pinned = () => root.querySelector(".tv-gear.pin")?.dataset.gear || null;
  root.onmouseover = (e) => {
    const g = e.target.closest(".tv-gear"), c = e.target.closest(".tv-card");
    mark(g ? g.dataset.gear : pinned());
    root.querySelectorAll(".tv-gear").forEach((x) => x.classList.toggle("hot", !!c && c.dataset.eq.split(" ").includes(x.dataset.gear)));
  };
  state.keys = (e) => {
    const f = state.focus >= 0;
    if (e.key === "ArrowLeft") f ? act("f-prev") : act("prev");
    else if (e.key === "ArrowRight") f ? act("f-next") : act("next");
    else if (e.key === "Escape") f ? closeFocus() : act("exit");
    else if (e.key === "Enter" && !f && document.activeElement?.classList.contains("tv-card")) openFocus(+document.activeElement.dataset.card);
    else return;
    e.preventDefault();
    e.stopImmediatePropagation();
  };
  document.addEventListener("keydown", state.keys, true);
  addEventListener("resize", fit);
  // test hook: freeze the board at time t (used by screenshot checks)
  window.__tv = { seek: (t) => { state.t = t; state.frozen = true; }, cards: sc.node.querySelectorAll(".tv-card").length, focus: (j) => openFocus(j) };
  return root;
}

export function closeTV(keepFs = false) {
  if (!root) return;
  cancelAnimationFrame(state.raf);
  document.removeEventListener("keydown", state.keys, true);
  removeEventListener("resize", fit);
  root.remove();
  root = stage = null;
  document.body.classList.remove("tv-on");
  if (!keepFs && document.fullscreenElement) document.exitFullscreen().catch(() => {});
  delete window.__tv;
}
