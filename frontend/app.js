(() => {
const {rows: DATA, setups: SETUPS, weapons: WEAPONS, sets: SETS} = RESULTS;
const NAMES = {hutao: "Hu Tao", yelan: "Yelan", fischl: "Fischl", mona: "Mona", nicole: "Nicole", pingmo: "Pingmo", zhongli: "Zhongli", lanyan: "Lan Yan", xilonen: "Xilonen", furina: "Furina", jean: "Jean", sucrose: "Sucrose", xingqiu: "Xingqiu"};
const VERSIONS = {v3: "7.4 beta v3", live: "Live", v1: "7.4 beta v1/v2"};
const TEAMS = {zp: "Yelan, Zhongli, Pingmo", ypn: "Yelan, Pingmo, Nicole", ypl: "Yelan, Pingmo, Lan Yan", ypx: "Yelan, Pingmo, Xilonen", yqx: "Yelan, Xingqiu, Xilonen", fyj: "Furina, Yelan, Jean", hex: "Hexslop: Yelan, Fischl, Mona", ymn: "Hexslop: Yelan, Mona, Nicole", xzp: "Xingqiu, Zhongli, Pingmo", yxz: "Yelan, Xingqiu, Zhongli", yxs: "Yelan, Xingqiu, Sucrose"};
const CHARS = [["hu-tao", "Hu Tao"], ["xiao", "Xiao", 1]];

const $ = id => document.getElementById(id), fmt = n => n.toLocaleString("en-US");
const el = (tag, cls, ...kids) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...kids.filter(k => k != null)); return e; };
const signed = (n, text) => (n < 0 ? "−" : n > 0 ? "+" : "") + text;
const percent = (a, b) => { const p = 100 * (a / b - 1); return signed(Math.abs(p) < .05 ? 0 : p, Math.abs(p).toFixed(1) + "%"); };
const dot = c => { const i = el("i", "dot"); i.style.background = `var(--${c})`; return i; };
const button = (text, click) => { const b = el("button", "", text); b.type = "button"; b.onclick = click; return b; };

for (const d of DATA) {
  const s = SETUPS[d.s]; d.up = s; d.v = s.v; d.c = s.c; d.t = s.t; d.star = WEAPONS[d.w][1];
  d.weapon = WEAPONS[d.w][0]; d.set = SETS[d.a]; d.short = ["Shimenawa", "Crimson Witch", "Gilded Dreams", "Marechaussee"][d.a]; d.chars = Object.fromEntries(s.order.map((c, i) => [c, d.d[i]]));
  d.id = `${d.s}.${d.w}.${d.a}`; d.name = d.weapon + (d.note ? ` (${d.note})` : "");
}
const MAIN = DATA.filter(d => !d.note), MAX = Math.max(...DATA.map(d => d.dps));
const highest = rows => rows.reduce((a, b) => b.dps > a.dps ? b : a);

// What is shown. It is kept in the address, so a link opens the same view.
const START = {page: "hu-tao", tab: "overview", v: "v3", c: "1", t: "zp", w: "any", s: "any", f: "0", a: "zp3c1.1.0", b: "hex3c1.1.0", o: "zp3c1.1.0"};
const ALLOWED = {v: ["v3", "live", "both"], c: ["1", "2", "both"], t: Object.keys(TEAMS), w: ["any", ...WEAPONS.keys()].map(String), s: ["any", ...SETS.keys()].map(String), f: ["0", "1"]};
const USED = {overview: "vcwsf", teams: "vctsf", own: "o", compare: "ab", numbers: "vcwsf", old: "", about: ""};
const state = {...START};
function readAddress() {
  const [path, rest] = location.hash.slice(1).split("?"), [page, tab] = path.split("/"), q = new URLSearchParams(rest);
  state.page = CHARS.some(c => c[0] === page) ? page : "hu-tao"; state.tab = USED[tab] === undefined ? "overview" : tab;
  for (const k in ALLOWED) if (ALLOWED[k].includes(q.get(k))) state[k] = q.get(k);
  for (const k of ["a", "b", "o"]) if (MAIN.some(d => d.id === q.get(k))) state[k] = q.get(k);
}
function writeAddress() {
  const q = new URLSearchParams();
  if (state.page === "hu-tao") for (const k of USED[state.tab]) if (state[k] !== START[k] || "abot".includes(k)) q.set(k, state[k]);
  history.replaceState(null, "", "#" + state.page + (state.page === "hu-tao" ? "/" + state.tab : "") + (q.size ? "?" + q : ""));
}
const set = change => { Object.assign(state, change); render(); };
const fits = (d, skip = "") => (state.v === "both" ? d.v !== "v1" : d.v === state.v) && (state.c === "both" || d.c === +state.c) && (state.f === "0" || d.star < 5)
  && (skip.includes("w") || state.w === "any" || d.w === +state.w) && (state.s === "any" || d.a === +state.s);

// --- bars ---
const tip = $("tip"), hide = () => tip.style.display = "none";
function show(e, d, best, c) {
  tip.replaceChildren(...Object.entries(d.chars).map(([n, v]) => {
    const line = el("i"); line.style.background = `var(--${n})`;
    return el("div", n === c ? "on" : "", line, el("b", "", fmt(v)), `${NAMES[n]}, ${Math.round(100 * v / d.dps)}%`);
  }), ...(best && best !== d ? [el("div", "", percent(d.dps, best.dps) + " against the best here")] : []));
  tip.style.display = "block";
  const r = e.currentTarget.getBoundingClientRect(), x = e.clientX || r.left + 20, y = e.clientY || r.top;
  tip.style.left = Math.max(8, Math.min(x + 12, innerWidth - tip.offsetWidth - 8)) + "px";
  tip.style.top = (y - tip.offsetHeight - 12 > 8 ? y - tip.offsetHeight - 12 : y + 24) + "px";
}
function row(d, best, name, small, scale = MAX) {
  const bar = el("div", "bar");
  bar.style.width = `calc((100% - 72px) * ${d.dps / scale})`;          // leaves room for the longest number
  for (const [c, v] of Object.entries(d.chars)) { const s = el("div", "seg"); s.dataset.c = c; s.style.cssText = `flex:${v} 1 0;background:var(--${c})`; bar.append(s); }
  bar.tabIndex = 0; bar.setAttribute("role", "img");
  bar.setAttribute("aria-label", `${fmt(d.dps)} DPS: ` + Object.entries(d.chars).map(([c, v]) => `${NAMES[c]} ${fmt(v)}`).join(", "));
  bar.onpointermove = bar.onclick = e => show(e, d, best, e.target.dataset.c); bar.onfocus = e => show(e, d, best); bar.onpointerleave = bar.onblur = hide;
  return el("div", "row" + (d === best ? " best" : ""), el("span", "name", name, small && el("small", "", small)), el("div", "track", bar, el("span", "total", fmt(d.dps))));
}
const key = rows => el("ul", "key", ...Object.keys(NAMES).filter(c => rows.some(d => d.chars[c])).map(c => el("li", "", dot(c), NAMES[c])));
const steps = list => el("ol", "rot", ...list.map(([c, what]) => el("li", "", dot(c), el("b", "", NAMES[c]), " " + what)));
const tie = (text, by) => text.split(by).map(x => x.replace(/ /g, "\u00a0")).join(by);      // keeps "2 HP%" on one line
const headings = names => el("thead", "", el("tr", "", ...names.map(h => el("th", "", h))));
const reset = () => el("div", "card", el("p", "", state.v === "live" ? "Nothing matches these filters. Pingmo isn't in the live game, so her teams only have beta results." : "Nothing matches these filters.",
    SETS[state.s] === "Marechaussee Hunter" ? " Marechaussee Hunter has only been simulated in the teams with Furina." : ""),
  button("Clear the filters", () => set({v: "v3", c: "both", w: "any", s: "any", f: "0"})));
const where = d => `C${d.c}, ${VERSIONS[d.v]}`;

function builds(list, others) {
  const body = el("tbody"), add = (c, cons, b) => body.append(el("tr", "", el("td", "", dot(c), `${NAMES[c]} C${cons}`), el("td", "", b.weapon), el("td", "", b.set), el("td", "", tie(b.main, " / ")), el("td", "", tie(b.rolls, ", ")), el("td", "", b.er + "%")));
  for (const d of list) add("hutao", d.c, {weapon: d.weapon, set: "4pc " + d.set, main: d.m, rolls: d.r, er: 111});
  for (const c in others) add(c, others[c].cons, others[c]);
  return el("details", "", el("summary", "", "Builds"), el("div", "scroll", el("table", "build", headings(["Character", "Weapon", "Artifact set", "Sands / Goblet / Circlet", "Extra substat rolls", "ER"]), body)));
}
function matrix(id) {
  const rows = MAIN.filter(d => d.s === id && (state.f === "0" || d.star < 5)), top = highest(rows), body = el("tbody"), sets = [...SETS.keys()].filter(a => rows.some(d => d.a === a));
  for (const w of new Set(rows.map(d => d.w).sort((a, b) => a - b))) {
    const mine = rows.filter(d => d.w === w), best = highest(mine);
    body.append(el("tr", "", el("td", "", WEAPONS[w][0]), ...sets.map(a => { const d = mine.find(d => d.a === a); return el("td", d === best ? "top-set" : "", d ? fmt(d.dps) : "–"); })));
  }
  return el("details", "", el("summary", "", "Every weapon with every artifact set"), el("div", "scroll", el("table", "", headings(["Weapon", ...sets.map(a => SETS[a])]), body)), el("p", "muted note", `The best set for each weapon is bold. The best result is ${fmt(top.dps)}.`));
}

// --- choosing one result ---
const DIMS = [["v", "Version", d => VERSIONS[d.v]], ["c", "Constellation", d => "C" + d.c], ["t", "Team", d => TEAMS[d.t]], ["w", "Weapon", d => d.weapon], ["a", "Artifact set", d => d.set]];
// Each list only offers what exists. The rest of the choice stays as close as it can.
const side = (k, now, title) => el("div", "card", el("h3", "", title), ...DIMS.map(([dim, label, text], at) => {
  const s = el("select"), found = MAIN.filter(d => at < 2 || d.v === now.v && (at < 3 || d.s === now.s));
  const order = {v: Object.keys(VERSIONS), t: Object.keys(TEAMS)}[dim], values = [...new Set(found.map(d => d[dim]))].sort((x, y) => order ? order.indexOf(x) - order.indexOf(y) : x - y);
  for (const v of values) { const o = el("option", "", text(found.find(d => d[dim] === v))); o.value = v; o.selected = v === now[dim]; s.append(o); }
  s.onchange = () => {
    const near = d => DIMS.reduce((n, [x], i) => n + (d[x] === now[x] ? [16, 8, 32, 4, 2][i] : 0), 0);
    set({[k]: MAIN.filter(d => String(d[dim]) === s.value).reduce((x, y) => near(y) > near(x) ? y : x).id});
    document.querySelectorAll(`#panel-${state.tab} select`)[(k === "b" ? DIMS.length : 0) + at].focus();
  };
  return el("label", "field", label, s);
}));

// --- the visitor's own artifacts ---
// Every substat, with the average roll of the KQM standard: the KQMS build has 2 of each and the extra rolls.
const SUBS = {"CRIT Rate": 3.31, "CRIT DMG": 6.62, "HP%": 4.96, "ATK%": 4.96, EM: 19.82, ER: 5.51, HP: 253.94, ATK: 16.54, "DEF%": 6.2, DEF: 19.68}, FLAT = ["HP", "ATK", "DEF", "EM"];
const ELEMENTS = ["Pyro", "Hydro", "Electro", "Cryo", "Anemo", "Geo", "Dendro", "Physical"].map(e => e + " DMG");
const PIECES = {Sands: ["HP%", "ATK%", "DEF%", "EM", "ER"], Goblet: ["Pyro DMG", "HP%", "ATK%", "DEF%", "EM", ...ELEMENTS.slice(1)], Circlet: ["CRIT Rate", "CRIT DMG", "HP%", "ATK%", "DEF%", "EM", "Healing"]};
const fights = d => d.up.fights || 40;             // as many as the result it is compared with, with the same random numbers
const own = {main: {}, subs: {}, job: 0};             // newMain and newSubs: changed by hand, so another setup keeps them
const mean = list => list.reduce((a, b) => a + b, 0) / list.length;

// The slider. A KQMS build has 40 rolls, and Hu Tao's always has 28 of them in these four substats.
const USEFUL = ["CRIT Rate", "CRIT DMG", "HP%", "EM"], OTHERS = ["ER", "ATK%", "HP", "ATK", "DEF%", "DEF"], KQMS = 28, ROLLS = 40;
function rollsFor(n) {
  const extra = Object.fromEntries(MAIN.find(d => d.id === state.o).r.split(", ").map(x => [x.slice(x.indexOf(" ") + 1), parseInt(x)]));
  // The useful ones keep the proportions of the KQMS build, in whole rolls. The others share the rest: with few left, the best ones keep theirs.
  const exact = USEFUL.map(s => (2 + (extra[s] || 0)) * n / KQMS), rolls = exact.map(Math.floor), left = ROLLS - n;
  const most = exact.map((x, i) => [x - rolls[i], i]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  for (const [, i] of most.slice(0, n - rolls.reduce((a, b) => a + b))) rolls[i]++;
  const rest = OTHERS.map((_, i) => left < 12 ? Math.max(0, Math.min(2, left - 2 * i)) : Math.floor(left / 6) + (i < left % 6));
  return Object.fromEntries([...USEFUL.map((s, i) => [s, rolls[i]]), ...OTHERS.map((s, i) => [s, rest[i]])]);
}
const typed = i => { const text = i.value.trim().replace(",", ".").replace(/\s*%$/, ""); return !text ? 0 : /^(\d+\.?\d*|\.\d+)$/.test(text) ? +text : NaN; };
function fillRolls() {
  const n = +own.slider.value; for (const [name, count] of Object.entries(rollsFor(n))) own.subs[name].value = count ? +(SUBS[name] * count).toFixed(2) : "";
  own.newSubs = false; own.count(n); clearOwn();
}
function countRolls() {
  const n = USEFUL.reduce((sum, name) => sum + typed(own.subs[name]) / SUBS[name], 0); if (n >= 0) own.slider.value = Math.round(n);
  own.count(n);
}
function fillMain() { const main = MAIN.find(d => d.id === state.o).m.split(" / "); Object.values(own.main).forEach((s, i) => s.value = main[i]); own.newMain = false; }
function fillKqms() { fillMain(); own.slider.value = KQMS; fillRolls(); }
function swapOwn(from, to) { const focused = document.activeElement === from; from.hidden = true; to.hidden = false; own.bar.hidden = to === own.go; if (focused) to.focus(); }
function stopOwn() {
  if (!own.running) return;
  own.running = false; own.job++;                  // later messages of this job are ignored
  if (own.loaded) own.worker.postMessage(null); else { own.worker?.terminate(); own.worker = null; }
  swapOwn(own.stop, own.go);
}
function clearOwn() { stopOwn(); own.say(""); own.result.replaceChildren(); for (const i of Object.values(own.subs)) i.removeAttribute("aria-invalid"); }
function makeOwn() {
  for (const piece in PIECES) { const s = own.main[piece] = el("select"); s.append(...PIECES[piece].map(x => el("option", "", x))); s.onchange = () => { own.newMain = true; clearOwn(); }; }
  for (const name in SUBS) { const i = own.subs[name] = el("input"); i.inputMode = "decimal"; i.autocomplete = "off"; i.maxLength = 8; i.oninput = () => { own.newSubs = true; countRolls(); clearOwn(); }; }
  own.slider = el("input"); Object.assign(own.slider, {type: "range", min: 15, max: 38, step: 1, value: KQMS, oninput: fillRolls});
  const worth = el("b"); own.count = n => { const text = isNaN(n) ? "–" : `${+n.toFixed(1)}${Math.abs(n - KQMS) < .05 ? " (KQMS)" : ""}`; worth.textContent = text; own.slider.setAttribute("aria-valuetext", text); };
  own.go = el("button", "main", "Simulate"); own.stop = button("Stop", () => { stopOwn(); showOwn(); }); own.stop.hidden = true;
  own.bar = el("progress"); own.bar.hidden = true; own.bar.setAttribute("aria-label", "Fights simulated");
  own.status = el("p", "note"); own.status.setAttribute("role", "status"); own.say = (text, bad) => { own.status.textContent = text; own.status.className = "note" + (bad ? " bad" : ""); own.status.hidden = !text; };
  own.result = el("div"); own.say("");
  own.mains = el("div", "card", el("h3", "", "Your main stats"), ...Object.entries(own.main).map(([piece, s]) => el("label", "field", piece, s)),
    el("p", "muted note", "All five artifacts count as 5-star and level 20. Four are from the set, and the fifth gives no set bonus."));
  own.form = el("form", "card", el("h3", "", "Your substats"), el("label", "slider", el("span", "", "Useful rolls"), own.slider, worth),
    el("p", "muted", el("b", "", "The quick way: "), "move the slider to say how good your artifacts are. It counts the rolls in CRIT Rate, CRIT DMG, HP% and EM. KQMS has 28, out of 40 rolls in total."),
    el("p", "muted note", el("b", "", "This is an estimate. "), "KQMS counts every roll as an average one, which is 85% of the highest. In the game a roll gives 70, 80, 90 or 100%, so 28 real rolls can be worth anything from 23 to 33 here. The slider also keeps the KQMS mix of stats, and yours may be different. For your real artifacts, use the exact way."),
    el("p", "muted exact", el("b", "", "The exact way: "), "add up each substat over all five artifacts, without the main stats. Leave a field empty if you have none. The slider then shows how many average rolls that is worth."),
    el("div", "subs", ...Object.entries(own.subs).map(([name, i]) => el("label", "", name.replace("%", "") + (FLAT.includes(name) ? "" : " %"), i))),
    el("div", "filters", own.go, own.stop, button("Use the KQMS build", fillKqms), own.bar), own.status,
    el("p", "muted note", "Your numbers stay in your browser. The first time, it downloads about 7 MB."));
  own.form.noValidate = true; own.form.onsubmit = e => { e.preventDefault(); runOwn(); };
}
function runOwn() {
  clearOwn(); const subs = {};
  for (const [name, i] of Object.entries(own.subs)) {
    const value = typed(i); if (!i.value.trim()) continue;
    if (isNaN(value)) { i.setAttribute("aria-invalid", "true"); i.focus(); return own.say(`${name}: write a number that isn't negative, such as ${fmt(+(SUBS[name] * 4).toFixed(1))}.`, true); }
    subs[name] = value;
  }
  if (location.protocol === "file:") return own.say("This doesn't work when the page is opened as a file. Run python frontend/build.py --serve and open the address it shows.", true);
  own.d = MAIN.find(d => d.id === state.o); own.fights = []; own.running = true; const id = ++own.job;
  own.bar.removeAttribute("value"); own.bar.max = fights(own.d); swapOwn(own.go, own.stop);
  own.say(own.loaded ? "Simulating…" : "Getting the simulator ready…");
  const fail = text => { stopOwn(); own.say(text, true); };
  if (!own.worker) {
    own.loaded = false;
    try { own.worker = new Worker("worker.js", {type: "module"}); } catch { return fail("This browser can't run the simulator. A newer one can."); }
  }
  own.worker.onerror = () => { own.loaded = false; fail("The simulator didn't start. Try again, or use a newer browser."); };
  own.worker.onmessage = ({data}) => {
    if (data.id !== own.job || !own.running) return;
    if (data.failed) return fail("The simulator couldn't be downloaded. Check your connection and try again.");
    own.loaded = true;
    if (data.crashed) { own.loaded = false; return fail("The simulator stopped with an error, so there is no result. Please report it below."); }
    if (data.error) return fail(data.error);
    own.fights.push(data.dps); own.bar.value = own.fights.length; if (own.fights.length === 1) own.say("Simulating…");
    if (own.fights.length === fights(own.d)) stopOwn();
    showOwn();
  };
  const s = own.d.up;
  own.worker.postMessage({id, runs: fights(own.d), setup: {file: s.file, c: s.c, others: s.others, order: s.order},
    row: {weapon: own.d.weapon, set: own.d.set, own: {main: Object.values(own.main).map(s => s.value), subs}}});
}
function showOwn() {
  const n = own.fights.length, d = own.d, all = fights(d); if (!n) return own.say("Stopped.");
  const each = own.fights[0].map((_, i) => mean(own.fights.map(f => f[i]))), mine = {dps: Math.round(each.reduce((a, b) => a + b)), chars: Object.fromEntries(d.up.order.map((c, i) => [c, Math.round(each[i])]))};
  const best = highest([mine, d]), scale = Math.max(MAX, mine.dps), gap = mine.dps - d.dps, much = Math.abs(gap);
  own.result.replaceChildren(el("h2", "", gap ? `${percent(mine.dps, d.dps)} against the KQMS build` : "The same as the KQMS build"), key([d]),
    el("div", "card", row(mine, best, "Your artifacts", `${where(d)}, ${d.weapon}, ${d.short}`, scale), row(d, best, "KQMS artifacts", "The result on this website", scale),
      el("p", "muted note", `${gap ? `${fmt(much)} DPS ${gap > 0 ? "more" : "less"}. ` : ""}${n === all ? `Both are the average of ${n} fights.` : `Yours is the average of ${n === 1 ? "1 fight" : n + " fights"}${own.running ? " so far" : ""}, the KQMS result of ${all}.${own.running ? "" : " With fewer fights, it is a little less exact."}`}`)));
  if (!own.running) own.say(n < all ? `Stopped after ${n === 1 ? "1 fight" : n + " fights"}.` : `Done: ${fmt(mine.dps)} DPS.`);
}

// --- tabs ---
const views = {
  overview(p) {
    const rows = [];
    for (const id in SETUPS) { const mine = MAIN.filter(d => d.s === id && fits(d)); if (mine.length) rows.push(highest(mine)); }
    rows.sort((a, b) => b.dps - a.dps);
    p.append(el("h2", "", state.w === "any" ? "The best result of each team" : "Each team with " + WEAPONS[state.w][0]));
    if (!rows.length) return p.append(reset());
    const card = el("div", "card wide");
    for (const d of rows) {
      const go = button(TEAMS[d.t], () => { set({tab: "teams", t: d.t}); scrollTo(0, 0); }); go.title = "Show this team";
      const extra = [state.c === "both" ? "C" + d.c : "", state.v === "both" ? VERSIONS[d.v] : "", d.weapon, d.short];
      card.append(row(d, rows[0], go, extra.filter(Boolean).join(", ")));
    }
    p.append(key(rows), card, el("p", "muted note", "Hu Tao is in every team. Choose a team to see its other weapons, builds and rotation."));
    if (state.v === "live") p.append(el("p", "muted note", "Pingmo isn't in the live game, so her teams are left out."));
  },
  teams(p) {
    const ids = Object.keys(SETUPS).filter(id => SETUPS[id].t === state.t && MAIN.some(d => d.s === id && fits(d, "w")));
    p.append(el("h2", "", "Hu Tao with " + TEAMS[state.t].replace("Hexslop: ", "") + (TEAMS[state.t].startsWith("Hexslop") ? " (Hexslop)" : "")));
    if (!ids.length) return p.append(reset());
    p.append(key(MAIN.filter(d => ids.includes(d.s))));
    for (const id of ids) {
      const s = SETUPS[id], mine = MAIN.filter(d => d.s === id && fits(d, "w")), list = [...new Set(mine.map(d => d.w))].map(w => highest(mine.filter(d => d.w === w))).sort((a, b) => b.dps - a.dps);
      const card = el("section", "card", el("h3", "", `C${s.c} Hu Tao, ${VERSIONS[s.v]}`), steps(s.steps), ...list.map(d => row(d, list[0], d.weapon, d.short)));
      const other = DATA.filter(d => d.s === id && d.note);
      if (other.length) card.append(el("div", "sub", el("div", "muted", "Other support gear, with Hu Tao on " + other[0].weapon), ...other.map(d => row(d, null, d.note, d.short))));
      if (s.info) card.append(el("p", "muted note", s.info));
      card.append(matrix(id), builds(list, s.others)); p.append(card);
    }
  },
  compare(p) {
    const [a, b] = [state.a, state.b].map(id => MAIN.find(d => d.id === id));
    const swap = button("Swap", () => set({a: state.b, b: state.a}));
    const card = el("div", "card wide"), top = highest([a, b]), body = el("tbody");
    for (const d of [a, b]) card.append(row(d, top, TEAMS[d.t], `${where(d)}, ${d.weapon}, ${d.short}`));
    const line = (name, x, y) => body.append(el("tr", "", el("td", "", ...name), el("td", "", x ? fmt(x) : "–"), el("td", "", y ? fmt(y) : "–"),
      el("td", "", signed((y || 0) - (x || 0), fmt(Math.abs((y || 0) - (x || 0))))), el("td", "", x && y ? percent(y, x) : "–")));
    line([el("b", "", "Team")], a.dps, b.dps);
    for (const c in NAMES) if (a.chars[c] || b.chars[c]) line([dot(c), NAMES[c]], a.chars[c], b.chars[c]);
    p.append(el("h2", "", "Compare two results"), el("div", "sides", side("a", a, "First"), side("b", b, "Second")), el("div", "filters", swap), key([a, b]), card,
      el("div", "card scroll", el("table", "", headings(["DPS", "First", "Second", "Change", "%"]), body)),
      el("div", "card", el("h3", "", "First rotation"), steps(a.up.steps), el("h3", "", "Second rotation"), steps(b.up.steps)));
  },
  own(p) {
    if (!own.form) makeOwn();
    if (own.shown !== state.o) { own.shown = state.o; if (!own.newMain && !own.newSubs) fillMain(); own.newSubs ? clearOwn() : fillRolls(); }
    p.append(el("h2", "", "Simulate your own artifacts"), el("p", "", "Choose a team and say how good your Hu Tao's artifacts are, or fill them in exactly, to see the team's DPS. The other characters keep their builds from this website."),
      el("div", "sides", side("o", MAIN.find(d => d.id === state.o), "Team and gear"), own.mains), own.form, own.result);
  },
  numbers(p) {
    const find = el("input"); find.type = "search"; find.placeholder = "Find a team, weapon or set"; find.setAttribute("aria-label", find.placeholder); find.value = views.query || "";
    const COLS = [["Team", d => TEAMS[d.t], 1], ["C", d => "C" + d.c, 1], ["Version", d => VERSIONS[d.v].replace("7.4 ", ""), 1], ["Weapon", d => d.name, 1], ["Set", d => d.short, 1], ["Team DPS", d => d.dps], ...Object.keys(NAMES).map(c => [NAMES[c], d => d.chars[c] || 0])];
    const table = el("table", "results"), count = el("p", "muted note"), sort = views.sort ||= [5, -1];
    const rows = () => DATA.filter(d => fits(d) && find.value.toLowerCase().split(/\s+/).every(w => COLS.slice(0, 5).map(c => c[1](d)).join(" ").toLowerCase().includes(w)))
      .sort((x, y) => { const f = COLS[sort[0]][1], a = f(x), b = f(y); return sort[1] * (typeof a === "string" ? a.localeCompare(b) : a - b) || y.dps - x.dps; });
    const draw = () => {
      const head = el("tr"), list = rows(), used = COLS.map((c, i) => i < 6 || list.some(d => c[1](d)));      // skip characters nobody has
      COLS.forEach(([name, , text], i) => {
        if (!used[i]) return;
        const b = button(name, () => { [sort[0], sort[1]] = [i, sort[0] === i ? -sort[1] : text ? 1 : -1]; draw(); [...table.querySelectorAll("th button")].find(b => b.textContent === name).focus(); }), th = el("th", text ? "l" : "", b);
        if (sort[0] === i) th.setAttribute("aria-sort", sort[1] > 0 ? "ascending" : "descending"); head.append(th);
      });
      table.replaceChildren(el("thead", "", head), el("tbody", "", ...list.map(d => el("tr", "", ...COLS.filter((c, i) => used[i]).map(([, f, text]) => el("td", text ? "l" : "", text ? f(d) : f(d) ? fmt(f(d)) : "–"))))));
      count.textContent = list.length === 1 ? "1 result" : list.length + " results";
    };
    const save = button("Download CSV", () => {
      const cell = v => /[",\n]/.test(v) ? `"${String(v).replace(/"/g, '""')}"` : v, link = el("a");
      link.href = URL.createObjectURL(new Blob(["\ufeff" + [COLS.map(c => c[0]), ...rows().map(d => COLS.map(c => c[1](d)))].map(r => r.map(cell).join(",")).join("\n")], {type: "text/csv"}));
      link.download = "hutao-team-dps.csv"; link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    });
    find.oninput = () => { views.query = find.value; draw(); };
    draw(); p.append(el("h2", "", "All results"), el("div", "filters", find, save), count, el("div", "card scroll", table));
  },
  old(p) {
    p.append(el("h2", "", "Beta v1/v2"), el("p", "", "Results from the first two versions of the 7.4 beta, before Hu Tao's numbers were lowered in v3. They all use 4pc Shimenawa's Reminiscence and get no updates."),
      el("p", "muted", "These rotations are tighter than the v3 ones: Hu Tao's last N2C only just fits in her Skill, which makes v1/v2 look better than it should. With one N2C less, C2 Hu Tao with Yelan, Zhongli and Pingmo does 234,489 instead of 250,565."));
    const ids = Object.keys(SETUPS).filter(id => SETUPS[id].v === "v1"); p.append(key(DATA.filter(d => d.v === "v1")));
    for (const id of ids) {
      const s = SETUPS[id], list = MAIN.filter(d => d.s === id).sort((a, b) => b.dps - a.dps), card = el("section", "card", el("h3", "", `C${s.c}: ${TEAMS[s.t]}`), steps(s.steps), ...list.map(d => row(d, list.length > 1 ? list[0] : null, d.weapon)));
      const other = DATA.filter(d => d.s === id && d.note);
      if (other.length) card.append(el("div", "sub", el("div", "muted", "Other support gear, with Hu Tao on " + other[0].weapon), ...other.map(d => row(d, null, d.note))));
      if (s.t === "hex" && s.c === 2) card.append(el("p", "muted note", "Fischl has too little ER in this build, so these results are about 5% too low. The v3 and live results use a better one."));
      card.append(builds(list, s.others)); p.append(card);
    }
  },
  about(p) { p.append($("about").content.cloneNode(true)); },
};
const TABS = [["overview", "Overview"], ["teams", "Teams"], ["own", "Your artifacts"], ["compare", "Compare"], ["numbers", "All results"], ["old", "Beta v1/v2"], ["about", "About"]];
for (const [id, label] of TABS) {
  const b = button(label, () => set({tab: id})), p = el("div");
  b.id = "tab-" + id; b.setAttribute("role", "tab"); b.setAttribute("aria-controls", "panel-" + id);
  p.id = "panel-" + id; p.setAttribute("role", "tabpanel"); p.setAttribute("aria-labelledby", b.id); $("tabs").append(b); $("panels").append(p);
}
$("tabs").onkeydown = e => {
  const all = [...$("tabs").children], at = all.indexOf(document.activeElement), to = {ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: all.length - 1}[e.key];
  if (to === undefined || at < 0) return;
  e.preventDefault(); const next = all[(to + all.length) % all.length]; next.focus(); next.click();
};
for (const [id, name, soon] of CHARS) { const a = el("a", "", name, soon && el("small", "", " in development")); a.href = "#" + id; a.dataset.id = id; $("chars").append(el("li", "", a)); }

// --- filters ---
const pills = (k, label, options) => el("fieldset", "", el("legend", "", label), ...options.map(([v, text]) => { const i = el("input"); i.type = "radio"; i.name = k; i.value = v; i.onchange = () => set({[k]: v}); return el("label", "pick", i, el("span", "", text)); }));
const choice = (k, label, options) => { const s = el("select"); s.name = k; for (const [v, text] of options) { const o = el("option", "", text); o.value = v; s.append(o); } s.onchange = () => set({[k]: s.value}); return el("label", "field", label, s); };
const free = el("input"); free.type = "checkbox"; free.name = "f"; free.onchange = () => set({f: free.checked ? "1" : "0", ...(free.checked && state.w !== "any" && WEAPONS[state.w][1] === 5 ? {w: "any"} : {})});
const FILTERS = {t: choice("t", "Team", Object.entries(TEAMS)), v: pills("v", "Version", [["v3", "Beta v3"], ["live", "Live"], ["both", "Both"]]), c: pills("c", "Hu Tao", [["1", "C1"], ["2", "C2"], ["both", "Both"]]),
  w: choice("w", "Weapon", [["any", "Any"], ...WEAPONS.map((w, i) => [i, w[0]])]), s: choice("s", "Artifact set", [["any", "Any"], ...SETS.map((s, i) => [i, s])]), f: el("label", "check", free, "No 5-star weapons")};
$("filters").append(...Object.values(FILTERS));

function render() {
  const here = state.page === "hu-tao"; hide();
  for (const a of $("chars").querySelectorAll("a")) a.dataset.id === state.page ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  $("bar").hidden = $("panels").hidden = !here; $("soon").hidden = here;
  $("filters").hidden = !here || !USED[state.tab].includes("v");
  document.title = (here ? "Hu Tao" : CHARS.find(c => c[0] === state.page)[1]) + " · Genshin DPS Simulator";
  if (!here) {
    const name = CHARS.find(c => c[0] === state.page)[1], back = el("a", "", "See Hu Tao's results"); back.href = "#hu-tao";
    $("soon").replaceChildren(el("div", "card", el("h2", "", name), el("p", "", `In development. ${name}'s teams will be added here later.`), back));
  }
  for (const [id] of TABS) {
    const on = here && id === state.tab, b = $("tab-" + id), p = $("panel-" + id);
    b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1; p.hidden = !on; p.replaceChildren();
    if (on) { views[id](p); if (b.offsetLeft + b.offsetWidth > innerWidth || $("tabs").scrollLeft) b.scrollIntoView({block: "nearest", inline: "center"}); }
  }
  for (const k in FILTERS) {
    FILTERS[k].hidden = !USED[state.tab].includes(k);
    for (const i of FILTERS[k].querySelectorAll("input[type=radio]")) i.checked = i.value === state[k];
    const s = FILTERS[k].querySelector("select"); if (s) s.value = state[k];
  }
  free.checked = state.f === "1"; writeAddress();
}
// The page has nowhere to store requests, so it opens a GitHub issue with everything filled in.
$("request").onsubmit = e => {
  e.preventDefault();
  const text = $("wish").value.trim(), problem = $("request").elements.kind.value === "problem"; if (!text) return;
  const line = text.split("\n")[0], title = (problem ? "Problem: " : "Request: ") + (line.length > 70 ? line.slice(0, 70) + "…" : line);
  const q = new URLSearchParams(problem ? {template: "website-problem.yml", title, what: text, view: location.href} : {template: "request.yml", title, what: text});
  open("https://github.com/LtBaguette/Genshin-Simulator/issues/new?" + q, "_blank", "noopener");
};
const root = document.documentElement, themeName = () => $("theme").textContent = root.dataset.theme === "dark" ? "Light mode" : "Dark mode";
$("theme").onclick = () => { root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark"; try { localStorage.setItem("theme", root.dataset.theme); } catch {} themeName(); };
themeName(); addEventListener("hashchange", () => { readAddress(); render(); scrollTo(0, 0); }); addEventListener("scroll", hide, {passive: true});
readAddress(); render();
})();
