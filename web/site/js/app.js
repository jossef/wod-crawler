import { program, diagram, mmss } from "./flow.js?v=c71a8da1";
import { openTV } from "./tv.js?v=306f99dc";

const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const S = { index: null, movements: {}, equipment: [], wod: null, pos: 0, track: 0, items: [], focus: -1 };

async function getJSON(url) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

const gearIcon = (id) => $("#gear-icons").content.querySelector(`svg[data-id="${id}"]`)?.cloneNode(true);
const gearName = (id) => S.equipment.find((e) => e.id === id)?.name || id;
const mv = (id) => S.movements[id] || { name: id };
const mvOf = (item) => mv(item?.ids?.[0]);
const isLong = (it) => String(it.amount?.big || "").length > 5;
const unitOf = (it) => (!it.amount || (isLong(it) && it.amount.unit === "reps") ? "" : it.amount.unit || "");
const short = (name) => name.replace(/\s*\(.*\)$/, "");

// ---------------------------------------------------------------- clips
// Looping demo clips load lazily and only play while on screen.
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
const seen = new IntersectionObserver((entries) => {
  for (const e of entries) {
    const v = e.target;
    if (e.isIntersecting) {
      if (!v.src) v.src = v.dataset.src;
      if (!reduceMotion || v.dataset.always) v.play().catch(() => {});
    } else v.pause();
  }
}, { rootMargin: "200px" });

function clip(m, { eager = false, always = false } = {}) {
  if (!m?.clip) {
    const d = document.createElement("div");
    d.className = "noclip";
    const initials = (m?.name || "?").split(/[\s-]+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("");
    d.innerHTML = `<b>${esc(initials)}</b><span>No demo video for this one</span>`;
    return d;
  }
  const v = document.createElement("video");
  v.muted = true; v.loop = true; v.playsInline = true; v.preload = "none";
  v.setAttribute("muted", ""); v.setAttribute("playsinline", "");
  v.setAttribute("aria-label", `${m.name} demo`);
  v.dataset.src = m.clip;
  if (always) v.dataset.always = "1";
  if (eager) { v.src = m.clip; v.autoplay = true; v.play().catch(() => {}); }
  else seen.observe(v);
  return v;
}

// ---------------------------------------------------------------- brief
function loadText(it) {
  const parts = [];
  if (it.load) {
    const l = it.load;
    if (l.what === "box") parts.push(`Box ${l.men}${l.women ? ` · women ${l.women}` : ""}`);
    else if (l.men) parts.push(`${l.count > 1 ? l.count + " × " : ""}${l.men}${l.women ? ` · women ${l.women}` : ""}`);
    else if (l.say) parts.push(l.say);
  }
  if (it.amount?.women) parts.push(`women ${it.amount.women}`);
  if (it.ladder) parts.push(`reps ${it.ladder.join(" → ")}`);
  if (it.extras) parts.push(...it.extras);
  return parts.join(" · ");
}

function stations(block) {
  return [...new Set(block.items.filter((i) => i.slot).map((i) => i.slot))];
}

// ---- whiteboard text: "15", "400m", "21-15-9", "43/30 kg"
const UNIT_TIGHT = new Set(["m", "km"]);
function amtText(it, b) {
  if (it.ladder) {
    const seq = it.ladder.join("-");
    return b.board?.title === `${seq} for time` ? "" : seq;   // heading already carries the ladder
  }
  const a = it.amount;
  if (!a) return "";
  const big = a.women ? `${a.big}/${a.women}` : String(a.big);
  const unit = { reps: "", rep: "", "each side": "/side", "m each side": "m/side" }[a.unit] ?? a.unit;
  if (!unit) return big;
  return UNIT_TIGHT.has(unit) || unit.startsWith("/") || unit.startsWith("m/") ? `${big}${unit}` : `${big} ${unit}`;
}
function loadShort(it, { every = true } = {}) {
  const l = it.load;
  const bits = [];
  if (l) {
    if (l.men && l.women) {
      const [mv, mu] = l.men.split(" "), [wv, wu] = l.women.split(" ");
      const pair = mu === wu ? `${mv}/${wv} ${mu}` : `${l.men}/${l.women}`;
      bits.push((l.count > 1 ? `${l.count}×` : "") + pair);
    } else if (l.men) bits.push((l.count > 1 ? `${l.count}×` : "") + l.men);
    else if (l.say) bits.push(l.say);
  }
  // skip extras the name already says ("Strict Pull-Up" + "strict: no swing")
  const nm = it.name.toLowerCase();
  if (it.extras) bits.push(...it.extras.filter((x) => !nm.includes(x.split(/[\s:]/)[0].toLowerCase())));
  if (every && it.every) bits.unshift(it.every.toLowerCase());   // "every 3 min" interrupt inside an AMRAP
  return bits.join(" · ");
}

function line(it, b, idx) {
  const m = mvOf(it);
  const li = document.createElement("li");
  li.className = "ln";
  li.tabIndex = 0;
  li.style.animationDelay = `${Math.min(idx, 10) * 25}ms`;
  const st = stations(b);
  const amt = amtText(it, b);
  const load = loadShort(it);
  li.setAttribute("aria-label", `${amt} ${it.name} ${load}`.trim());
  li.innerHTML = `${it.slot ? `<span class="ln-slot st-${"abcdef"[st.indexOf(it.slot) % 6]}">${esc(it.slot)}</span>` : ""}
    <span class="ln-thumb">${m.ai ? '<i class="ln-ai" title="AI-generated demo">AI</i>' : ""}</span>
    <span class="ln-text">${amt ? `<b class="ln-amt">${esc(amt)}</b> ` : ""}<span class="ln-name">${esc(it.name)}</span>${load ? ` <span class="ln-load">${esc(load)}</span>` : ""}</span>`;
  $(".ln-thumb", li).prepend(clip(m));
  const open = () => openFocus(it);
  li.onclick = open;
  li.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } };
  return li;
}

function renderBrief() {
  const w = S.wod, track = w.plan[S.track];
  const d = new Date(w.date + "T12:00:00");
  $("#dow").textContent = d.toLocaleDateString("en-GB", { weekday: "long" });
  $("#date").textContent = d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  $("#prev").disabled = S.pos >= S.index.wods.length - 1;
  $("#next").disabled = S.pos <= 0;
  document.title = `WOD · ${d.toLocaleDateString("en-GB", { day: "numeric", month: "short" })}`;

  const tabs = $("#tracks");
  tabs.replaceChildren(...w.plan.map((t, i) => {
    const b = document.createElement("button");
    b.className = "track"; b.role = "tab"; b.textContent = t.title;
    b.setAttribute("aria-selected", String(i === S.track));
    b.onclick = () => { S.track = i; route(); renderBrief(); };
    return b;
  }));
  tabs.hidden = w.plan.length < 2;

  S.items = [];
  const parts = $("#parts");
  if (!track) {
    $("#hero-title").textContent = "Rest day";
    $("#stats").textContent = ""; $("#gear-list").replaceChildren();
    $("#start").hidden = true;
    parts.innerHTML = '<p class="none">No workout posted for this day.</p>';
    return;
  }
  $("#start").hidden = false;

  // summary row
  const blocks = track.sections.flatMap((s) => s.blocks);
  const known = blocks.map((b) => program(b).clock.secs).filter(Boolean);
  const est = known.reduce((a, b) => a + b, 0) + (blocks.length - known.length) * 12 * 60;
  $("#hero-title").textContent = track.title;
  $("#stats").textContent = `~${Math.round(est / 60 / 5) * 5 || 5} min`;

  // gear: small toggle chips (tap = packed)
  const key = `gear:${w.id}`;
  const packed = new Set(JSON.parse(localStorage.getItem(key) || "[]"));
  $("#gear-list").replaceChildren(...track.equipment.map((need) => {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.className = "gchip";
    b.title = `For ${need.movements.map((m) => mv(m).name.toLowerCase()).join(", ")}`;
    b.setAttribute("aria-pressed", String(packed.has(need.id)));
    b.append(gearIcon(need.id) || "", gearName(need.id));
    b.onclick = () => {
      packed.has(need.id) ? packed.delete(need.id) : packed.add(need.id);
      b.setAttribute("aria-pressed", String(packed.has(need.id)));
      localStorage.setItem(key, JSON.stringify([...packed]));
    };
    li.append(b);
    return li;
  }));

  // whiteboard blocks
  parts.replaceChildren();
  let n = 0;
  track.sections.forEach((sec, si) => {
    sec.blocks.forEach((b, bi) => {
      const el = document.createElement("article");
      el.className = "board";
      el.style.animationDelay = `${n * 50}ms`;
      const title = b.board?.title || b.headline || "";
      const tags = b.board?.tags || [];
      const label = bi === 0 ? sec.title : "";
      el.innerHTML = `<header class="b-head">
          ${label || b.name ? `<p class="b-label">${esc(label)}${label && b.name ? " · " : ""}${b.name ? `<span class="b-name">“${esc(b.name)}”</span>` : ""}</p>` : ""}
          <div class="b-title">${title ? `<h3>${esc(title)}</h3>` : ""}${tags.map((t) => `<span class="b-tag">${esc(t)}</span>`).join("")}
            ${b.explain.length ? '<button class="b-info" aria-expanded="false" title="What does this mean?">?</button>' : ""}</div>
          ${b.explain.length ? `<p class="b-explain" hidden>${b.explain.map(esc).join(" ")}</p>` : ""}
        </header>`;
      const info = $(".b-info", el);
      if (info) info.onclick = () => {
        const p = $(".b-explain", el), open = p.hidden;
        p.hidden = !open; info.setAttribute("aria-expanded", String(open));
      };
      const ol = document.createElement("ol");
      ol.className = "lines";
      let k = 0;
      for (const it of b.items) {
        if (it.connector || !it.ids) {
          const li = document.createElement("li");
          li.className = "ln-sep";
          li.textContent = it.connector || it.say || "Rest";
          ol.append(li);
          continue;
        }
        it._where = `${sec.title}${title ? ` · ${title}` : ""}`;
        S.items.push(it);
        ol.append(line(it, b, k++));
      }
      el.append(ol);
      if (b.notes.length) el.insertAdjacentHTML("beforeend", `<p class="b-notes">${b.notes.map(esc).join(" · ")}</p>`);
      parts.append(el);
      n++;
    });
  });
  parts.dataset.count = String(n);
  $("#raw").textContent = w.raw;
  $("#source").href = w.url || "#";
}

// ---------------------------------------------------------------- focus dialog
function openFocus(item) {
  S.focus = S.items.indexOf(item);
  renderFocus();
  const dlg = $("#focus");
  if (!dlg.open) dlg.showModal();
}

function renderFocus(showOriginal = false) {
  const it = S.items[S.focus];
  if (!it) return;
  const m = mvOf(it);
  const stage = $("#f-stage");
  stage.classList.toggle("yt", showOriginal);
  if (showOriginal && m.source) {
    stage.innerHTML = `<iframe src="https://www.youtube-nocookie.com/embed/${encodeURIComponent(m.source.youtube)}?autoplay=1&rel=0&modestbranding=1&playsinline=1"
      title="${esc(m.source.name)} — CrossFit" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe>`;
  } else {
    stage.replaceChildren(clip(m, { eager: true, always: true }));
  }
  $("#f-where").textContent = it._where || "";
  $("#f-amount").innerHTML = it.amount ? `<b>${esc(it.amount.big)}</b><small>${esc(unitOf(it))}</small>` : "";
  $("#f-amount").classList.toggle("long", isLong(it));
  $("#f-name").textContent = it.name;
  $("#f-load").textContent = loadText(it);
  $("#f-note").textContent = !m.clip ? "We don't have a demo video for this movement yet."
    : m.ai ? "AI-generated demo, made to match the CrossFit studio videos. Not an official CrossFit video."
    : m.similar ? `The video shows a close variation: ${m.source?.name || "a similar movement"}.` : "";
  const gear = $("#f-gear");
  gear.replaceChildren(...(m.equipment || []).map((g) => {
    const row = document.createElement("div");
    row.append(gearIcon(g) || "", `Bring your ${gearName(g).toLowerCase()}`);
    return row;
  }));
  const orig = $("#f-original");
  orig.hidden = !m.source;
  $("#f-original span").textContent = showOriginal ? "Back to the loop" : "Watch full CrossFit video";
  orig.onclick = () => renderFocus(!showOriginal);
  const link = $("#f-link");
  link.hidden = !m.source;
  if (m.source) link.href = m.source.url;
  $("#f-prev").disabled = S.focus <= 0;
  $("#f-next").disabled = S.focus >= S.items.length - 1;
}

const focusStep = (d) => { const n = S.focus + d; if (n >= 0 && n < S.items.length) { S.focus = n; renderFocus(); } };
$("#f-prev").onclick = () => focusStep(-1);
$("#f-next").onclick = () => focusStep(1);
$("#f-close").onclick = () => $("#focus").close();
$("#focus").addEventListener("close", () => { $("#f-stage").replaceChildren(); });
$("#focus").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });

// ---------------------------------------------------------------- sound
let audio, muted = localStorage.getItem("muted") === "1";
function beep(freq = 880, dur = 0.12, vol = 0.18) {
  if (muted) return;
  try {
    audio = audio || new AudioContext();
    const o = audio.createOscillator(), g = audio.createGain();
    o.type = "sine"; o.frequency.value = freq;
    g.gain.setValueAtTime(vol, audio.currentTime);
    g.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime + dur);
    o.connect(g).connect(audio.destination);
    o.start(); o.stop(audio.currentTime + dur);
  } catch { /* audio unavailable */ }
}
function syncSound() {
  $("#hud-sound-wave").style.opacity = muted ? 0.15 : 1;
  $("#hud-sound").setAttribute("aria-label", muted ? "Sound off" : "Sound on");
}

// ---------------------------------------------------------------- guided workout
const P = { blocks: [], bi: 0, si: 0, elapsed: 0, running: false, phase: "idle", times: [], lastWin: -1, restStart: 0 };
let shown = null;

function showVideo(item) {
  const box = $("#p-video");
  const key = item ? mvOf(item).clip || item.name : "rest";
  if (key === shown) return;
  shown = key;
  const frame = document.createElement("div");
  frame.className = "frame";
  if (item) frame.append(clip(mvOf(item), { eager: true, always: true }));
  else frame.innerHTML = '<div class="rest-art"><b>Rest</b><span>Breathe. Get ready.</span></div>';
  box.replaceChildren(frame);
}

function startWorkout() {
  const track = S.wod.plan[S.track];
  P.blocks = track.sections.flatMap((sec, si) => sec.blocks.map((b) => ({ sec, si, block: b, prog: program(b) })))
    .filter((x) => x.prog.steps.length);
  if (!P.blocks.length) return;
  P.bi = 0; P.times = [];
  if ($("#focus").open) $("#focus").close();
  document.body.dataset.mode = "play";
  $("#play").hidden = false;
  intro();
}

function intro() {
  const B = P.blocks[P.bi];
  P.phase = "intro"; P.running = false;
  const total = P.blocks.length;
  const seenIds = new Set();
  const moves = B.block.items.filter((i) => i.ids && !seenIds.has(i.ids[0]) && seenIds.add(i.ids[0]));
  showOverlay({
    eyebrow: `Part ${B.si + 1} · ${B.sec.title}${total > 1 ? ` — ${P.bi + 1} of ${total}` : ""}`,
    title: B.block.board?.title || B.block.headline || B.sec.title,
    text: B.block.explain.join(" "),
    moves,
    diagram: diagram(B.block),
    primary: P.bi === 0 ? "I'm ready" : "Start", onPrimary: countdown,
    secondary: "Exit", onSecondary: exitWorkout,
  });
  P.si = 0; P.elapsed = 0; P.lastWin = -1;
  renderStep(true);
}

function showOverlay(o) {
  $("#overlay").hidden = false;
  $(".ov-card").hidden = false;
  $("#countdown").hidden = true;
  $("#ov-eyebrow").textContent = o.eyebrow || "";
  $("#ov-title").textContent = o.title || "";
  $("#ov-text").innerHTML = o.html || esc(o.text || "");
  const mv = $("#ov-moves");
  mv.replaceChildren(...(o.moves || []).map((it) => {
    const f = document.createElement("figure");
    f.append(clip(mvOf(it), { eager: true, always: true }));
    f.insertAdjacentHTML("beforeend", `<figcaption>${esc([it.amount?.big, it.amount?.unit === "reps" ? "" : it.amount?.unit].filter(Boolean).join(" "))} ${esc(short(it.name))}</figcaption>`);
    return f;
  }));
  $("#ov-diagram").innerHTML = o.diagram || "";
  $("#ov-primary").textContent = o.primary || "Go";
  $("#ov-primary").onclick = o.onPrimary;
  $("#ov-secondary").textContent = o.secondary || "";
  $("#ov-secondary").onclick = o.onSecondary || null;
  setTimeout(() => $("#ov-primary").focus(), 50);
}

function countdown() {
  $(".ov-card").hidden = true;
  $("#ov-moves").replaceChildren();
  const cd = $("#countdown");
  cd.hidden = false;
  P.phase = "countdown";
  let n = 3;
  const step = () => {
    if (P.phase !== "countdown") return;
    if (n === 0) {
      cd.textContent = "GO";
      cd.classList.remove("tick"); void cd.offsetWidth; cd.classList.add("tick");
      beep(1320, 0.35, 0.22);
      setTimeout(() => { $("#overlay").hidden = true; }, 450);
      P.phase = "run"; P.running = true; P.elapsed = 0; P.lastWin = 0;
      renderStep(true);
      return;
    }
    cd.textContent = n;
    cd.classList.remove("tick"); void cd.offsetWidth; cd.classList.add("tick");
    beep(660, 0.15);
    n--;
    setTimeout(step, 900);
  };
  step();
}

const cur = () => P.blocks[P.bi];
const stepAt = (i) => cur()?.prog.steps[i];

function windowAt(t) {
  const W = cur().prog.windows;
  if (!W.length) return -1;
  const i = W.findIndex((w) => t >= w.start && t < w.end);
  return i < 0 ? W.length : i;
}

function done() {
  if (P.phase === "intro") return countdown();
  if (P.phase !== "run") return;
  beep(990, 0.07, 0.12);
  const prog = cur().prog;
  const st = stepAt(P.si);
  if (P.waiting) {                       // waiting for the next EMOM window -> start it now
    const next = prog.windows[windowAt(P.elapsed) + 1];
    if (next) { P.elapsed = next.start; P.lastWin = windowAt(P.elapsed); }
    P.waiting = false;
    return renderStep(true);
  }
  if (P.si >= prog.steps.length - 1) return finishBlock();
  const nxt = stepAt(P.si + 1);
  if (prog.windows.length && st && nxt.window > st.window && nxt.window > windowAt(P.elapsed)) {
    P.si++;                              // finished this window early: rest until the next one
    P.waiting = true;
    return renderStep(true);
  }
  P.si++;
  if (stepAt(P.si).type === "rest") P.restStart = P.elapsed;
  renderStep(true);
}

function back() {
  if (P.phase !== "run" || P.si === 0) return;
  P.waiting = false;
  P.si--;
  if (stepAt(P.si).type === "rest") P.restStart = P.elapsed;
  renderStep(true);
}

function finishBlock() {
  P.times.push({ label: cur().block.headline || cur().sec.title, secs: P.elapsed, part: cur().sec.title });
  P.running = false;
  P.waiting = false;
  beep(523, 0.18); setTimeout(() => beep(784, 0.25), 180);
  if (P.bi >= P.blocks.length - 1) return finished();
  P.bi++;
  intro();
}

function finished() {
  P.phase = "done";
  const rows = P.times.map((t) => `<div><span>${esc(t.part)} — ${esc(t.label)}</span><b>${mmss(t.secs)}</b></div>`).join("");
  showOverlay({
    eyebrow: "Workout complete", title: "Nice work.",
    html: `Here's how long each part took:<div class="summary">${rows}</div>`,
    primary: "Back to the plan", onPrimary: exitWorkout,
  });
}

function exitWorkout() {
  P.phase = "idle"; P.running = false; P.waiting = false;
  $("#overlay").hidden = true;
  $("#play").hidden = true;
  $("#p-video").replaceChildren(); shown = null;
  $("#ov-moves").replaceChildren();
  document.body.dataset.mode = "brief";
}

function togglePause() {
  if (P.phase !== "run") return;
  P.running = !P.running;
  $("#hud-pause-icon").setAttribute("d", P.running ? "M8 5v14M16 5v14" : "M8 5l11 7-11 7z");
  $("#hud-clock-label").textContent = P.running ? clockLabel() : "Paused";
  $("#p-video video")?.[P.running ? "play" : "pause"]();
}

function clockLabel() {
  const c = cur().prog.clock;
  return c.mode === "down" ? "Time left" : c.cap ? `Time · cap ${mmss(c.cap)}` : "Time";
}

function renderStep(swap) {
  const B = cur();
  if (!B) return;
  const { steps, windows } = B.prog;
  const st = steps[Math.min(P.si, steps.length - 1)];
  const card = $("#hud-card");
  $("#hud-part").textContent = `Part ${B.si + 1} · ${B.sec.title}`;
  $("#hud-headline").textContent = B.block.headline || "";
  $("#hud-clock-label").textContent = clockLabel();
  const f = B.block.flow || {};
  let round = "";
  if (st.rounds && st.rounds > 1) round = (f.type === "sets" || f.type === "complex" ? "Set" : "Round") + ` ${st.round} of ${st.rounds}`;
  else if (st.round && f.type === "amrap") round = `Round ${st.round}`;
  if (windows.length && st.window != null) {
    const w = windows[st.window];
    round = w.station ? `Station ${w.station} · round ${st.round} of ${st.rounds}` : w.label.startsWith("Set") ? `Set ${st.round} of ${st.rounds}` : w.label;
  }

  card.classList.toggle("resting", st.type === "rest" || !!P.waiting);
  $(".p-amount").classList.toggle("long", st.type === "move" && !P.waiting && isLong(st.item));
  if (P.waiting) {
    $("#hud-round").textContent = "Nice — that one's done";
    $("#hud-big").textContent = "Rest";
    $("#hud-unit").textContent = "";
    $("#hud-name").textContent = "Until the next start";
    $("#hud-load").textContent = "Breathe. Set up for what's next.";
    $("#hud-done-label").textContent = "Start now";
    showVideo(null);
  } else if (st.type === "rest") {
    $("#hud-round").textContent = round;
    $("#hud-big").textContent = mmss(st.timer);
    $("#hud-unit").textContent = "";
    $("#hud-name").textContent = st.say || "Rest";
    $("#hud-load").textContent = st.soft ? "Rest as long as you need, then tap when ready." : "";
    $("#hud-done-label").textContent = "Skip rest";
    showVideo(null);
  } else {
    const it = st.item;
    $("#hud-round").textContent = round + (st.note ? ` · ${st.note}` : "");
    $("#hud-big").textContent = it.amount?.big || "";
    $("#hud-unit").textContent = unitOf(it);
    $("#hud-name").textContent = it.name;
    $("#hud-load").textContent = loadText(it);
    $("#hud-done-label").textContent = P.si >= steps.length - 1 ? "Finish" : "Done";
    showVideo(it);
  }
  const nxt = steps.slice(P.si + 1).find((s) => s.type === "move");
  const nb = $("#hud-next");
  nb.replaceChildren();
  if (nxt && !P.waiting) {
    nb.append(clip(mvOf(nxt.item), { eager: true, always: true }));
    nb.insertAdjacentHTML("beforeend", `<div><small>Up next</small><strong>${esc([nxt.item.amount?.big, nxt.item.amount?.unit === "reps" ? "" : nxt.item.amount?.unit].filter(Boolean).join(" "))} ${esc(nxt.item.name)}</strong></div>`);
  }
  $("#hud-bar").style.width = `${Math.min(100, ((P.bi + (P.si + 1) / steps.length) / P.blocks.length) * 100)}%`;
  if (swap) { card.classList.remove("swap"); void card.offsetWidth; card.classList.add("swap"); }
}

function tick(dt) {
  if (P.phase !== "run" || !P.running) return;
  P.elapsed += dt;
  const prog = cur().prog;
  const c = prog.clock;
  if (prog.windows.length) {             // EMOM / intervals: auto-advance at window boundaries
    const w = windowAt(P.elapsed);
    if (w !== P.lastWin) {
      P.lastWin = w;
      if (w >= prog.windows.length) return finishBlock();
      const first = prog.steps.findIndex((s) => s.window === w);
      if (first >= 0 && (stepAt(P.si).window < w || P.waiting)) {
        P.si = first; P.waiting = false;
        if (stepAt(P.si).type === "rest") P.restStart = P.elapsed;
        beep(prog.windows[w].kind === "rest" ? 520 : 1100, 0.25, 0.2);
        renderStep(true);
      }
    }
    const left = prog.windows[w]?.end - P.elapsed;
    if (left <= 3.05 && left > 0 && Math.ceil(left) !== P.lastBeep) { P.lastBeep = Math.ceil(left); beep(700, 0.08, 0.12); }
    $("#hud-window").textContent = left > 0 ? `${P.waiting ? "next start" : "this one ends"} in ${mmss(Math.ceil(left))}` : "";
  } else {
    $("#hud-window").textContent = "";
  }
  const st = stepAt(P.si);
  if (st?.type === "rest" && !prog.windows.length) {
    const left = st.timer - (P.elapsed - P.restStart);
    $("#hud-big").textContent = mmss(Math.max(0, Math.ceil(left)));
    if (left <= 0) { beep(1100, 0.2); P.si = Math.min(P.si + 1, prog.steps.length - 1); renderStep(true); }
  }
  if (c.mode === "down") {
    const left = c.secs - P.elapsed;
    $("#hud-clock").textContent = mmss(Math.max(0, Math.ceil(left)));
    if (left <= 0) return finishBlock();
    if (!prog.windows.length && left <= 3.05 && Math.ceil(left) !== P.lastBeep) { P.lastBeep = Math.ceil(left); beep(700, 0.08); }
  } else {
    $("#hud-clock").textContent = mmss(Math.floor(P.elapsed));
    if (c.cap && P.elapsed >= c.cap) return finishBlock();
  }
}

let last = performance.now();
(function loop(now) {
  tick(Math.min((now - last) / 1000, 0.25));
  last = now;
  requestAnimationFrame(loop);
})(performance.now());

// ---------------------------------------------------------------- navigation
function route() {
  const id = S.index.wods[S.pos].id;
  const h = `#${id}${S.track ? `/${S.track}` : ""}`;
  if (location.hash !== h) history.replaceState(null, "", h);
}

async function show(pos, track = 0) {
  S.pos = Math.max(0, Math.min(pos, S.index.wods.length - 1));
  S.wod = await getJSON(`data/wods/${S.index.wods[S.pos].id}.json`);
  S.track = Math.min(track, Math.max(0, S.wod.plan.length - 1));
  route();
  renderBrief();
  window.scrollTo({ top: 0, behavior: "instant" });
}

function fromHash() {
  const [id, t] = location.hash.slice(1).split("/");
  const pos = S.index.wods.findIndex((w) => w.id === id || w.date === id);
  return { pos: pos < 0 ? 0 : pos, track: Number(t) || 0 };
}

$("#prev").onclick = () => show(S.pos + 1);
$("#next").onclick = () => show(S.pos - 1);
$("#home").onclick = () => show(0);
$("#start").onclick = () => startTV(true);

// ---------------------------------------------------------------- TV mode (preview, not a timer)
// The coach's own text for this track (from the raw post), for the TV news ticker.
function coachNotes(w, track) {
  const lines = String(w.raw || "").split("\n").map((l) => l.trim());
  const names = w.plan.map((t) => String(t.name || "").toLowerCase());
  const at = lines.findIndex((l) => l.toLowerCase() === String(track.name || "").toLowerCase());
  let out = at < 0 ? lines : lines.slice(at + 1);
  const end = out.findIndex((l) => names.includes(l.toLowerCase()));
  if (end >= 0) out = out.slice(0, end);
  return out.filter(Boolean);
}
function startTV(full) {
  const w = S.wod, track = w.plan[S.track];
  if (!track) return;
  // one TV block per section: blocks of the same section are one workout ("EMOM 4 · rest 2:00 · EMOM 4")
  const blocks = track.sections.map((sec) => {
    const bs = sec.blocks.filter((b) => b.items.some((i) => i.ids));
    if (!bs.length) return null;
    const one = bs.length === 1;
    const parts = bs.map((b) => ({
      block: b, title: b.board?.title || b.headline || b.items.filter((i) => i.ids).map((i) => i.text).join(" + "),
      rest: b.items.filter((i) => i.rest && !i.ids).reduce((a, i) => a + i.rest, 0),
    }));
    const moves = bs.flatMap((b, pi) => b.items.filter((i) => i.ids).map((it) => {
      const when = /^\s*(odd|even)\b/i.exec(it.text || "")?.[1];
      const pct = /(\d+(?:\s*[-–]\s*\d+)?\s*%)/.exec(it.text || "")?.[1];
      return {
        id: it.ids[0], text: it.text, name: it.name, slot: one ? it.slot : (it.slot || "ABCDEFGH"[pi]), part: pi,
        when: when ? `${when[0].toUpperCase()}${when.slice(1).toLowerCase()} min` : (it.every || ""),
        amt: amtText(it, b), load: loadShort(it, { every: false }) || (pct ? pct.replace(/\s+/g, "") : ""), mv: mvOf(it),
      };
    }));
    const note = bs[0].notes?.[0];
    return {
      block: bs[0], parts, label: sec.title,
      title: one ? (bs[0].board?.title || bs[0].headline || sec.title) : (note || sec.title),
      tags: one ? (bs[0].board?.tags || []) : [], kind: bs[0].flow?.type, moves,
    };
  }).filter(Boolean);
  // a ladder like "21 Box Jump 60/50 cm … 15 Box Jump … 9 Box Jump": the load carries down
  for (const b of blocks) {
    const seen = {};
    for (const m of b.moves) { if (m.load) seen[m.id] = m.load; else if (seen[m.id]) m.load = seen[m.id]; }
  }
  if ($("#focus").open) $("#focus").close();
  openTV({
    wod: w, track, blocks,
    // ‹ = older day, › = newer day (index 0 is the newest)
    nav: {
      hasPrev: S.pos < S.index.wods.length - 1, hasNext: S.pos > 0,
      go: async (d) => {
        // stay on the same tab ("Endurance") if the other day has one by that name
        const name = track.title;
        await show(S.pos - d);
        const i = S.wod.plan.findIndex((t) => t.title === name);
        if (i > 0) { S.track = i; route(); renderBrief(); }
        startTV(false);
      },
    },
    // my gear (the items with a Hebrew name), each on/off for this workout with the drills that need it
    kit: S.equipment.filter((e) => e.he).map((e) => {
      const need = track.equipment.find((n) => n.id === e.id);
      return { id: e.id, he: e.he, name: e.name, why: e.why, icon: gearIcon(e.id)?.outerHTML || "",
        drills: need ? [...new Set(need.movements.map((id) => mv(id).name))] : [] };
    }),
    notes: coachNotes(w, track),
    // "Class workout" / "Endurance" tabs: same day, other track
    tracks: w.plan.map((t) => t.title), trackAt: S.track,
    setTrack: (i) => { S.track = i; route(); renderBrief(); startTV(false); },
    clip: (m) => clip(m, { always: true }),   // lazy: loads when its scene mounts
  });
  if (full && document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(() => {});
}
$("#hud-done").onclick = done;
$("#hud-prev").onclick = back;
$("#hud-pause").onclick = togglePause;
$("#hud-exit").onclick = exitWorkout;
$("#hud-sound").onclick = () => { muted = !muted; localStorage.setItem("muted", muted ? "1" : "0"); syncSound(); };
syncSound();
addEventListener("scroll", () => $(".top").classList.toggle("scrolled", scrollY > 4), { passive: true });

document.addEventListener("keydown", (e) => {
  if (e.target.closest("input, textarea")) return;
  if (document.body.dataset.mode === "play") {
    if (e.code === "Space" || e.key === "Enter") {
      e.preventDefault();
      if (!$("#overlay").hidden && P.phase !== "intro" && P.phase !== "done") return;
      P.phase === "done" ? exitWorkout() : done();
    } else if (e.key === "ArrowRight") done();
    else if (e.key === "ArrowLeft") back();
    else if (e.key.toLowerCase() === "p") togglePause();
    else if (e.key === "Escape") exitWorkout();
    return;
  }
  if ($("#focus").open) {
    if (e.key === "ArrowLeft") focusStep(-1);
    if (e.key === "ArrowRight") focusStep(1);
    return;
  }
  if (e.key.toLowerCase() === "t" && !document.body.classList.contains("tv-on")) { startTV(true); return; }
  if (e.key === "ArrowLeft" && !$("#prev").disabled) show(S.pos + 1);
  if (e.key === "ArrowRight" && !$("#next").disabled) show(S.pos - 1);
});
addEventListener("hashchange", () => {
  if (document.body.dataset.mode === "play") return;
  const { pos, track } = fromHash();
  if (pos !== S.pos) show(pos, track);
  else if (track !== S.track) { S.track = track; renderBrief(); }
});

// ---------------------------------------------------------------- live update
// The server (serve.py) follows upstream and rebuilds site/data; the published site is rebuilt by CI.
// Either way the open page polls data/version.json: new data re-renders in place (TV mode and
// fullscreen stay on; whenever a new workout appears the page jumps to it, whatever day was showing), new code reloads.
const POLL_MS = 60_000;
let version = null;
async function liveUpdate() {
  let v;
  try { v = await getJSON("data/version.json"); } catch { return; }   // offline / mid-deploy: next time
  if (!version) { version = v; return; }
  if (v.app !== version.app) {
    if (S.pos === 0) history.replaceState(null, "", location.pathname + location.search);   // stay on "newest"
    location.reload();
    return;
  }
  if (v.data === version.data || document.body.dataset.mode === "play" || $("#focus").open) return;
  const oldLatest = S.index.latest, id = S.index.wods[S.pos]?.id, track = S.track;
  [S.index, S.movements, S.equipment] = await Promise.all([
    getJSON("data/index.json"), getJSON("data/movements.json"), getJSON("data/equipment.json"),
  ]);
  version = v;
  const keep = S.index.wods.findIndex((w) => w.id === id);
  const fresh = S.index.latest !== oldLatest;   // a new workout landed: go to it
  await show(fresh || keep < 0 ? 0 : keep, fresh ? 0 : track);
  if (document.body.classList.contains("tv-on")) startTV(false);
  console.info("[live] updated to", S.index.latest);
}
setInterval(liveUpdate, POLL_MS);
addEventListener("visibilitychange", () => document.visibilityState === "visible" && liveUpdate());

(async function boot() {
  try {
    [S.index, S.movements, S.equipment] = await Promise.all([
      getJSON("data/index.json"), getJSON("data/movements.json"), getJSON("data/equipment.json"),
    ]);
    const { pos, track } = fromHash();
    await show(pos, track);
    // TV board is the home view; ?list opens the plain page (✕ in TV also gets there)
    if (!new URLSearchParams(location.search).has("list")) startTV(false);
    liveUpdate();
  } catch (err) {
    console.error(err);
    $("#parts").innerHTML = `<p class="none">Couldn't load the workout.</p>`;
  }
})();
