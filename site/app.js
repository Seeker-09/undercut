// The page: what the engine printed about one race, drawn. No numbers are made here.

const RACE = "2026-01";
const NAMES = {
  NOR: "Norris", VER: "Verstappen", BOR: "Bortoleto", HAD: "Hadjar", GAS: "Gasly", PER: "Pérez",
  ANT: "Antonelli", ALO: "Alonso", LEC: "Leclerc", STR: "Stroll", ALB: "Albon", LAW: "Lawson",
  OCO: "Ocon", LIN: "Lindblad", COL: "Colapinto", HAM: "Hamilton", SAI: "Sainz", RUS: "Russell",
  BOT: "Bottas", BEA: "Bearman", HUL: "Hülkenberg", PIA: "Piastri",
};
// The four in the story: two teams, so two colours, and a dashed line for each team's second car.
const STORY = {
  RUS: ["--other-team", ""], ANT: ["--other-team", "5 4"],
  LEC: ["--red-team", ""], HAM: ["--red-team", "5 4"],
};
const CHOICES = ["Stay out", "Stop for softs", "Stop for mediums", "Stop for hards"];
const CALLS = ["stay out", "pit for soft", "pit for medium", "pit for hard"]; // the engine's words
const SHOWN = [0, 3, 2, 1];
const GUESS = 0.1; // the share of futures on tyres run longer than teams have that is worth saying
const SMALLEST = 0.5; // points: the gap finder names nothing smaller

// Safari refuses the address's 100th change in ten seconds with an error, and a dragged slider passes
// that: so it is written once, when the reader has stopped, and never on the way to an answer.
const SETTLED = 250; // ms
const PATIENCE = 8_000; // ms without the race, after which the page says it is still coming

const $ = (id) => document.getElementById(id);
const el = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
};
const svg = (tag, attrs = {}, text) => {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text;
  return node;
};
const name = (code) => NAMES[code] ?? code;
const signed = (x, digits = 1) => {
  const text = Math.abs(x).toFixed(digits);
  return Number(text) === 0 ? text : (x < 0 ? "−" : "+") + text;
};
const points = (x) => `${x} point${x === "1.0" ? "" : "s"}`;
const capital = (text) => text[0].toUpperCase() + text.slice(1);

let race;
let address; // the timer that will write it
let named = new Map();
const chosen = { car: "LEC", lap: 12 };
const carOf = (code) => race.cars.find((c) => c.code === code);

function ask(code, lap) {
  const car = carOf(code);
  if (!car) return;
  chosen.car = code;
  chosen.lap = Math.min(Math.max(Math.round(lap), 1), car.laps.length, race.laps - 1);
  clearTimeout(address);
  address = setTimeout(() => history.replaceState(null, "", `#${chosen.car}-${chosen.lap}`), SETTLED);
  $("car").value = code;
  $("lap").max = Math.min(car.laps.length, race.laps - 1);
  $("lap").value = chosen.lap;
  $("lapno").textContent = chosen.lap;
  drawRace();
  answer();
}

// An address names a call to ask about, or a section, which the last call must not write over.
function follow() {
  const linked = /^#([A-Z]{3})-(\d+)$/.exec(location.hash);
  if (linked && carOf(linked[1])) ask(linked[1], Number(linked[2]));
  else if (location.hash) clearTimeout(address);
}

/* The answer to one call */

function answer() {
  const now = carOf(chosen.car).laps[chosen.lap - 1];
  $("who").textContent = `${name(chosen.car)}, end of lap ${chosen.lap}`;
  const flag = { vsc: "virtual safety car out", sc: "safety car out", red: "race stopped" }[now.status];
  const did = now.in ? "came in" : "stayed out";
  const age = now.age + 1;
  $("now").textContent = capital(
    `${now.tyre.toLowerCase()} tyres, ${age} lap${age === 1 ? "" : "s"} old${flag ? `, ${flag}` : ""}. In the race: ${did}.`,
  );
  const options = $("options");
  options.replaceChildren();
  $("guess").textContent = "";
  if (typeof now.options === "string") {
    $("verdict").textContent = `No answer: ${now.options.replace(/^car \d+/, name(chosen.car))}.`;
    return;
  }
  const rows = now.options.map(([, place, , , mean, low, high, unseen]) => ({ place, mean, low, high, unseen }));
  const reach = [Math.min(-2, ...rows.map((r) => r.low)), Math.max(1, ...rows.map((r) => r.high))];
  const at = (x) => 2 + (96 * (x - reach[0])) / (reach[1] - reach[0]);
  for (const i of SHOWN) options.append(option(i, rows[i], at));
  const scale = el("div", undefined, "scale");
  const zero = el("span", "same as staying out");
  zero.style.left = `${Math.min(Math.max(at(0), 22), 78)}%`;
  scale.append(zero);
  options.append(scale);
  $("verdict").textContent = verdict(rows, made());
  const worst = Math.max(...rows.map((r) => r.unseen));
  if (worst >= GUESS) {
    const which = CHOICES[rows.findIndex((r) => r.unseen === worst)].toLowerCase();
    $("guess").textContent = `Partly a guess: in ${Math.round(100 * worst)}% of the futures that begin “${which}”, the car runs a set of tyres longer than teams have.`;
  }
}

function option(i, row, at) {
  const node = el("div", undefined, "option");
  const worth = el("span", undefined, "worth");
  if (i === 0) {
    worth.append(`finishes P${row.place.toFixed(1)} on average`);
  } else {
    worth.append(`${signed(row.mean)} points`, el("small", `${signed(row.low)} to ${signed(row.high)}`));
  }
  const chart = svg("svg", { "aria-hidden": "true" });
  const line = (x1, x2, y1, y2, stroke, width) =>
    svg("line", { x1: `${x1}%`, x2: `${x2}%`, y1, y2, stroke: `var(${stroke})`, "stroke-width": width, "stroke-linecap": "round" });
  chart.append(line(at(0), at(0), 0, 20, "--field", 1));
  if (i) chart.append(line(at(row.low), at(row.high), 10, 10, "--ink", 2));
  chart.append(svg("circle", { cx: `${at(row.mean)}%`, cy: 10, r: 5, fill: "var(--ink)", stroke: "var(--paper)", "stroke-width": 2 }));
  node.append(el("span", CHOICES[i], "what"), worth, chart);
  return node;
}

// What the team did, in the engine's words: the tyre is the one on the car a lap later.
function made() {
  const laps = carOf(chosen.car).laps;
  return laps[chosen.lap - 1].in ? `pit for ${laps[chosen.lap]?.tyre.toLowerCase()}` : CALLS[0];
}

// The gap finder's own rules: a call that rests on tyres nobody has run that long is a guess, and a
// difference under half a point is not worth naming. And only what the gap finder named is said to
// have been better: it asks each call again three ways, where this is one asking.
function verdict(rows, did) {
  const stops = rows.slice(1);
  const best = stops.reduce((a, b) => (b.mean > a.mean ? b : a));
  let winner;
  if (best.low > 0) winner = [best, CHOICES[rows.indexOf(best)].replace("Stop", "Stopping")];
  else if (stops.every((r) => r.high < 0)) winner = [rows[0], "Staying out"];
  else return "Too close to call.";
  const [row, what] = winner;
  const by = `by about ${points(Math.abs(best.mean).toFixed(1))}`;
  if (row.unseen >= GUESS) return `It can't tell. ${what} comes out ahead ${by}, on a guess.`;
  if (Math.abs(best.mean) < SMALLEST) return `It hardly matters. ${what} comes out ahead ${by}.`;
  const call = CALLS[rows.indexOf(row)];
  if (named.get(`${chosen.car}-${chosen.lap}`) === call) return `${what} was better, ${by}.`;
  return `${what} looks better, ${by}.${did === call ? "" : " That is not sure enough to call a missed chance."}`;
}

/* The race, lap by lap */

const TOP = 26, BOTTOM = 24, LEFT = 26;

function drawRace() {
  const box = $("race");
  const width = box.clientWidth, height = box.clientHeight;
  const right = width < 520 ? 74 : 86;
  const x = (lap) => LEFT + ((lap - 1) * (width - LEFT - right)) / (race.laps - 1);
  const y = (place) => TOP + ((place - 1) * (height - TOP - BOTTOM)) / (race.cars.length - 1);
  const chart = svg("svg", { role: "img", "aria-label": `Every car's place on every lap of the ${race.season} ${race.name}` });

  const slowed = [...new Set(race.cars.flatMap((c) => c.laps.filter((l) => l.status).map((l) => l.lap)))].sort((a, b) => a - b);
  const half = (x(2) - x(1)) / 2;
  for (const lap of slowed) {
    chart.append(svg("rect", { x: x(lap) - half, y: TOP - 8, width: 2 * half, height: height - TOP - BOTTOM + 16, fill: "var(--band)" }));
  }
  if (slowed.length) chart.append(svg("text", { x: x(slowed[0]) - half, y: 11 }, "race slowed"));
  for (const place of [1, 5, 10, 15, 20]) {
    chart.append(svg("text", { x: 0, y: y(place) + 4 }, `P${place}`));
  }
  for (const lap of [1, 10, 20, 30, 40, 50, race.laps]) {
    chart.append(svg("text", { x: x(lap), y: height - 2, "text-anchor": "middle" }, lap));
  }
  const back = race.cars.filter((c) => !STORY[c.code] && c.code !== chosen.car);
  const front = race.cars.filter((c) => STORY[c.code] || c.code === chosen.car);
  for (const car of [...back, ...front]) {
    const [colour, dash] = STORY[car.code] ?? [car.code === chosen.car ? "--ink" : "--field", ""];
    const bold = colour !== "--field";
    const path = car.laps.map((l, i) => `${i ? "L" : "M"}${x(l.lap).toFixed(1)} ${y(l.place).toFixed(1)}`).join("");
    chart.append(svg("path", { d: path, fill: "none", stroke: `var(${colour})`, "stroke-width": bold ? 2 : 1, "stroke-dasharray": dash, "stroke-linejoin": "round" }));
    if (!bold) continue;
    for (const stop of car.laps.filter((l) => l.in)) {
      chart.append(svg("circle", { cx: x(stop.lap), cy: y(stop.place), r: 4.5, fill: "var(--paper)", stroke: `var(${colour})`, "stroke-width": 2 }));
    }
    const last = car.laps.at(-1);
    chart.append(svg("text", { x: x(last.lap) + 8, y: y(last.place) + 4, class: "strong" }, name(car.code)));
  }
  const now = carOf(chosen.car).laps[chosen.lap - 1];
  chart.append(svg("line", { x1: x(chosen.lap), x2: x(chosen.lap), y1: TOP - 8, y2: height - BOTTOM + 8, stroke: "var(--ink)", "stroke-width": 1 }));
  chart.append(svg("circle", { cx: x(chosen.lap), cy: y(now.place), r: 6, fill: "var(--ink)", stroke: "var(--paper)", "stroke-width": 2 }));

  const tip = el("div", undefined, "tip");
  tip.hidden = true;
  const near = (event) => {
    const at = box.getBoundingClientRect();
    const lap = Math.round(1 + ((event.clientX - at.left - LEFT) * (race.laps - 1)) / (width - LEFT - right));
    const place = 1 + ((event.clientY - at.top - TOP) * (race.cars.length - 1)) / (height - TOP - BOTTOM);
    const held = Math.min(Math.max(lap, 1), race.laps);
    const running = race.cars.filter((c) => c.laps[held - 1]);
    const off = (c) => Math.abs(c.laps[held - 1].place - place);
    return { lap: held, car: running.reduce((a, b) => (off(b) < off(a) ? b : a)) };
  };
  chart.addEventListener("pointermove", (event) => {
    if (event.pointerType === "touch") return;
    const { lap, car } = near(event);
    const at = car.laps[lap - 1];
    tip.replaceChildren(el("b", `${name(car.code)}, P${at.place}`), `Lap ${lap}, ${at.tyre.toLowerCase()} tyres${at.in ? ", comes in" : ""}`);
    tip.hidden = false;
    tip.style.left = `${Math.min(Math.max(x(lap) - tip.offsetWidth / 2, 0), width - tip.offsetWidth)}px`;
    tip.style.top = `${y(at.place) - tip.offsetHeight - 10}px`;
  });
  chart.addEventListener("pointerleave", () => { tip.hidden = true; });
  chart.addEventListener("click", (event) => {
    const { lap, car } = near(event);
    ask(car.code, lap);
  });
  box.replaceChildren(chart, tip);
}

function raceTable() {
  const details = el("details");
  const table = el("table");
  const codes = Object.keys(STORY);
  const row = (cells, tag) => {
    const tr = el("tr");
    tr.append(...cells.map((c) => el(tag, c)));
    return tr;
  };
  table.append(row(["Lap", ...codes.map(name)], "th"));
  for (let lap = 1; lap <= race.laps; lap++) {
    const cell = (code) => {
      const at = carOf(code).laps[lap - 1];
      return at ? `P${at.place}${at.in ? ", stops" : ""}` : "out";
    };
    table.append(row([lap, ...codes.map(cell)], "td"));
  }
  const scroll = el("div", undefined, "scroll");
  scroll.tabIndex = 0;
  scroll.append(table);
  details.append(el("summary", "The four cars' places as a table"), scroll);
  $("race").parentElement.append(details);
}

/* The gaps */

const inWords = (call) =>
  call
    .replace("stay out", "staying out")
    .replace(/^pit for (\w+)$/, "stopping for $1s")
    .replace(/^lap (\d+), (\w+)$/, "stopping on lap $1 for $2s");

function gaps(report) {
  const found = report.questions.filter((q) => q.gap).sort((a, b) => b.points - a.points);
  for (const q of found) {
    const node = el("button", undefined, "gap");
    node.type = "button";
    const words = el("span", `${name(q.code)}, lap ${q.lap}: ${inWords(q.better.call)} beats ${inWords(q.did.call)}`, "words");
    if (q.notice_s !== null) words.append(el("small", `${Math.round(q.notice_s)} seconds to decide`));
    node.append(
      words,
      el("span", `${signed(q.points)} points`, "points"),
      el("span", `${signed(q.range[0])} to ${signed(q.range[1])}`, "range"),
    );
    node.addEventListener("click", () => show(q.code, q.lap));
    $("gaps-list").append(node);
  }
}

function show(code, lap) {
  ask(code, lap);
  document.querySelector(".tool").scrollIntoView();
}

/* When it says 70% */

function calibration(bins) {
  const box = $("calibration");
  const size = 400, pad = 36;
  const at = (share) => pad + share * (size - pad - 12);
  const up = (share) => size - at(share);
  const chart = svg("svg", { viewBox: `0 0 ${size} ${size}`, role: "img", "aria-label": "How often cars scored points, against the chance the engine gave them" });
  for (const share of [0, 0.5, 1]) {
    chart.append(
      svg("text", { x: at(share), y: size - 8, "text-anchor": "middle" }, `${100 * share}%`),
      svg("text", { x: pad - 8, y: up(share) + 4, "text-anchor": "end" }, `${100 * share}%`),
    );
  }
  chart.append(
    svg("text", { x: at(1), y: size - 24, "text-anchor": "end" }, "chance it gave"),
    svg("text", { x: pad + 2, y: 12 }, "how often it happened"),
    svg("line", { x1: at(0), y1: up(0), x2: at(1), y2: up(1), stroke: "var(--field)", "stroke-width": 1 }),
  );
  for (const bin of bins) {
    const dot = svg("circle", { cx: at(bin.said), cy: up(bin.happened), r: 5.5, fill: "var(--ink)", stroke: "var(--paper)", "stroke-width": 2 });
    const share = (x) => `${Math.round(100 * x)}%`;
    dot.append(svg("title", {}, `Said ${share(bin.said)}, happened ${share(bin.happened)} (${bin.cars} forecasts)`));
    chart.append(dot);
  }
  box.append(chart);
}

async function read(file) {
  const answer = await fetch(`data/${file}.json`);
  if (!answer.ok) throw new Error(`${file}: ${answer.status}`);
  return answer.json();
}

async function start() {
  const slow = setTimeout(() => {
    $("verdict").textContent = "The race is still loading. If nothing changes, reload the page.";
  }, PATIENCE);
  const files = Promise.all([read(`${RACE}.calls`), read(`${RACE}.gaps`), read("backtest")]);
  const [calls, found, tested] = await files.finally(() => clearTimeout(slow));
  race = calls;
  named = new Map(found.questions.filter((q) => q.gap).map((q) => [`${q.code}-${q.lap}`, q.better.call]));
  const cars = [...race.cars].sort((a, b) => name(a.code).localeCompare(name(b.code)));
  $("car").replaceChildren(...cars.map((c) => Object.assign(el("option", name(c.code)), { value: c.code })));
  $("car").addEventListener("change", (event) => ask(event.target.value, chosen.lap));
  $("lap").addEventListener("input", (event) => ask(chosen.car, Number(event.target.value)));
  for (const link of document.querySelectorAll("[data-ask]")) {
    const [code, lap] = link.dataset.ask.split("-");
    link.addEventListener("click", () => show(code, Number(lap)));
  }
  ask(chosen.car, chosen.lap);
  follow();
  addEventListener("hashchange", follow);
  raceTable();
  gaps(found);
  calibration(tested.calibration.points);
  new ResizeObserver(drawRace).observe($("race"));
}

start().catch((error) => {
  $("verdict").textContent = "The race did not load. Reload the page to try again.";
  console.error(error);
});
