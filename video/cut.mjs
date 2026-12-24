// Cuts the two-minute video from the page itself, so what it shows is what the page says.
//
//   node video/cut.mjs out.mp4                 the cut, with the narration as captions
//   node video/cut.mjs out.mp4 --voice me.m4a  the same, with a recorded narration under it
//   node video/cut.mjs --script                the narration with its times, to read aloud
//
// Needs Playwright with Chromium, and ffmpeg.

import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { extname, join, normalize } from "node:path";

const FPS = 30;
const WORDS_A_SECOND = 2.3;
const BREATH = 0.7; // seconds after each line
const SITE = new URL("../site/", import.meta.url).pathname;

// Each line is said over one picture: `show` is a scene below, and where it goes to meanwhile.
const LINES = [
  ["title", "Melbourne, March 2026. Ferrari leads, loses, and gets the blame. I wanted to know if it was wrong."],
  ["race 1 12", "Leclerc is in front. On lap twelve the race is slowed, and that makes a pit stop about a third cheaper. Mercedes brings in both cars. Ferrari stays out."],
  ["race 12 12", "Everything after this line is hindsight. So my engine, Undercut, never looks at it."],
  ["answer LEC 12", "It rebuilds the race as Ferrari saw it, then plays the rest more than two thousand times for every option. Rivals react. Safety cars come out."],
  ["answer LEC 12", "Stopping for hard tyres comes out level with staying out, in a range that runs from points lost to points gained. Too close to call."],
  ["race 12 18", "Six laps later, a second chance. People remember this one."],
  ["answer LEC 18", "But the signal came eight seconds before Leclerc reached the pit entry. Stopping looks a little better, and again it is too close to call."],
  ["answer LEC 19", "And a lap later the pit lane was closed. There was no stop to make."],
  ["race 19 58", "Ferrari stopped at full price, and finished third and fourth."],
  ["gaps", "So was anybody wrong? One call it will stand behind. On lap thirty-three Lindblad stayed out, when a stop was cheap and fresh tyres were worth nearly a point. On thirty others, it says it can't tell."],
  ["proof", "Why believe it? I tested it on twenty races it was never fitted on. It beats a simple guess at where cars finish. It does not beat Pirelli on when they stop, and the page says so."],
  ["run", "You don't have to trust me. One command pulls the data, plays every call again, and checks this page byte for byte."],
  ["end", "Undercut. It judges the call, not the luck."],
];

const seconds = (text) => text.split(/\s+/).length / WORDS_A_SECOND + BREATH;
const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

function script() {
  let at = 0;
  const rows = LINES.map(([, text]) => {
    const row = `| ${clock(at)} | ${text} |`;
    at += seconds(text);
    return row;
  });
  return `| at | say |\n|---|---|\n${rows.join("\n")}\n\nEnds at ${clock(at)}.\n`;
}

const STYLE = `
  html { scroll-behavior: auto; scrollbar-width: none; }
  body { overflow: hidden; height: 1080px; }
  header, footer, .pickers, details, .hint:not(#now):not(#guess), .second { display: none !important; }
  main, main > section { margin: 0; padding: 0; max-width: none; }
  main > section { position: absolute; inset: 0 0 190px; display: none !important; zoom: 1.7; padding: 0 60px; align-content: center; }
  body[data-scene=title] .opening, body[data-scene=race] .tool, body[data-scene=answer] .tool,
  body[data-scene=gaps] #gaps, body[data-scene=proof] #proof, body[data-scene=run] #run { display: grid !important; }
  body[data-scene=title] .opening { grid-template-columns: 1fr; }
  .opening .lead, #proof h2, #proof .proof > div { display: none; }
  .tool { grid-template-columns: 1fr !important; }
  body[data-scene=race] .answer, body[data-scene=answer] .race { display: none; }
  body[data-scene=answer] .answer { width: 640px; margin: 0 auto; min-height: 0; }
  #gaps, #proof, #run { justify-content: center; }
  #gaps > p, #gaps > h2 { display: none; }
  #gaps-list { width: 760px; }
  #unknown span { position: absolute; left: 10px; font-size: 12px; font-weight: 700; translate: 0 -50%; }
  #proof .plot { width: 420px; margin: 0 auto; }
  #unknown { position: absolute; top: 0; bottom: 14px; right: 0; background: var(--paper); border-left: 1px dashed var(--soft); }
  #caption { position: fixed; left: 0; right: 0; bottom: 0; height: 190px; display: grid; place-items: center; padding: 0 200px 40px;
    font-size: 38px; line-height: 1.35; font-weight: 600; text-align: center; text-wrap: balance; }
  #caption p { margin: 0; max-width: none; }
  #end { position: fixed; inset: 0; display: none; place-content: center; text-align: center; background: var(--paper); }
  body[data-scene=end] #end { display: grid; }
  body[data-scene=end] #caption { display: none; }
  #end b { font-size: 130px; letter-spacing: -.04em; line-height: 1.1; }
  #end span { font-size: 44px; } #end mark { font-size: 44px; margin-top: 40px; letter-spacing: 0; }
`;

async function serve() {
  const types = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".json": "application/json", ".woff2": "font/woff2" };
  const server = createServer(async (request, response) => {
    const path = normalize(new URL(request.url, "http://x").pathname);
    try {
      const body = await readFile(join(SITE, path === "/" ? "index.html" : path));
      response.writeHead(200, { "content-type": types[extname(path)] ?? "text/html" }).end(body);
    } catch {
      response.writeHead(404).end();
    }
  });
  await new Promise((ready) => server.listen(0, "127.0.0.1", ready));
  return server;
}

/** Asks the page about a call, as its own pickers do. */
function ask([code, number]) {
  const [car, lap] = [document.getElementById("car"), document.getElementById("lap")];
  car.value = code;
  car.dispatchEvent(new Event("change"));
  lap.value = number;
  lap.dispatchEvent(new Event("input"));
}

async function cut(out, voice) {
  const { chromium } = createRequire(import.meta.url)("playwright");
  const server = await serve();
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, colorScheme: "dark" });
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  await page.waitForSelector(".gap");
  await page.addStyleTag({ content: STYLE });
  await page.evaluate(() => {
    document.body.insertAdjacentHTML("beforeend",
      `<div id="caption"><p></p></div><div id="end"><b>Undercut</b><span>It judges the call, not the luck.</span><p><mark>seeker-09.github.io/undercut</mark></p></div>`);
  });

  const inputs = ["-f", "image2pipe", "-framerate", String(FPS), "-i", "-", ...(voice ? ["-i", voice] : [])];
  const sound = voice ? ["-c:a", "aac", "-b:a", "160k", "-shortest"] : [];
  const film = spawn("ffmpeg", ["-y", "-loglevel", "error", ...inputs, "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", ...sound, "-movflags", "+faststart", out], { stdio: ["pipe", "inherit", "inherit"] });
  const write = (frame) => new Promise((done) => { film.stdin.write(frame, done); });

  for (const [show, text] of LINES) {
    const [scene, a, b] = show.split(" ");
    const frames = Math.round(seconds(text) * FPS);
    await page.evaluate(([scene, text]) => {
      document.body.dataset.scene = scene;
      document.querySelector("#caption p").textContent = text;
    }, [scene, text]);
    if (scene === "answer") {
      await page.evaluate(ask, [a, b]);
    }
    let last;
    let frame;
    for (let i = 0; i < frames; i++) {
      if (scene === "race") {
        // Move for the first three quarters of the line, then hold.
        const lap = Math.round(Number(a) + (Number(b) - Number(a)) * Math.min(1, i / (0.75 * frames)));
        if (lap !== last) {
          await page.evaluate(ask, ["LEC", lap]);
          await page.evaluate((lap) => {
            document.getElementById("unknown")?.remove();
            const race = document.getElementById("race");
            const line = race.querySelector("svg > line").getAttribute("x1");
            if (lap === 57) return;
            // The four names go where the lines stop; their places are in the page's own table.
            const [head, ...laps] = document.querySelectorAll("table tr");
            const names = [...head.children].slice(1).map((name, i) => {
              const place = Number.parseInt(laps[lap - 1].children[i + 1].textContent.slice(1), 10);
              return `<span style="top:${26 + ((place - 1) * (race.clientHeight - 50)) / 19}px">${name.textContent}</span>`;
            });
            race.insertAdjacentHTML("beforeend", `<div id="unknown" style="left:${Number(line) + 1}px">${names.join("")}</div>`);
          }, lap);
          frame = undefined;
          last = lap;
        }
      }
      frame ??= await page.screenshot({ type: "png" });
      await write(frame);
    }
    if (process.env.STILLS) await writeFile(join(process.env.STILLS, `${LINES.findIndex((l) => l[1] === text)}.png`), frame);
  }
  film.stdin.end();
  const code = await new Promise((done) => film.on("close", done));
  await browser.close();
  server.close();
  if (code) throw new Error(`ffmpeg stopped with ${code}`);
}

const [out, flag, voice] = process.argv.slice(2);
if (out === "--script") console.log(script());
else if (out && (!flag || (flag === "--voice" && voice))) await cut(out, voice);
else throw new Error("node video/cut.mjs <out.mp4> [--voice <file>] | --script");
