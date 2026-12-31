"use strict";
const STEPS = [
  { id: "speak", name: "Speak", what: "Pimsleur lesson", minutes: 30, needsNet: true, open: () => show("study") },
  { id: "review", name: "Review", what: "Anki cards", minutes: 10, open: () => show("anki") },
  { id: "listen", name: "Listen", what: "Thai video", minutes: 10, needsNet: true, open: () => go("listen") },
  { id: "read", name: "Read", what: "Letters and typing", minutes: 5, open: () => go("read") },
  { id: "use", name: "Use it", what: "Today's phrase", minutes: 1, open: () => go("use") },
];
const view = document.getElementById("view");
const content = {};
let today = null;
let page = "home";
let cleanUp = () => {};

function el(tag, options = {}, ...children) {
  const { class: className, on = {}, ...attributes } = options;
  const node = document.createElement(tag);
  if (className) node.className = className;
  for (const [key, value] of Object.entries(attributes)) {
    if (value === true) node.setAttribute(key, "");
    else if (value !== false && value != null) node.setAttribute(key, value);
  }
  for (const [event, handler] of Object.entries(on)) node.addEventListener(event, handler);
  node.append(...children.filter((child) => child != null));
  return node;
}
const fill = (node, ...children) => node.replaceChildren(...children.filter((child) => child != null));
// A mark that sits above or below a letter needs a circle to sit on.
const onCircle = (char) => (/\p{M}/u.test(char) ? `◌${char}` : char);
const thai = (text, options = {}) => el("span", { lang: "th", ...options }, text);

function notice(text) {
  const box = document.getElementById("notice");
  box.textContent = text;
  box.hidden = false;
  clearTimeout(notice.timer);
  notice.timer = setTimeout(() => { box.hidden = true; }, 5000);
}
async function post(path, body) {
  const reply = await fetch(path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!reply.ok) throw new Error((await reply.json()).error);
}
async function act(path, body) {
  try {
    await post(path, body);
    await refresh();
    return true;
  } catch {
    notice("That didn't save. Press Super+Alt+T twice to restart Thai mode.");
    return false;
  }
}
const show = (name) => act("/api/show", { window: name });
async function load(name) {
  content[name] ??= await (await fetch(`/content/${name}.json`)).json();
  return content[name];
}

async function refresh() {
  today = await (await fetch("/api/today")).json();
  drawStatus();
  if (page === "home") drawHome();
}
function drawStatus() {
  document.getElementById("days").textContent = today.study_days ? `Study day ${today.study_days}` : "First day";
  const time = new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  document.getElementById("status").textContent = [
    today.online ? null : "Offline", today.battery == null ? null : `${today.battery}%`, time,
  ].filter(Boolean).join("  ·  ");
}

function go(name) {
  cleanUp();
  cleanUp = () => {};
  page = name;
  view.replaceChildren();
  ({ home: drawHome, listen: drawListen, read: drawRead, use: drawUse })[name]();
  view.focus();
}
function bar(title, step, onDone) {
  return el("div", { class: "bar" },
    el("button", { class: "plain", on: { click: () => go("home") } }, "Back"),
    el("h2", {}, title),
    el("div", { class: "right" },
      el("button", { class: "main-button", on: { click: async () => {
        if (onDone) await onDone();
        if (await act("/api/step", { step, done: true })) go("home");
      } } }, "Done for today")));
}

function drawHome() {
  if (!today.ending) return drawEnding();
  const next = STEPS.find((step) => !today.steps[step.id]);
  const focused = document.activeElement?.dataset?.key;
  view.replaceChildren(
    el("ol", { class: "steps" }, ...STEPS.map((step) => {
      const done = today.steps[step.id];
      const offline = step.needsNet && !today.online;
      return el("li", { class: [done && "done", step === next && "next"].filter(Boolean).join(" ") },
        el("button", { class: "tick", "aria-pressed": String(done), "aria-label": `${step.name} done`, "data-key": `tick-${step.id}`,
          on: { click: () => act("/api/step", { step: step.id, done: !done }) } }, el("span", {}, done ? "✓" : "")),
        el("button", { class: "open", disabled: offline, "data-key": `open-${step.id}`, on: { click: step.open } },
          el("strong", {}, step.name), el("span", {}, step.what),
          el("span", { class: "quiet" }, offline ? "Offline" : `${step.minutes} min`)));
    })),
    el("p", { class: "after-steps" },
      !next ? "All five done. That's a full day."
        : today.short_day_done ? "Short day done. Anything more is extra."
          : "Short on time? Review and Listen are enough."));
  if (focused) view.querySelector(`[data-key="${focused}"]`)?.focus();
}
function drawEnding() {
  const choose = (value) => () => act("/api/settings", { ending: value });
  view.replaceChildren(
    el("h2", {}, "Which do you say?"),
    el("p", { class: "quiet" }, "Thai speakers end polite sentences with one of these. Your phrases will use the one you pick."),
    el("div", { class: "choice" },
      el("button", { on: { click: choose("khrap") } }, thai("ครับ"), "khráp, usually said by men"),
      el("button", { on: { click: choose("kha") } }, thai("ค่ะ"), "khâ, usually said by women")));
}

function youtube() {
  youtube.ready ??= new Promise((resolve, reject) => {
    window.onYouTubeIframeAPIReady = () => resolve(window.YT);
    document.head.append(el("script", { src: "https://www.youtube.com/iframe_api", on: { error: () => {
      youtube.ready = null;
      reject(new Error("offline"));
    } } }));
  });
  return youtube.ready;
}
async function drawListen() {
  const lists = await load("playlists");
  const place = today.video ?? { playlist: lists[0].id, index: 0, seconds: 0 };
  let list = lists.find((item) => item.id === place.playlist) ?? lists[0];
  const frame = el("div");
  const heading = bar(`Listen: ${list.title}`, "listen", () => save());
  view.replaceChildren(heading, el("div", { class: "video" }, frame),
    el("p", { class: "after-steps" }, "Watch the pictures and gestures. You don't need to understand every word."));
  let player = null;
  let played = false; // Until it plays, the player says 0:00, which would lose your place.
  async function save() {
    if (!played || !player?.getPlaylistIndex) return;
    const video = { playlist: list.id, index: Math.max(0, player.getPlaylistIndex()), seconds: Math.floor(player.getCurrentTime() || 0) };
    try { await post("/api/video", video); today.video = video; } catch { /* the next save tries again */ }
  }
  const timer = setInterval(save, 10000);
  cleanUp = () => { clearInterval(timer); save(); player?.destroy?.(); };
  let YT;
  try { YT = await youtube(); } catch { return notice("The video player didn't load. Check your internet."); }
  if (page !== "listen" || !frame.isConnected) return;
  player = new YT.Player(frame, {
    host: "https://www.youtube-nocookie.com", width: "100%", height: "100%",
    playerVars: { listType: "playlist", list: list.youtube, index: place.index, start: place.seconds, rel: 0, playsinline: 1 },
    events: {
      onStateChange: ({ data }) => {
        if (data === YT.PlayerState.PLAYING) played = true;
        const last = (player.getPlaylist?.() ?? []).length - 1;
        if (data !== YT.PlayerState.ENDED || player.getPlaylistIndex() < last) return;
        const following = lists[lists.indexOf(list) + 1];
        if (!following) return;
        list = following;
        heading.querySelector("h2").textContent = `Listen: ${list.title}`;
        player.loadPlaylist({ listType: "playlist", list: list.youtube, index: 0 });
      },
      onError: () => notice("This video won't play here. Skip it with the player's next button."),
    },
  });
}

function letterCard(letter, open) {
  const label = el("small");
  const reveal = () => { label.replaceChildren(el("strong", {}, letter.sound), el("br"), letter.name_en); };
  if (open) reveal();
  return el("button", { on: { click: reveal } }, thai(letter.char), label);
}
async function drawRead() {
  const [letters, words, keyboard] = await Promise.all([load("letters"), load("typing"), load("keyboard")]);
  if (page !== "read") return;
  const from = today.letters_position;
  const fresh = letters.slice(from, from + 3);
  const known = letters.slice(Math.max(0, from - 9), from);
  fill(view,
    bar("Read", "read"),
    fresh.length ? el("section", {}, el("h3", {}, "New letters"),
      el("div", { class: "letters" }, ...fresh.map((letter) => letterCard(letter, true)))) : readingCourses(),
    known.length ? el("section", {}, el("h3", {}, "Do you remember these? Click to check"),
      el("div", { class: "letters review" }, ...known.map((letter) => letterCard(letter, false)))) : null,
    typing(words, keyboard, letters.slice(0, from + 3)));
}
function readingCourses() {
  const watch = (title, id) => el("button", { class: "plain", on: { click: (event) => {
    event.target.closest("section").querySelector(".video").replaceChildren(
      el("iframe", { src: `https://www.youtube-nocookie.com/embed/videoseries?list=${id}`, allow: "fullscreen; encrypted-media", allowfullscreen: true, title }));
  } } }, title);
  return el("section", {}, el("h3", {}, "You've seen every letter. Keep reading with a course"),
    el("p", {}, watch("Thai Reading Crash Course", "PLRkDT0-d3FZ0"), " ", watch("Kruu Blu's reading course", "PLgdZTyVWfUhkRyD92yV2fdEnmMQD7VE5v")),
    el("div", { class: "video" }));
}
function typing(words, keyboard, seen) {
  const keys = new Map();
  for (const key of keyboard.flat()) {
    keys.set(key.base, { code: key.code, shift: false });
    keys.set(key.shift, { code: key.code, shift: true });
  }
  const letters = new Set(seen.map((letter) => letter.char.replace("◌", "")).join(""));
  const day = Math.floor(Date.parse(today.date) / 86400000);
  // Words you can already read come first; then the easiest ones.
  const readable = words.filter((word) => [...word.thai].every((char) => letters.has(char)));
  const start = readable.length > 5 ? day % readable.length : 0;
  const picks = [...new Set([...readable.slice(start), ...readable.slice(0, start), ...words])].slice(0, 5);
  let word = 0, typed = 0, wrong = false;
  const target = el("p", { class: "typing-word" });
  const meaning = el("p", { class: "quiet", style: "text-align:center" });
  const shiftKey = el("span", { class: "key shift-key" }, "Shift");
  const chart = el("div", { class: "keyboard", "aria-hidden": "true" }, ...keyboard.map((row, index) =>
    el("div", {}, index === 3 ? shiftKey : null, ...row.map((key) => el("span", { class: "key", "data-code": key.code },
      el("span", { class: "base" }, onCircle(key.base)), el("span", { class: "shift" }, onCircle(key.shift)))))));
  function draw() {
    chart.querySelectorAll(".press").forEach((key) => key.classList.remove("press"));
    if (word >= picks.length) {
      target.replaceChildren(thai("เก่งมาก"));
      meaning.textContent = "All five typed. gèng mâak: well done.";
      return;
    }
    const chars = [...picks[word].thai];
    // Vowel and tone marks sit on the letter before them, so they stay in one run.
    target.replaceChildren(thai(chars.slice(0, typed).join(""), { class: "typed" }), thai(chars.slice(typed).join(""), { class: wrong ? "wrong" : "" }));
    meaning.textContent = `${picks[word].roman}: ${picks[word].english}   (${word + 1} of ${picks.length})`;
    const key = keys.get(chars[typed]);
    chart.querySelector(`[data-code="${key.code}"]`).classList.add("press");
    shiftKey.classList.toggle("press", key.shift);
  }
  // Reads which key was pressed, so it works with English or Thai typing on.
  function press(event) {
    if (event.metaKey || event.ctrlKey || event.altKey || word >= picks.length) return;
    if (!chart.querySelector(`[data-code="${event.code}"]`)) return;
    event.preventDefault();
    const wanted = keys.get([...picks[word].thai][typed]);
    wrong = event.code !== wanted.code || event.shiftKey !== wanted.shift;
    if (!wrong && ++typed === [...picks[word].thai].length) { word += 1; typed = 0; }
    draw();
  }
  document.addEventListener("keydown", press);
  cleanUp = () => document.removeEventListener("keydown", press);
  draw();
  return el("section", {}, el("h3", {}, "Type these words"), target, meaning, chart);
}

function drawUse() {
  if (!today.phrase) return go("home");
  fill(view,
    bar("Use it", "use"),
    el("div", { class: "phrase" }, el("p", {}, thai(today.phrase.thai)), el("p", { class: "roman" }, today.phrase.roman), el("p", { class: "english" }, today.phrase.english)),
    el("p", { style: "text-align:center" }, "Say it to someone today."),
    el("p", { class: "after-steps", style: "text-align:center" },
      el("button", { class: "plain", on: { click: () => { today.ending = null; go("home"); } } }, "Change ครับ / ค่ะ")),
    today.phrases_checked ? null : el("p", { class: "after-steps", style: "text-align:center" },
      "Not checked by a Thai speaker yet. The full list is in Documents/thai-mode/phrases-to-check.md. ",
      el("button", { class: "plain", on: { click: async () => {
        if (await act("/api/settings", { phrases_checked: true })) drawUse();
      } } }, "They're checked")));
}

document.getElementById("go-home").addEventListener("click", () => go("home"));
document.getElementById("leave").addEventListener("click", () => act("/api/leave", {}));
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh().catch(() => {}); });
setInterval(() => refresh().catch(() => {}), 20000);
refresh().then(() => go("home")).catch(() => notice("The home screen didn't start. Press Super+Alt+T twice."));
