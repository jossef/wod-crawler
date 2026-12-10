// Turn a plain-language plan block into (1) a playable step program and (2) a flow diagram.

const moves = (block) => block.items.filter((i) => i.ids);

function withReps(item, reps) {
  if (reps == null) return item;
  return { ...item, amount: { ...(item.amount || {}), big: String(reps), unit: reps === 1 ? "rep" : "reps",
                              women: undefined, say: `${reps} reps` } };
}

/**
 * Program for one block:
 *  { steps:[{type:'move'|'rest', item, round, rounds, window, timer}], windows:[{start,end,label,kind}],
 *    clock:{mode:'down'|'up', secs}, label }
 */
export function program(block) {
  const f = block.flow || {};
  const items = moves(block);
  const steps = [];
  const windows = [];
  let clock = { mode: "up" };
  const restSecs = 90;
  const pushRound = (r, R, reps, win) => {
    for (const it of block.items) {
      if (it.ids) {
        const rep = it.ladder ? it.ladder[r - 1] ?? it.ladder.at(-1) : reps;
        steps.push({ type: "move", item: it.amount && !it.ladder ? it : withReps(it, rep), round: r, rounds: R, window: win });
      } else if (it.rest) {
        steps.push({ type: "rest", timer: it.rest, round: r, rounds: R, window: win, say: it.say });
      }
    }
  };

  switch (f.type) {
    case "amrap": {
      const R = 60;
      for (let r = 1; r <= R; r++) pushRound(r, null);
      clock = { mode: "down", secs: f.duration || 600 };
      break;
    }
    case "emom": {
      const I = f.interval || 60, R = f.rounds || 10;
      const stations = [...new Set(items.map((i) => i.slot).filter(Boolean))];
      for (let k = 0; k < R; k++) {
        const station = stations.length ? stations[k % stations.length] : null;
        const list = station ? items.filter((i) => i.slot === station) : items;
        windows.push({ start: k * I, end: (k + 1) * I, label: station ? `Station ${station}` : `Set ${k + 1}`, kind: "work", station });
        for (const it of list) steps.push({ type: "move", item: it, round: k + 1, rounds: R, window: k });
      }
      clock = { mode: "down", secs: I * R };
      break;
    }
    case "intervals": {
      const W = f.work || 60, Rs = f.rest || 0, R = f.rounds || 1;
      let t = 0;
      for (let r = 0; r < R; r++) {
        windows.push({ start: t, end: t + W, label: `Work ${r + 1}/${R}`, kind: "work" });
        const w = windows.length - 1;
        for (let rep = 0; rep < 8; rep++) for (const it of items) steps.push({ type: "move", item: it, round: r + 1, rounds: R, window: w });
        t += W;
        if (Rs) {
          windows.push({ start: t, end: t + Rs, label: "Rest", kind: "rest" });
          steps.push({ type: "rest", timer: Rs, round: r + 1, rounds: R, window: windows.length - 1, say: "Rest" });
          t += Rs;
        }
      }
      clock = { mode: "down", secs: t };
      break;
    }
    case "sets":
    case "complex": {
      const S = f.sets || (f.reps ? f.reps.length : 3);
      for (let s = 0; s < S; s++) {
        items.forEach((it, i) => {
          let rep = null;
          if (f.type === "complex") rep = f.reps[i] ?? f.reps.at(-1);
          else if (f.reps && !it.amount) rep = f.reps[s];
          if (rep === 0) return;
          steps.push({ type: "move", item: rep != null ? withReps(it, rep) : it, round: s + 1, rounds: S,
                       note: f.build ? (s === 0 ? "Start light" : "Add a little weight") : null });
        });
        if (s < S - 1) steps.push({ type: "rest", timer: restSecs, round: s + 1, rounds: S, say: "Rest between sets", soft: true });
      }
      clock = f.duration ? { mode: "down", secs: f.duration } : { mode: "up" };
      break;
    }
    case "practice": {
      for (const it of items) steps.push({ type: "move", item: it, round: 1, rounds: 1 });
      clock = { mode: "down", secs: f.duration || 600 };
      break;
    }
    case "rounds":
    default: {
      if (f.segments) {               // chained ladders: 21-15-9 of A+B, then 9-6-3 of C+D
        f.segments.forEach((reps, seg) => {
          const list = items.filter((it) => (it.seg ?? 0) === seg);
          reps.forEach((rep, r) => list.forEach((it) =>
            steps.push({ type: "move", item: withReps(it, rep), round: r + 1, rounds: reps.length, segment: seg + 1, segments: f.segments.length })));
        });
        break;
      }
      const R = f.rounds || 1;
      for (let r = 1; r <= R; r++) pushRound(r, R, f.reps ? f.reps[r - 1] : null);
      if (f.cap) clock = { mode: "up", cap: f.cap };
    }
  }
  if (!steps.length) for (const it of items) steps.push({ type: "move", item: it, round: 1, rounds: 1 });
  return { steps, windows, clock };
}

// ---------------------------------------------------------------- flow diagrams (SVG/HTML strings)

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;

function loop(items, badge, sub) {
  const chips = items.map((it, i) => `<span class="lp-chip"><b>${esc(it.amount?.big ?? "")}</b>${esc(short(it.name))}</span>`
    + (i < items.length - 1 ? '<span class="lp-arrow" aria-hidden="true">→</span>' : "")).join("");
  return `<div class="lp"><div class="lp-track">${chips}<span class="lp-back" aria-hidden="true">↺</span></div>
    <div class="lp-badge"><b>${esc(badge)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</div></div>`;
}

const short = (name) => name.replace(/^(Dumbbell|Kettlebell|Barbell) /, "").replace(/\s*\(.*\)$/, "");

// Columns whose height follows the value; label under each. opts.dim(i) fades a column.
function bars(values, labels, opts = {}) {
  const max = Math.max(...values, 1e-9);
  const cols = values.map((v, i) => `<div class="fb-col${opts.dim?.(i) ? " dim" : ""}">
      <i style="height:${(18 + (v / max) * 82).toFixed(1)}%"></i><span>${esc(labels[i])}</span></div>`).join("");
  return `<div class="fl-bars" role="img" aria-label="${esc(opts.aria || "")}">${cols}</div>`;
}

function timeline(windows, total, stations) {
  const palette = ["st-a", "st-b", "st-c", "st-d", "st-e", "st-f"];
  const segs = windows.map((w, i) => {
    const x = (w.start / total) * 100, wd = ((w.end - w.start) / total) * 100;
    const cls = w.kind === "rest" ? "st-rest" : palette[(stations.indexOf(w.station) + 6) % 6] || "st-a";
    return `<rect x="${x + 0.25}%" y="6" width="${Math.max(wd - 0.5, 0.4)}%" height="26" rx="3" class="${stations.length || w.kind === "rest" ? cls : "st-a"}"/>`;
  }).join("");
  const ticks = [0, total / 2, total].map((t) => `<span>${mmss(t)}</span>`).join("");
  return `<svg class="fl-time" viewBox="0 0 100 36" preserveAspectRatio="none" role="img" aria-label="timeline">${segs}</svg>
    <div class="fl-ticks">${ticks}</div>`;
}

export function diagram(block) {
  const f = block.flow || {};
  const items = moves(block);
  switch (f.type) {
    case "rounds":
      if (f.segments) {
        const vals = f.segments.flat();
        const seg = f.segments.flatMap((r, k) => r.map(() => k));
        const names = f.segments.map((_, k) => items.filter((i) => (i.seg ?? 0) === k).map((i) => short(i.name)).join(" + "));
        return `<div class="fl">${bars(vals, vals.map(String), { aria: "reps per round", dim: (i) => seg[i] % 2 === 1 })}
          <div class="fl-legend">${names.map((n, k) => `<span><i class="sw ${k % 2 ? "st-b" : "st-a"}"></i>${esc(n)}</span>`).join("")}</div></div>`;
      }
      if (f.reps) {
        return `<div class="fl">${bars(f.reps, f.reps.map(String), { aria: "reps per round" })}
          <p class="fl-cap">Reps per round, for every exercise</p></div>`;
      }
      return `<div class="fl">${loop(items, f.rounds > 1 ? `×${f.rounds}` : "×1", f.rounds > 1 ? "rounds" : "once")}</div>`;
    case "amrap":
      return `<div class="fl">${loop(items, "∞", f.duration ? `for ${mmss(f.duration)}` : "until time")}</div>`;
    case "emom": {
      const { windows } = program(block);
      const stations = [...new Set(items.map((i) => i.slot).filter(Boolean))];
      const legend = stations.length
        ? `<div class="fl-legend">${stations.map((s, i) => `<span><i class="sw st-${"abcdef"[i]}"></i>${esc(items.filter((x) => x.slot === s).map((x) => short(x.name)).join(" + "))}</span>`).join("")}</div>`
        : "";
      return `<div class="fl">${timeline(windows, (f.interval || 60) * (f.rounds || 10), stations)}${legend}
        <p class="fl-cap">A new ${stations.length ? "station" : "set"} starts every ${mmss(f.interval || 60)}</p></div>`;
    }
    case "intervals": {
      const { windows, clock } = program(block);
      return `<div class="fl">${timeline(windows, clock.secs, [])}
        <div class="fl-legend"><span><i class="sw st-a"></i>Work ${mmss(f.work)}</span>${f.rest ? `<span><i class="sw st-rest"></i>Rest ${mmss(f.rest)}</span>` : ""}</div></div>`;
    }
    case "sets":
      if (f.build) return `<div class="fl">${bars([1, 2, 3, 4, 5], ["", "", "", "", "max"], { aria: "build up" })}<p class="fl-cap">Each set a little heavier</p></div>`;
      if (f.reps) return `<div class="fl">${bars(f.reps.map((r) => 1 / r), f.reps.map(String), { aria: "sets" })}<p class="fl-cap">Reps per set — fewer reps, more weight</p></div>`;
      return `<div class="fl">${loop(items, `×${f.sets || 3}`, "sets")}</div>`;
    case "complex":
      return `<div class="fl"><div class="cx">${items.map((it, i) => `<span class="lp-chip"><b>${f.reps[i] ?? ""}</b>${esc(short(it.name))}</span>`).join('<span class="lp-arrow">+</span>')}</div>
        <p class="fl-cap">${f.sets} sets of this combo</p></div>`;
    case "practice":
      return `<div class="fl">${timeline([{ start: 0, end: f.duration || 600, kind: "work" }], f.duration || 600, [])}</div>`;
    default:
      return "";
  }
}

export { mmss };
