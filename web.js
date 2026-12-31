"use strict";
const $ = (s, el = document) => el.querySelector(s), app = $("#app");
let S = null, M = null, route = "", names = "Poopsik", timers = {}, seen = "";

// ---- small helpers
function h(tag, props = {}, ...kids) {
  const [rest, id] = tag.split("#"), [t, ...cls] = rest.split("."), el = document.createElement(t || "div");
  if (cls.length) el.className = cls.join(" ");
  if (id) el.id = id;
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k in el && k !== "list" && k !== "form") el[k] = v;
    else el.setAttribute(k, v);
  }
  el.append(...kids.flat(9).filter(k => k != null && k !== false && k !== ""));
  return el;
}
const PATHS = {
  star: "m12 4 2.4 5 5.6.7-4.1 3.8 1.1 5.5-5-2.8-5 2.8 1.1-5.5L4 9.7 9.6 9z", clock: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16M12 8v4.5l3 1.8",
  wand: "M5 19 15.5 8.5M13.5 6.5l4 4M18 3v3M16.5 4.5h3M20 12v2M19 13h2M9 4v2M8 5h2",
  home: "M4 11 12 4l8 7M6 9.5V20h12V9.5M10 20v-5h4v5", film: "M4 6h11v12H4zM15 10.5 20 7.5v9l-5-3", settings: "M4 7h10M18 7h2M4 17h2M10 17h10M16 4.8a2.2 2.2 0 1 0 0 4.4 2.2 2.2 0 0 0 0-4.4M8 14.8a2.2 2.2 0 1 0 0 4.4 2.2 2.2 0 0 0 0-4.4",
  mic: "M12 3.5a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0v-5a3 3 0 0 0-3-3M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3", stop: "M7 7h10v10H7z", camera: "M3.5 8h4l1.5-2.5h6L16.5 8h4v11h-17zM12 10a3.3 3.3 0 1 0 0 6.6 3.3 3.3 0 0 0 0-6.6", eye: "M2.5 12S6 5.8 12 5.8 21.5 12 21.5 12 18 18.2 12 18.2 2.5 12 2.5 12M12 9.2a2.8 2.8 0 1 0 0 5.6 2.8 2.8 0 0 0 0-5.6",
  rec: "M12 4.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6", wifi: "M2.8 9.5a13 13 0 0 1 18.4 0M6 13a8.5 8.5 0 0 1 12 0M9.2 16.3a4 4 0 0 1 5.6 0M12 19.5v.1", voice: "M4 10v4M8 7v10M12 4v16M16 8v8M20 10.5v3", face: "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17M9 9.5v1M15 9.5v1M8.5 14.5c1.8 2 5.2 2 7 0",
  display: "M3.5 5h17v11h-17zM9 20h6M12 16v4", brain: "M6 3.5h12v17H6zM9 8h6M9 12h6M9 16h3", link: "M10 14a4 4 0 0 0 6 .4l3-3a4 4 0 0 0-5.7-5.7L12 7M14 10a4 4 0 0 0-6-.4l-3 3a4 4 0 0 0 5.7 5.7L12 17", chat: "M4 5h16v11H10l-4 3.5V16H4z", key: "M8 11.5a3.8 3.8 0 1 0 0 7.6 3.8 3.8 0 0 0 0-7.6M10.7 12.6 19 4.5M16 7.5l2.5 2.5", phone: "M7.5 3h9v18h-9zM11 18h2",
  update: "M12 4v11M7.5 10.5 12 15l4.5-4.5M5 19.5h14", pulse: "M3 12h4l2.5-6 4.5 12 2.5-6H21", backup: "M4 6h16v4H4zM5.5 10v9h13v-9M10 13.5h4", power: "M12 3.5v8M7 6.8a7.5 7.5 0 1 0 10 0", go: "m9 5 7 7-7 7", back: "m15 5-7 7 7 7", updown: "m8 9.5 4-4 4 4M8 14.5l4 4 4-4", search: "M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13M15.5 15.5 20 20", up: "M12 19V5M6 11l6-6 6 6", tick: "m5 12.5 4.5 4.5L19 7.5", lock: "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3"
};
function icon(name, cls) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS("http://www.w3.org/2000/svg", "path");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); if (cls) s.setAttribute("class", cls);
  p.setAttribute("d", PATHS[name]); s.append(p); return s;
}
let toastTimer;
function toast(text) {
  const t = $("#toast"), open = $("#sheet").open;
  (open ? $("#sheet") : document.body).append(t);
  t.textContent = text; t.className = "show";
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.className = "", Math.max(2200, text.length * 65));
}
async function api(path, body) {
  let r;
  try {
    r = await fetch("/api/" + path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json", "X-Poopsik": "1" }, body: JSON.stringify(body) });
  } catch { throw new Error("Can't reach the Pi. Check that it's plugged in, and that you're on the same Wi-Fi or hotspot."); }
  const out = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== "pair") { join(); throw new Error(out.error); }
  if (!r.ok) throw new Error(out.error || "That didn't work.");
  return out;
}
const tell = (what, more = {}) => api("do", { do: what, ...more });
// Runs something from a button, and says how it went
function press(job, done) {
  return async e => {
    e.preventDefault?.();
    const b = e.currentTarget, btn = b.tagName === "FORM" ? $("button[type=submit]", b) : b;
    if (btn) btn.disabled = true;
    try { const out = await job(e, b), say = typeof done === "function" ? done(out) : done; if (say && out !== false) toast(say); }
    catch (err) { toast(err.message); }
    finally { if (btn) btn.disabled = false; }
  };
}
async function save(changes, quiet) {
  const old = { ...S.settings };
  Object.assign(S.settings, changes);
  try {
    const out = await tell("set", { changes });
    if (out.error) toast(out.error); else if (!quiet) toast("Saved");
  } catch (e) { S.settings = old; toast(e.message); draw(); }
}
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
function ago(t) {
  const m = (Date.now() / 1000 - t) / 60;
  return m < 2 ? "just now" : m < 60 ? `${Math.round(m)} minutes ago` : m < 1440 ? `${plural(Math.round(m / 60), "hour")} ago` : new Date(t * 1000).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
const clock = t => new Date(t * 1000).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
const when = t => new Date(t * 1000).toLocaleString(undefined, { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const size = b => b > 1e9 ? (b / 1e9).toFixed(1) + " GB" : b > 1e6 ? Math.round(b / 1e6) + " MB" : Math.max(1, Math.round(b / 1e3)) + " KB";

// ---- a question on top of the page. Gives back the form, or null if they changed their mind
function sheet({ title, say, body = [], go = "Save", bad, only }) {
  const d = $("#sheet");
  return new Promise(done => {
    let out = null;
    const f = h("form.sheet", { method: "dialog", onsubmit: () => out = f }, h("h1", {}, title), say && h("p.say", {}, say), ...[body].flat(),
      h(".end", {}, h("button.btn.plain", { type: "button", onclick: () => d.close() }, only ? "Close" : "Cancel"), !only && h("button.btn" + (bad ? ".bad" : ""), { type: "submit" }, go)));
    d.replaceChildren(f); d.onclose = () => { document.body.append($("#toast")); done(out); }; d.onclick = e => { if (e.target === d) d.close(); };
    d.showModal();
    (f.querySelector("input,textarea") || f.querySelector(".end button")).focus();
  });
}
const val = (form, name) => form.elements[name].value.trim();

// ---- the parts every page is made of
let n = 0;
const group = (title, foot, ...rows) => h("section.group", {}, title && h("h2", {}, title), h(".rows", {}, ...rows), foot && h("p.foot", {}, foot));
const chip = (name, color) => h("span.icon." + color, {}, icon(name));
function row(label, { value, note, onclick, href, kind = "", lead, end, more } = {}) {
  const el = h((href ? "a" : onclick ? "button" : "div") + ".r" + kind + (lead ? ".has-icon" : ""), { href, onclick, type: onclick && !href ? "button" : null },
    lead, h("span.t", {}, h("span", {}, label), note && h("small", {}, note)), value != null && h("span.v", {}, value), end, more && icon("go", "go"));
  return el;
}
const action = (label, onclick, more = {}) => row(label, { onclick, kind: ".link", ...more });
const danger = (label, onclick, more = {}) => row(label, { onclick, kind: ".bad", ...more });
function toggle(key, name, note) {
  const id = "f" + ++n;
  return h("label.r", { htmlFor: id }, h("span.t", {}, h("span", {}, name), note && h("small", {}, note)),
    h("input.switch", { type: "checkbox", role: "switch", id, checked: S.settings[key] === "yes", onchange: e => save({ [key]: e.target.checked ? "yes" : "no" }, true) }));
}
const paint = i => i.style.setProperty("--p", (i.value - i.min) / (i.max - i.min) * 100 + "%");
function range(key, name, min, max, step, show, note) {
  const id = "f" + ++n, v = h("span.soft.num", {}, show(+S.settings[key]));
  const i = h("input", { type: "range", id, min, max, step, value: S.settings[key], oninput: e => { v.textContent = show(+e.target.value); paint(i); }, onchange: e => save({ [key]: e.target.value }, true) });
  i.value = S.settings[key]; paint(i);
  return h(".stack", {}, h(".top", {}, h("label", { htmlFor: id }, name), v), i, note && h("p.small.soft", {}, note));
}
function choose(key, name, options, note) {
  const about = h("p.small.soft", {}, typeof note === "function" ? note(S.settings[key]) : note || "");
  const seg = h(".seg", { role: "group", "aria-label": name }, options.map(([v, text]) => h("button", {
    type: "button", "aria-pressed": String(S.settings[key] === v), onclick: e => {
      for (const b of seg.children) b.setAttribute("aria-pressed", String(b === e.currentTarget));
      if (typeof note === "function") about.textContent = note(v);
      save({ [key]: v }, true);
    }
  }, text)));
  return h(".stack", {}, h("span", {}, name), seg, note && about);
}
function select(key, name, options, note) {
  const id = "f" + ++n;
  return h(".r", {}, h("label.t", { htmlFor: id }, h("span", {}, name), note && h("small", {}, note)), h("span.pick", {}, h("select", { id, onchange: e => save({ [key]: e.target.value }, true) },
    options.map(([v, text]) => h("option", { value: v, selected: v === S.settings[key] }, text))), icon("updown")));
}
function field(name, props = {}) {
  const id = "f" + ++n;
  return h(".r", {}, h("label", { htmlFor: id }, name), h("input.in", { id, type: "text", autocomplete: "off", ...props }));
}
const spare = text => h(".r.off", {}, h("span.t", {}, text));

// ---- first time on this phone
function join() {
  if ($(".join")) return;
  S = null; clearInterval(timers.state);
  const code = h("input.code", { type: "text", name: "code", inputMode: "numeric", autocomplete: "one-time-code", maxLength: 6, "aria-label": "6-digit code" });
  const form = h("form", { hidden: true, onsubmit: press(async () => { await api("pair", { code: code.value }); start(); }) }, h("p#hint"), code, h("button.btn.wide", { type: "submit" }, "Connect"));
  code.addEventListener("input", () => { if (code.value.length === 6) form.requestSubmit(); });
  const hint = t => { form.hidden = false; $("#hint", form).textContent = t; code.value = ""; code.focus(); };
  app.className = "shell"; app.replaceChildren(h(".join", {}, h("img", { src: "/icon.png", alt: "" }), h(".mood", {}, h("h1", {}, `Connect to ${names}`), h("p.soft", {}, "A 6-digit code will show on his screen. You only need it once on this device.")),
    h("button.btn.wide", {
      type: "button", onclick: async e => {
        const b = e.currentTarget; b.disabled = true;
        try { await api("code", {}); hint("Enter the code on his screen. It works for 5 minutes."); }
        catch (err) { toast(err.message); if (/isn't running/.test(err.message)) hint("He's off, so he can't show it. On the Pi, type: ~/pocket-tv/env/bin/python ~/pocket-tv/web.py --code"); }
        b.disabled = false; b.textContent = "Show a new code"; b.className = "btn plain wide";
      }
    }, "Show the code"), form));
}

// ---- his live screen, and what he's doing
const MOODS = {
  idle: () => ["Ready", { on: "Say “Hey Poopsik,” or press his button.", loading: "Press his button. The wake phrase is still loading.", broken: "The wake phrase isn't working, so press his button.", deaf: "He can't hear his mic right now." }[S.him.wake] || "Press his button to talk. The wake phrase is off."],
  live: () => ["Listening", "His mic and camera are on."], listen: () => ["Listening", "Let go of the button when you're done."], think: () => ["Thinking", ""], talk: () => ["Talking", ""],
  error: () => ["Something's wrong", S.him.text || ""], starting: () => ["Starting", "This takes about a minute."], off: () => ["Off", "The Pi is still on."]
};
const mood = () => S.on ? S.him.mood || "starting" : "off";
const shot = h("img", { alt: "His screen right now", hidden: true }), dark = h(".off", {}, "Off"), moodName = h("strong"), moodMore = h("span.soft");
const tile = (name, pic, job, done, cls = "") => h("button.tile" + cls, { type: "button", "aria-pressed": "false", onclick: press(job, done) }, icon(pic), h("span", {}, name));
const setTile = (t, on, text, pic) => { t.setAttribute("aria-pressed", String(on)); if (t.dataset.was !== text) { t.dataset.was = text; t.replaceChildren(icon(pic), h("span", {}, text)); } };
const tTalk = tile("Talk", "mic", async () => { await tell(S.him.live || S.him.mood === "talk" ? "stop" : "listen"); await refresh(); });
const tLook = tile("Camera", "camera", async () => {
  const p = await tell("photo"), url = "data:image/jpeg;base64," + p.jpg;
  const keep = await sheet({ title: "What he sees", body: h(".clip", { style: "padding:0" }, h("img", { src: url, alt: "The view from his camera" })), go: "Save to Recordings" });
  if (keep) { await tell("picture"); toast("Took a new picture and saved it"); }
});
const tView = tile("Viewfinder", "eye", async () => { await tell("view", { on: !S.him.view }); await refresh(); });
const tRec = tile("Record", "rec", async () => { const on = S.him.rec?.on; await tell("record", { on: !on }); await refresh(); return on; }, on => on ? "Saved to Recordings in a moment" : "Recording. Tell anyone nearby.", ".rec");
const hero = h(".hero", {}, h(".screen", {}, shot, dark), h("p.mood", { role: "status" }, moodName, moodMore), h(".tiles", {}, tTalk, tLook, tView, tRec));
const said = h("p.said");

function patch() {
  names = S.settings.name; document.title = names;
  const m = mood(), [a, b] = (MOODS[m] || MOODS.idle)(), rec = S.him.rec || {};
  if (moodName.textContent !== a) moodName.textContent = a;
  if (moodMore.textContent !== b) moodMore.textContent = b;
  const talking = S.him.live || m === "talk", up = S.on && m !== "starting";
  setTile(tTalk, !!talking, talking ? "Stop" : "Talk", talking ? "stop" : "mic");
  setTile(tView, !!S.him.view, "Viewfinder", "eye");
  const t = Math.max(0, Math.round(S.now - rec.since)); setTile(tRec, !!rec.on, rec.on ? `Stop ${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}` : "Record", rec.on ? "stop" : "rec");
  for (const x of [tTalk, tLook, tView, tRec]) x.disabled = !up;
  if (S.him.text && m !== "error") seen = S.him.text;
  said.textContent = seen || "Nothing yet";
  if (!up) { shot.hidden = true; dark.hidden = false; dark.textContent = S.on ? "Starting" : "Off"; }
  const list = JSON.stringify(S.him.alarms || []), el = $("#alarms");
  if (el && el.dataset.was !== list) drawAlarms(el, list);
  const used = $("#used .v"); if (used) used.textContent = `${S.used} of ${S.settings.daily_limit}`;
  const ws = $("#wakestate"); if (ws) { const w = S.on ? S.him.wake || "loading" : "off", t = { on: "Listening now", loading: "Loading", broken: "Not working. See the log in Health and tests.", deaf: "Can't hear the mic" }[w] || "Off"; if (ws.dataset.was !== t) { ws.dataset.was = t; ws.replaceChildren(row("Status", { end: h("span." + (w === "on" ? "ok" : w === "broken" || w === "deaf" ? "no" : "soft"), {}, t) }), ...(w === "on" ? [row("What his mic hears", { note: "Talk near him, and this should jump", end: h("span.soft.num#level") })] : [])); } const lv = $("#level"); if (lv) lv.textContent = `${S.him.mic ?? 0} of 100`; }
  const sp = $("#spent .v"); if (sp) sp.textContent = `${((S.him.helper?.spent || 0) * 100).toFixed(2)} cents`;
  const me = $("#mestate"); if (me) me.textContent = a;
  if (route === "recordings" && patch.rec !== JSON.stringify([rec.on, rec.making])) { if (patch.rec) loadClips(); patch.rec = JSON.stringify([rec.on, rec.making]); }
}
async function refresh() {
  try { const s = await api("state"); const first = !S; S = s; if (first) draw(); patch(); }
  catch (e) { if (S) { moodName.textContent = "Can't reach him"; moodMore.textContent = e.message; } }
}
let url;
async function mirror() {
  if (S && S.on && mood() !== "starting" && !document.hidden && route === "home") {
    try {
      const r = await fetch("/api/screen.png");
      if (r.ok) { const u = URL.createObjectURL(await r.blob()); await new Promise(ok => { shot.onload = shot.onerror = ok; shot.src = u; }); if (url) URL.revokeObjectURL(url); url = u; shot.hidden = false; dark.hidden = true; }
    } catch { }
  }
  setTimeout(mirror, document.hidden || route !== "home" ? 1200 : S?.him.live || S?.him.mood === "talk" ? 900 : 400);       // slower while he talks, so it doesn't slow him down
}
function drawAlarms(el, was) {
  const list = JSON.parse(was); el.dataset.was = was;
  el.replaceChildren(...(list.length ? list.map(a => row(a.label[0].toUpperCase() + a.label.slice(1), {
    note: a.kind === "timer" ? `Rings at ${clock(a.at)}` : a.daily ? `Every day at ${clock(a.at)}` : when(a.at),
    end: h("button.textbtn.bad", { type: "button", "aria-label": "Cancel " + a.label, onclick: press(async () => { await tell("unalarm", { id: a.id }); await refresh(); }) }, "Cancel")
  })) : [spare("None set")]));
}

// ---- recordings
const clipBox = h(".rows"), clipFoot = h("p.foot");
async function loadClips() {
  try { showClips(await api("clips")); } catch (e) { clipBox.replaceChildren(spare(e.message)); }
}
function showClips({ clips, free }) {
  const making = S.him.rec?.making;
  if (free != null) clipFoot.textContent = `${free} GB free on his memory card. Recordings stay on the Pi, and only connected devices can see them.` + (S.him.rec?.problem ? " " + S.him.rec.problem : "");
  clipBox.replaceChildren(...(making ? [spare("Finishing a recording…")] : []), ...(clips.length ? clips.map(c => {
    const src = "/api/clip/" + c.name, box = h(".stack", {}), kind = { video: "Video", sound: "Sound", picture: "Picture" }[c.kind];
    const open = () => {
      const was = $(".clip", box); if (was) return was.remove();
      box.append(h(".clip", { style: "padding:0" }, c.kind === "picture" ? h("img", { src, alt: "Picture from " + when(c.at) }) : h(c.kind === "video" ? "video" : "audio", { src, controls: true, playsInline: true, preload: "metadata" }),
        h(".top", {}, h("a.textbtn", { href: src + "?save=1", download: c.name }, "Download"), h("button.textbtn.bad", { type: "button", onclick: press(async () => { if (!await sheet({ title: `Delete this ${kind.toLowerCase()}?`, say: "You can't undo this.", go: "Delete", bad: true })) return false; showClips(await tell("erase", { names: [c.name] })); }, "Deleted") }, "Delete"))));
      $("video,audio", box)?.play().catch(() => { });
    };
    box.append(h("button.top", { type: "button", onclick: open }, h("span", {}, when(c.at)), h("span.soft.num", {}, `${kind}, ${size(c.size)}`)));
    return box;
  }) : making ? [] : [h(".empty", {}, h("strong", {}, "No recordings yet"), h("span", {}, "Start one here, or say “Hey Poopsik, record what's going on.”"))]));
}

// ---- pages
const PAGES = {
  home: ["Home", "home", "", () => {
    const say = h("textarea.in", { rows: 1, maxLength: 600, placeholder: `Message ${names}`, "aria-label": `Message ${names}` });
    const send = exact => press(async () => { if (!say.value.trim()) return false; await tell("say", { text: say.value, exact }); say.value = ""; });
    const form = h("form.composer", { onsubmit: send(false) }, say, h("button.send", { type: "submit", "aria-label": "Send" }, icon("up")));
    say.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } });
    const kid = h("input.switch", { type: "checkbox", role: "switch", id: "kids", checked: S.settings.attitude !== "spicy", onchange: e => save({ attitude: e.target.checked ? "clean" : "spicy" }, true) });
    const soon = m => h("button", { type: "button", onclick: press(async () => { await tell("alarm", { at: Date.now() / 1000 + m * 60, label: "timer", timer: true }); await refresh(); }, `${m}-minute timer started`) }, `${m} min`);
    const alarmsBox = h("#alarms");
    return [h(".page.home", {}, hero, h(".rest", {},
      group("Talk to him", null, form, action("Say it word for word", send(true), { note: "He reads your message out loud, and doesn't answer it" }), h(".stack", {}, h("span.small.soft", {}, "Last thing he said"), said)),
      group("Quick settings", null, range("volume", "Volume", 10, 100, 5, v => v + "%"), h("label.r", { htmlFor: "kids" }, h("span.t", {}, h("span", {}, "No swearing"), h("small", {}, "For when kids are around")), kid)),
      group("Timers and reminders", null, alarmsBox, h(".chips", {}, [5, 10, 20, 30].map(soon)), action("Add a reminder", press(async () => {
        const f = await sheet({ title: "New reminder", body: h(".rows", {}, field("Remind me to", { name: "label", maxLength: 80, required: true, placeholder: "Take out the trash" }), field("When", { name: "at", type: "datetime-local", required: true }), h("label.r", {}, h("span.t", {}, "Every day"), h("input.switch", { type: "checkbox", role: "switch", name: "daily" }))) });
        if (!f) return false;
        await tell("alarm", { at: new Date(val(f, "at")) / 1000, label: val(f, "label"), daily: f.elements.daily.checked }); await refresh();
      }, "Reminder saved")))))];
  }],
  recordings: ["Recordings", "film", "", () => {
    const go = kind => press(async () => { const on = S.him.rec?.on; await tell("record", { on: !on, kind }); await refresh(); draw(); return on ? "stopped" : "started"; }, x => x === "started" ? "Recording. Tell anyone nearby." : "Stopped. It's being saved.");
    patch.rec = ""; clipBox.replaceChildren(spare("Loading…")); loadClips();
    const on = S.him.rec?.on, off = !S.on;
    return [h(".page", {}, group(null, "He beeps and shows REC on his screen the whole time. In some places, everyone has to agree before you record their voice.",
      on ? danger("Stop recording", go()) : [action("Record video and sound", go("video"), { note: off ? "Turn him on first" : null }), action("Record sound only", go("sound")), action("Take a picture", press(async () => { await tell("picture"); await loadClips(); }, "Picture saved"))]),
      h("section.group", {}, h("h2", {}, "Saved"), clipBox, clipFoot),
      group("Options", null, range("record_minutes", "Stop by itself after", 1, 60, 1, v => plural(v, "minute"), "Video uses about 20 MB a minute.")))];
  }],
  settings: ["Settings", "settings", "", () => {
    const box = h(".page");
    const fill = q => {
      q = q.trim().toLowerCase();
      if (!q) return box.replaceChildren(...SECTIONS.map(ids => group(null, null, ids.map(id => pageRow(id)))));
      const hits = Object.keys(FIND).filter(id => (PAGES[id][0] + " " + FIND[id]).toLowerCase().includes(q));
      box.replaceChildren(group(null, null, hits.length ? hits.map(id => pageRow(id)) : [spare(`Nothing for “${q}”`)]));
    };
    fill("");
    return [h("label.search", { style: "margin-bottom:20px" }, icon("search"), h("input", { type: "search", placeholder: "Search", "aria-label": "Search settings", oninput: e => fill(e.target.value) })), box];
  }],

  wifi: ["Wi-Fi", "wifi", "blue", wifiPage],
  voice: ["Voice", "voice", "purple", () => {
    const about = { Algenib: "gravelly", Charon: "calm", Orus: "firm", Fenrir: "excitable", Puck: "upbeat", Kore: "firm", Aoede: "breezy", Leda: "youthful", Sulafat: "warm", Gacrux: "mature" };
    return [h(".page", {},
      group(null, "A preview counts as one of the day's questions.", select("voice", "Voice", M.voices.map(v => [v, about[v] ? `${v}, ${about[v]}` : v])), select("accent", "Accent", [["russian", "Russian"], ["british", "British"], ["french", "French"], ["italian", "Italian"], ["none", "None"]]),
        action("Play a preview", press(() => tell("say", { text: "Say hello and tell me, in one sentence, how you slept." })))),
      group(null, null, range("volume", "Volume", 10, 100, 5, v => v + "%"), range("depth", "Depth", 0, 30, 1, v => v ? `${v}% deeper` : "Natural"), range("longest_pause", "Longest pause while talking", 0, 1, .05, v => v ? v.toFixed(2) + " seconds" : "No limit", "Lower sounds quicker. Higher sounds calmer.")))];
  }],
  personality: ["Personality", "chat", "orange", () => {
    const hours = (k, name) => h(".r", {}, h("label.t", { htmlFor: k }, name), h("input.in", { type: "time", id: k, value: S.settings[k] || "", onchange: e => save({ [k]: e.target.value }, true) }));
    const notes = h("textarea.in", { maxLength: 2000, value: M.notes, "aria-label": "Things to remember", placeholder: "Our cat is called Pickles.\nKeep it short at dinner time." });
    return [h(".page", {},
      group(null, "The wake phrase stays “Hey Poopsik,” even if you change his name.", field("Name", { value: S.settings.name, maxLength: 24, onchange: e => save({ name: e.target.value.trim() }) }),
        choose("attitude", "Attitude", [["spicy", "Spicy"], ["clean", "Clean"], ["none", "Cheerful"]], v => ({ spicy: "A gruff Russian uncle with a big heart. He swears.", clean: "The same uncle, with no swearing.", none: "Plain and friendly." })[v])),
      group("No swearing between", "Leave both empty to turn this off.", hours("clean_from", "From"), hours("clean_to", "Until")),
      group("Things to remember", "Google sees this whenever you talk to him, so leave out passwords and anything private.", h(".stack", {}, notes), action("Save", press(async () => { await tell("notes", { text: notes.value }); M.notes = notes.value; }, "Saved"))))];
  }],
  face: ["Face", "face", "pink", () => {
    const s = S.settings, looks = [["carpet", null, "Carpet", "carpet"], ["monster", "ushanka", "Uncle", "monster-hat"], ["monster", "none", "Monster", "monster"], ["tv", null, "Little TV", "tv"], ["baby", null, "Baby", "baby"], ["classic", null, "Green eyes", "classic"]];
    const faces = h(".faces", { role: "group", "aria-label": "Face" }, looks.map(([face, hat, name, pic]) => h("button", {
      type: "button", "aria-pressed": String(s.face === face && (hat === null || s.hat === hat)), onclick: e => {
        for (const b of faces.children) b.setAttribute("aria-pressed", String(b === e.currentTarget));
        save(hat === null ? { face } : { face, hat }, true);
      }
    }, h("img", { src: `/web-${pic}.png`, alt: "", width: 320, height: 256 }), name)));
    return [h(".page", {}, group(null, null, faces), group(null, null, toggle("smoking", "Carpet smokes", "When this is off, or during the no-swearing hours, he has a lollipop."), toggle("captions", "Show his words on the screen"), range("nap_minutes", "Falls asleep after", 1, 30, 1, v => plural(v, "minute"))))];
  }],
  listening: ["Listening", "mic", "red", () => [h(".page", {},
    group("Wake phrase", "He listens for this on the Pi itself. Nothing goes to Google until he hears it.", h("#wakestate"), toggle("wake", "Wake to “Hey Poopsik”"), choose("wake_level", "How easily he wakes", [["low", "Hard"], ["normal", "Normal"], ["high", "Easy"]], "Choose Hard if he wakes by mistake.")),
    group("Conversation", null, choose("reply_speed", "How soon he answers", [["patient", "Patient"], ["normal", "Normal"], ["quick", "Quick"]], "Quick can cut you off if you pause. It takes effect in the next chat."),
      choose("interrupt", "How you interrupt him", [["voice", "Talking"], ["name", "His name"], ["no", "Button only"]], "If he stops for no reason, choose His name."),
      range("listen_seconds", "Keeps listening after he answers", 2, 15, 1, v => plural(v, "second")), range("live_minutes", "Stays on after a button tap", 1, 60, 1, v => plural(v, "minute"), "Only counts quiet time.")))]],
  camera: ["Camera and display", "display", "gray", () => [h(".page", {},
    group("Viewfinder", null, range("viewfinder_minutes", "Closes by itself after", 1, 30, 1, v => plural(v, "minute")), toggle("mirror", "Mirror the picture", "Turn this off to read writing in it.")),
    group("Hardware", null, select("camera_kind", "Camera type", [["night", "Night vision"], ["normal", "Normal"]], "A camera that sees in the dark looks purple on Normal"), select("camera_rotation", "Rotate camera", [["0", "None"], ["90", "90°"], ["180", "180°"], ["270", "270°"]]), toggle("flip_screen", "Screen is upside down")))]],

  connections: ["Connections", "link", "teal", connectionsPage],
  assistant: ["Assistant", "wand", "purple", assistantPage],
  tricks: ["Tricks", "star", "orange", tricksPage],
  routines: ["Routines and briefing", "clock", "red", routinesPage],
  history: ["Chat history", "chat", "green", () => {
    const list = h(".rows");
    const show = async () => {
      const { chats } = await api("history");
      list.replaceChildren(...(chats.length ? chats.map(c => h(".stack", {}, h("span.small.soft", {}, ago(c.at)), c.you && h("p", {}, h("strong", {}, "You  "), c.you), h("p", {}, h("strong", {}, names + "  "), c.him))) : [spare(S.settings.history === "yes" ? "No chats saved yet" : "Chat history is off")]));
    };
    show().catch(e => list.replaceChildren(spare(e.message)));
    return [h(".page", {}, group(null, "It stays on the Pi. It also saves what other people say to him, so let them know.", toggle("history", "Keep a written record")), h("section.group", {}, h("h2", {}, "Chats"), list),
      group(null, null, danger("Erase all chats", press(async () => { if (!await sheet({ title: "Erase every saved chat?", say: "You can't undo this.", go: "Erase", bad: true })) return false; await tell("clear_history"); await show(); }, "Erased"))))];
  }],
  google: ["Google and usage", "key", "blue", () => {
    const used = row("Used today", { value: `${S.used} of ${S.settings.daily_limit}` }); used.id = "used";
    return [h(".page", {}, group("Usage", "He stops asking Google once he reaches the limit, so a stuck button can't run up a bill.", used, range("daily_limit", "Daily limit", 10, 300, 10, v => `${v} questions`), toggle("web_search", "Search the web", "For scores, news, and store hours. Google may charge extra.")),
      group("Google key", "It never leaves the Pi, and nobody can read it here.", row("Key", { value: S.key ? "Saved" : "Missing" }), action(S.key ? "Replace the key" : "Add a key", press(async () => {
        const f = await sheet({ title: "Google key", say: "Get one at aistudio.google.com. Only do this on your own Wi-Fi.", body: h(".rows", {}, field("Key", { name: "key", type: "password", required: true })) });
        if (!f) return false; await tell("key", { key: val(f, "key") }); S.key = true; draw();
      }, "Saved. He's restarting."))),
      group("Models", "He tries these in order. Only change them if one stops working.", h(".stack", {}, h("input.in", { type: "text", value: S.settings.models, "aria-label": "Models", autocapitalize: "none", spellcheck: false, onchange: e => save({ models: e.target.value.trim() }) }))))];
  }],
  devices: ["Connected devices", "phone", "gray", () => [h(".page", {}, group(null, "These can control him. To use him away from home, put Tailscale on the Pi. Never open this page to the internet any other way.", M.phones.map(p => row(p.phone, {
    note: p.me ? "This device" : "Last used " + ago(p.seen), end: h("button.textbtn.bad", { type: "button", onclick: press(async () => { if (!await sheet({ title: `Remove ${p.phone}?`, say: p.me ? "You'll need a new code to connect this device again." : "It will need a new code to connect again.", go: "Remove", bad: true })) return false; await tell("forget", { id: p.id }); if (p.me) return join(); M = await api("more"); draw(); }, "Removed") }, "Remove")
  }))))]],
  update: ["Software update", "update", "gray", updatePage],
  health: ["Health and tests", "pulse", "green", healthPage],
  backup: ["Backup", "backup", "gray", () => {
    const file = h("input", { type: "file", accept: ".json,application/json", hidden: true, onchange: async e => { try { const o = await tell("restore", { backup: JSON.parse(await e.target.files[0].text()) }); toast(`Restored ${plural(o.restored, "setting")}`); await load(); } catch (x) { toast(x instanceof SyntaxError ? "That isn't one of his backups." : x.message); } } });
    return [h(".page", {}, group(null, "Includes his settings and the things he remembers. Your Google key, connections, chats, and recordings aren't in it.", row("Download a backup", { href: "/api/backup", kind: ".link" }), action("Restore from a backup", () => file.click())), file)];
  }],
  power: ["Power", "power", "red", () => {
    const sure = (what, title, say, go, done) => press(async () => { if (!await sheet({ title, say, go, bad: what === "poweroff" })) return false; await tell(what); }, done);
    return [h(".page", {}, group(names, "Turning him off leaves the Pi and this app running.", S.on ? action("Turn off", press(async () => { await tell("off"); await refresh(); draw(); }, "He's off")) : action("Turn on", press(async () => { await tell("on"); await refresh(); draw(); }, "Starting. This takes about a minute.")), action("Restart", press(() => tell("restart"), "Restarting. This takes about a minute."))),
      group("Raspberry Pi", "After a shutdown, unplug the Pi and plug it back in to start it again.", action("Restart the Pi", sure("reboot", "Restart the Pi?", "It takes about 2 minutes.", "Restart", "Restarting the Pi")), danger("Shut down", sure("poweroff", "Shut down the Pi?", "To turn it back on, you'll have to unplug it and plug it back in.", "Shut down", "Shutting down. Wait 20 seconds before you unplug it."))))];
  }]
};
const SECTIONS = [["assistant", "tricks", "routines"], ["wifi", "connections"], ["voice", "personality", "face", "listening", "camera"], ["google", "history", "devices"], ["update", "health", "backup", "power"]];
const FIND = {
  tricks: "learn teach skills new", routines: "morning briefing schedule every day watch news",
  assistant: "claude key full control pi fix install jobs undo hardware parts root",  wifi: "network internet hotspot phone password setup", connections: "weather calendar home assistant lights shortcuts webhook", voice: "accent volume depth deeper pause sound", personality: "name attitude swearing kids notes remember", face: "monster carpet hat smoking captions words sleep nap",
  listening: "wake phrase interrupt mic answer speed", camera: "viewfinder mirror rotate screen flip upside", google: "key limit questions models web search cost", history: "chats record erase", devices: "phones remove access", update: "version new automatic", health: "test speaker mic check log temperature storage speed", backup: "restore download", power: "restart shut down off"
};
const brief = {
  assistant: () => S.him.helper?.asking ? "Needs you" : S.him.helper?.busy ? "Working" : S.claude_key ? "" : "Needs a key",
  wifi: () => ({ phone: "Phone hotspot", wire: "Cable", setup: "Setup network", none: "Not connected", wifi: "Connected" })[S.net] || "", voice: () => S.settings.voice, personality: () => ({ spicy: "Spicy", clean: "Clean", none: "Cheerful" })[S.settings.attitude],
  face: () => ({ carpet: "Carpet", tv: "Little TV", baby: "Baby", classic: "Green eyes", monster: S.settings.hat === "ushanka" ? "Uncle" : "Monster" })[S.settings.face], google: () => `${S.used} of ${S.settings.daily_limit}`, history: () => S.settings.history === "yes" ? "On" : "Off",
  devices: () => String(M.phones.length), update: () => M.updates.new.length ? `${M.updates.new[0].v} available` : M.updates.mine, listening: () => S.settings.wake === "yes" ? "" : "Wake phrase off"
};
const pageRow = id => row(PAGES[id][0], { href: "#" + id, lead: chip(PAGES[id][1], PAGES[id][2]), value: brief[id]?.() || null, more: true });

// ---- Wi-Fi. The list loads after the page, so a slow Pi doesn't hold it up
function wifiPage() {
  const now = h(".rows", {}, spare("Loading…")), known = h(".known"), air = h(""), page = h(".page"), net = more => tell("network", more);
  let last = null;
  const moving = o => { if (o.moving) { now.replaceChildren(spare("Switching networks…")); toast("Switching. His screen shows how it went, and where to find this page."); watch(); } else if (o.kind) show(o); };
  const watch = async () => { for (let i = 0; i < 40; i++) { await new Promise(r => setTimeout(r, 3000)); if (route !== "wifi") return; try { const o = await api("networks"); if (!o.busy) { S.net = o.kind; return show(o); } } catch { } } };
  const add = (name, phone) => press(async () => {
    const f = await sheet({
      title: phone ? "Phone hotspot" : name || "Add a network", say: phone ? "On your iPhone: Settings, Personal Hotspot. Turn on Allow Others to Join and Maximize Compatibility. The password is on that screen, and the name is in Settings, General, About." : null,
      body: h(".rows", {}, (phone || !name) && field("Name", { name: "name", maxLength: 32, required: true, autocapitalize: "none", autocorrect: "off", spellcheck: false }), field("Password", { name: "password", type: "password", minLength: 8, maxLength: 63, required: true }),
        h("label.r", {}, h("span.t", {}, "Connect now"), h("input.switch", { type: "checkbox", role: "switch", name: "now", checked: !phone }))), go: "Save"
    });
    if (!f) return false;
    moving(await net({ what: phone ? "phone" : "wifi", name: f.elements.name ? val(f, "name") : name, password: f.elements.password.value, now: f.elements.now.checked }));
  });
  const bars = s => h("span.bars", { role: "img", "aria-label": `Signal ${s}%` }, [10, 35, 55, 75].map(x => h("i" + (s >= x ? ".on" : ""))));
  const swap = (id, name) => press(async () => {
    const phone = id === "poopsik-phone";
    if (!await sheet({ title: `Switch to ${name}?`, say: phone ? "Open Personal Hotspot on your phone first, and keep that screen open until he connects. He'll use your phone's data." : "This page may stop working for a minute. If he can't connect, he goes back to where he was.", go: "Switch" })) return false;
    moving(await net({ what: "use", id }));
  });
  function show(o) {
    last = o;
    if (!o.ready) return now.replaceChildren(h(".stack", {}, h("p", {}, "One step first: on the Pi, type tv-update and enter your Pi password. Then come back here.")));
    const all = [...o.others, ...(o.phone ? [{ id: "poopsik-phone", name: o.phone, mine: true, phone: true }] : [])], on = all.find(x => x.id === o.on);
    now.replaceChildren(o.busy ? spare("Switching networks…") : row(on ? on.name : { wire: "Network cable", setup: "His own setup network", none: "Not connected" }[o.kind] || "Unknown", { note: on?.phone ? "Your phone's hotspot, using its data" : o.ip ? "Address " + o.ip : null, end: o.signal != null && on ? bars(o.signal) : null, lead: on ? icon("tick", "tick") : null }),
      ...(o.note ? [h(".stack", {}, h("p.warn", {}, "Last try: " + o.note))] : []));
    known.replaceChildren(group("Known networks", null, all.filter(x => x !== on).map(x => row(x.name, { note: x.phone ? "Your phone's hotspot" : null, end: h("span.acts", {}, x.mine && h("button.textbtn.bad", { type: "button", onclick: press(async () => { if (!await sheet({ title: `Forget ${x.name}?`, say: "He'll need the password to join it again.", go: "Forget", bad: true })) return false; show(await net({ what: "forget", id: x.id })); }, "Forgotten") }, "Forget"), h("button.textbtn", { type: "button", onclick: swap(x.id, x.name) }, "Connect")) })),
      !o.phone && action("Add your phone's hotspot", add("", true)), action("Add another network", add(""))));
  }
  const find = action("Search for networks", press(async () => {
    air.replaceChildren(spare("Searching…"));
    const o = await net({ what: "scan" }), have = new Set([...(last?.others || []).map(x => x.name), last?.phone]), fresh = o.found.filter(x => !have.has(x.name));
    air.replaceChildren(...(fresh.length ? fresh.map(x => x.locked ? row(x.name, { onclick: add(x.name), end: h("span.acts", { style: "align-items:center" }, icon("lock", "go"), bars(x.signal)) }) : row(x.name, { kind: ".off", note: "No password, so he can't use it", end: bars(x.signal) })) : [spare("No other networks nearby")]));
  }));
  api("networks").then(show, e => now.replaceChildren(spare(e.message)));
  page.append(h("section.group", {}, h("h2", {}, "Connected to"), now), known, h("section.group", {}, h("h2", {}, "Nearby"), h(".rows", {}, air, find)),
    group(null, "If he finds nothing for 2 minutes, his screen shows a network called Poopsik and its password. Join it with your phone, then add a network here. You can also say “switch to my phone's hotspot.”", toggle("setup_wifi", "Make his own network when he's lost")));
  return [page];
}

function assistantPage() {
  const jobs = h("section.group"), now = h("section.group"), parts = h("section.group"), ask = what => tell("helper", what);
  const NAMES = { look: "Looked", hardware: "Read the parts", change: "Change", write_file: "Saved a file" };
  let was = "", open = new Set();
  const step = s => h(".step", {}, h("strong", {}, s.title || NAMES[s.kind] || s.kind), h("span." + (s.approved === false || !s.good ? "no" : "soft") + ".small", {}, s.undone ? "Undone" : s.approved === false ? "Not allowed" : s.approved == null && s.title ? "Waiting" : s.good ? "" : "Didn't work"),
    s.command && h("pre", {}, s.command), s.output && h("details", {}, h("summary", {}, "Result"), h("pre", {}, s.output)),
    s.undo && h("button.textbtn", { type: "button", onclick: press(async () => { toast("Hold his button to allow it"); await ask({ what: "undo", id: s.id }); await load(); }, "Undone") }, "Undo this"));
  const show = o => {
    const key = JSON.stringify([o.jobs, o.asking, o.busy]); if (key === was) return; was = key;
    now.replaceChildren(...(o.asking ? [h("h2", {}, "He's asking"), h(".rows", {}, h(".stack", {}, h("strong", {}, o.asking.title), h("pre", {}, o.asking.detail), h("p", {}, "Hold his button for 2 seconds to allow it, or tap it to say no. It can't be allowed from here, so nobody can do it from far away."))), h(".rows", {}, danger("Call it off", press(async () => show(await ask({ what: "stop" }))))) ]
      : o.busy ? [h("h2", {}, "Working on"), h(".rows", {}, spare(o.busy), danger("Stop", press(async () => show(await ask({ what: "stop" })), "Stopped")))] : []));
    now.hidden = !o.asking && !o.busy;
    jobs.replaceChildren(h("h2", {}, "Jobs"), h(".rows", {}, o.jobs.length ? o.jobs.map(j => {
      const box = h(".stack", {}, h("button.top", { type: "button", "aria-expanded": String(open.has(j.id)), onclick: () => { open.has(j.id) ? open.delete(j.id) : open.add(j.id); was = ""; show(o); } }, h("span", {}, j.task), h("span.soft.small.num", {}, ago(j.at))), h("p.soft", {}, j.answer || "Working…"));
      if (open.has(j.id) && j.more) box.append(h("p.small.said", {}, j.more));
      if (open.has(j.id)) box.append(h(".steps2", {}, j.steps.length ? j.steps.map(step) : h("p.small.soft", {}, "No steps")), h("p.small.soft", {}, `Took ${plural(j.took || 0, "second")}, and cost ${(j.usd * 100).toFixed(2)} cents`));
      return box;
    }) : spare("Nothing yet")));
  };
  const load = async () => show(await ask({ what: "list" }));
  const tick = async () => { if (route !== "assistant" || !jobs.isConnected) return; try { await load(); } catch (e) { if (!was) jobs.replaceChildren(h(".rows", {}, spare(e.message))); } setTimeout(tick, 2000); };
  setTimeout(tick, 0);
  const box = h("textarea.in", { rows: 1, maxLength: 1500, placeholder: "How hot is he running?", "aria-label": "Ask the assistant" });
  let kind = "pi";
  const about = { pi: "Checks or changes the Pi itself.", ask: "Thinks it through. No web, no picture.", research: "Searches the web first. A few cents each.", look: "Takes a sharp photo with his camera first. Hold things 1 to 2 feet away." };
  const hint = h("p.small.soft", {}, about.pi), seg = h(".seg", { role: "group", "aria-label": "What kind of question" }, [["pi", "The Pi"], ["ask", "Question"], ["research", "Research"], ["look", "Look"]].map(([k, t]) => h("button", { type: "button", "aria-pressed": String(k === kind), onclick: e => { kind = k; for (const b of seg.children) b.setAttribute("aria-pressed", String(b === e.currentTarget)); hint.textContent = about[k]; box.placeholder = { pi: "How hot is he running?", ask: "Is this lease clause normal?", research: "What does this game sell for?", look: "Does this cartridge look real?" }[k]; } }, t)));
  const form = h("form.composer", { onsubmit: press(async () => { if (!box.value.trim()) return false; show(await ask({ what: "ask", task: box.value, kind: kind === "pi" ? "pi" : "ask", look: kind === "look", research: kind === "research" })); box.value = ""; }) }, box, h("button.send", { type: "submit", "aria-label": "Send" }, icon("up")));
  box.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } });
  const why = S.him.helper?.ready;
  return [h(".page", {},
    h("p.foot", { style: "padding:0 4px" }, `Claude looks after the Pi, answers hard questions, does research, and studies photos. Ask here, or tell ${names} to “ask Claude.” Every change to the Pi waits for you to hold his button.`),
    S.claude_key ? group(null, S.on && why && !S.him.helper?.can_ask ? why : null, h(".stack", {}, seg, hint), form) : group(null, "Make one at platform.claude.com, under API keys. It's billed separately from your Claude plan. It stays on the Pi.", action("Add a Claude key", addKey)),
    now, jobs,
    h("section.group", {}, h("h2", {}, "Hardware"), parts, h(".rows", {}, action("Check every part", press(async () => { const o = await ask({ what: "hardware" }); parts.replaceChildren(h(".rows", {}, Object.entries(o.parts).map(([k, v]) => h("details.stack", {}, h("summary", {}, k[0].toUpperCase() + k.slice(1)), h("pre", {}, v))))); }), { note: "Free, and it doesn't use Claude" }))),
    group("Settings", `It stops at the daily limit. Claude sees what the assistant looks at, but saved keys, passwords, chats, and recordings are hidden from it.`, toggle("helper", "Use the assistant"), (() => { const r = row("Used today", { value: "" }); r.id = "spent"; return r; })(), range("helper_cents", "Daily limit", 5, 300, 5, v => v < 100 ? `${v} cents` : `$${(v / 100).toFixed(2)}`),
      select("helper_model", "Claude model", [["claude-haiku-5-5", "Haiku, cheapest"], ["claude-sonnet-5-6", "Sonnet, smarter"]], "For looking after the Pi"), select("brain_model", "Claude model", [["claude-haiku-5-5", "Haiku, cheapest"], ["claude-sonnet-5-6", "Sonnet, smarter"]], "For questions, research, photos, and tricks"), S.claude_key && action("Replace the Claude key", addKey), S.claude_key && danger("Remove the Claude key", press(async () => { if (!await sheet({ title: "Remove the Claude key?", say: "The assistant stops working until you add one.", go: "Remove", bad: true })) return false; await tell("claude_key", { key: "" }); S.claude_key = false; draw(); }, "Removed"))))];
}
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const sayDays = d => d.length === 7 ? "Every day" : d.join() === "0,1,2,3,4" ? "Weekdays" : d.join() === "5,6" ? "Weekends" : d.map(i => DAYS[i]).join(", ");
const clock12 = t => new Date("2026-01-01T" + t).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
function dayPick(on, change) {
  const set = new Set(on), box = h(".seg.days", { role: "group", "aria-label": "Days" }, DAYS.map((d, i) => h("button", { type: "button", "aria-pressed": String(set.has(i)), "aria-label": d, onclick: e => { set.has(i) && set.size > 1 ? set.delete(i) : set.add(i); e.currentTarget.setAttribute("aria-pressed", String(set.has(i))); change?.([...set].sort()); } }, d[0])));
  box.days = () => [...set].sort(); return box;
}
function tricksPage() {
  const list = h("section.group"), box = h("textarea.in", { rows: 1, maxLength: 800, placeholder: "Tell me the Knicks score", "aria-label": "What should he learn?" });
  const show = o => list.replaceChildren(h("h2", {}, "What he knows"), h(".rows", {}, o.tricks.length ? o.tricks.map(t => {
    const out = h("p.small.soft"), el = h(".stack", {}, h("strong", {}, t.title), h("p.soft", {}, t.description), out, h("details", {}, h("summary", {}, "See the program"), h("pre", {}, t.code)),
      h(".top", {}, h("button.textbtn", { type: "button", onclick: press(async () => { out.textContent = "Trying…"; try { out.textContent = "He got: " + (await tell("tricks", { what: "try", name: t.name })).said; } catch (e) { out.textContent = e.message; } }) }, "Try it"),
        h("button.textbtn.bad", { type: "button", onclick: press(async () => { if (!await sheet({ title: `Forget ${t.title}?`, say: "He'd have to learn it again.", go: "Forget", bad: true })) return false; show(await tell("tricks", { what: "forget", name: t.name })); }, "Forgotten") }, "Forget")));
    return el;
  }) : h(".empty", {}, h("strong", {}, "No tricks yet"), h("span", {}, "Teach him one here, or say “learn to flip a coin.”"))));
  tell("tricks", { what: "list" }).then(show, e => list.replaceChildren(h(".rows", {}, spare(e.message))));
  const form = h("form.composer", { onsubmit: press(async () => { if (!box.value.trim()) return false; await tell("helper", { what: "ask", kind: "learn", task: box.value }); box.value = ""; location.hash = "assistant"; }, "Claude is writing it. Watch his screen for the question.") }, box, h("button.send", { type: "submit", "aria-label": "Teach him" }, icon("up")));
  return [h(".page", {}, group("Teach him a trick", "Claude writes it and tries it out, then you hold his button to allow it. Tricks can use the internet, but they can't see your files or change the Pi.", form), list)];
}
function routinesPage() {
  const page = h(".page"), send = more => tell("routines", more);
  const show = r => {
    const b = r.briefing, on = h("input.switch", { type: "checkbox", role: "switch", id: "brief", checked: b.on, onchange: async e => { try { show(await send({ what: "briefing", on: e.target.checked })); } catch (x) { toast(x.message); } } });
    page.replaceChildren(
      group("Morning briefing", "Weather, today's calendar, reminders, and what you're watching. Weather and calendars come from Connections.", h("label.r", { htmlFor: "brief" }, h("span.t", {}, "Give me a briefing"), on),
        h(".r", {}, h("label.t", { htmlFor: "briefat" }, "Time"), h("input.in", { type: "time", id: "briefat", value: b.at, onchange: async e => { if (e.target.value) try { show(await send({ what: "briefing", at: e.target.value })); } catch (x) { toast(x.message); } } })),
        h(".stack", {}, h("span", {}, "Days"), dayPick(b.days, d => send({ what: "briefing", days: d }).catch(x => toast(x.message)))), action("Give it now", press(() => send({ what: "now" }), "Coming up"))),
      group("Watching", "Claude looks these up for each briefing, which costs a few cents.", r.watching.map(t => row(t, { end: h("button.textbtn.bad", { type: "button", onclick: press(async () => show(await send({ what: "watch", text: t, on: false }))) }, "Stop") })), action("Watch something", press(async () => { const f = await sheet({ title: "Watch something", body: h(".rows", {}, field("Topic", { name: "t", maxLength: 120, required: true, placeholder: "The Knicks" })) }); if (!f) return false; show(await send({ what: "watch", text: val(f, "t") })); }))),
      group("Other routines", "He does these by himself, out loud. You can also say “every weekday at 8, tell me the Knicks score.”", r.list.map(x => row(x.what, { note: `${sayDays(x.days)} at ${clock12(x.at)}`, end: h("button.textbtn.bad", { type: "button", onclick: press(async () => show(await send({ what: "remove", id: x.id }))) }, "Remove") })), action("Add a routine", press(async () => {
        const days = dayPick([0, 1, 2, 3, 4, 5, 6]), f = await sheet({ title: "New routine", body: [h(".rows", {}, field("Do this", { name: "w", maxLength: 300, required: true, placeholder: "Tell me a joke" }), field("Time", { name: "a", type: "time", required: true, value: "08:00" })), days] });
        if (!f) return false; show(await send({ what: "add", text: val(f, "w"), at: val(f, "a"), days: days.days() }));
      }, "Saved"))));
  };
  page.append(h(".rows", {}, spare("Loading…")));
  send({ what: "list" }).then(show, e => page.replaceChildren(h(".rows", {}, spare(e.message))));
  return [page];
}
const addKey = press(async () => {
  const f = await sheet({ title: "Claude key", say: "Only do this on your own Wi-Fi.", body: h(".rows", {}, field("Key", { name: "key", type: "password", required: true, placeholder: "sk-ant-…" })) });
  if (!f) return false;
  await tell("claude_key", { key: val(f, "key") }); await refresh(); draw();
}, "Saved");

function connectionsPage() {
  const c = M.connectors, set = out => { M.connectors = out.connectors; draw(); if (out.said) toast(out.said); }, con = more => tell("connect", more);
  const gone = (kind, name) => h("button.textbtn.bad", { type: "button", onclick: press(async () => { if (!await sheet({ title: `Remove ${name || { weather: "the weather", home: "Home Assistant" }[kind]}?`, go: "Remove", bad: true })) return false; set(await con({ what: "remove", kind, name })); }, "Removed") }, "Remove");
  const pick = async found => {
    const mine = new Set((M.connectors.home?.devices || []).map(d => d.id));
    const f = await sheet({ title: "What he can control", say: "Locks, doors, and alarms are left out on purpose.", body: h(".rows", {}, found.map(d => h("label.r", {}, h("span.t", {}, d.name), h("input.switch", { type: "checkbox", role: "switch", value: d.id, checked: mine.has(d.id), "data-name": d.name })))) });
    if (f) set(await con({ what: "devices", devices: [...f.querySelectorAll("input:checked")].map(i => ({ id: i.value, name: i.dataset.name })) }));
  };
  return [h(".page", {},
    group("Weather", "Free, with no account.", c.weather ? row(c.weather.name, { note: c.weather.units === "c" ? "Celsius" : "Fahrenheit", end: gone("weather") }) : null, action(c.weather ? "Change town" : "Add your town", press(async () => {
      const f = await sheet({ title: "Your town", body: h(".rows", {}, field("Town", { name: "town", required: true, placeholder: "Springfield" })), go: "Search" }); if (!f) return false;
      const { places } = await con({ what: "find_place", name: val(f, "town") }); if (!places.length) throw new Error("No town by that name.");
      const g = await sheet({ title: "Which one?", body: [h(".rows", {}, places.map((p, i) => h("label.r", {}, h("span.t", {}, p.name), h("input", { type: "radio", name: "p", value: i, checked: !i })))), h(".rows", {}, h("label.r", {}, h("span.t", {}, "Use Celsius"), h("input.switch", { type: "checkbox", role: "switch", name: "c" })))] }); if (!g) return false;
      set(await con({ what: "weather", place: places[+g.elements.p.value], units: g.elements.c.checked ? "c" : "f" }));
    }))),
    group("Calendars", "He can read them, but not change them.", c.calendars.map(x => row(x.name, { end: gone("calendars", x.name) })), action("Add a calendar", press(async () => {
      const f = await sheet({ title: "Add a calendar", say: "Google Calendar, on a computer: Settings, choose the calendar, then “Secret address in iCal format.” Apple: share the calendar as public, and copy the link.", body: h(".rows", {}, field("Name", { name: "name", maxLength: 30, required: true, placeholder: "Family" }), field("Link", { name: "url", type: "url", required: true, placeholder: "https://…/basic.ics" })) });
      if (!f) return false; set(await con({ what: "calendar", name: val(f, "name"), url: val(f, "url") }));
    }))),
    group("Home Assistant", "For lights, switches, and scenes.", c.home ? [row(c.home.url, { note: c.home.devices.length ? "Controls " + c.home.devices.map(d => d.name).join(", ") : "Can't control anything yet", end: gone("home") }), action("Choose what he controls", press(async () => pick((await con({ what: "home" })).found)))] : action("Connect Home Assistant", press(async () => {
      const f = await sheet({ title: "Home Assistant", say: "For the token, open your profile in Home Assistant, then Security, then “Create token.”", body: h(".rows", {}, field("Address", { name: "url", type: "url", required: true, placeholder: "http://homeassistant.local:8123" }), field("Token", { name: "token", type: "password", required: true })), go: "Connect" });
      if (!f) return false; const out = await con({ what: "home", url: val(f, "url"), token: val(f, "token") }); M.connectors = out.connectors; draw(); await pick(out.found);
    }))),
    group("Shortcuts", "Runs anything with a webhook, like IFTTT, Zapier, n8n, or your own apps.", c.hooks.map(x => row(x.name, { note: x.about || x.site, end: h("span.acts", {}, h("button.textbtn", { type: "button", onclick: press(() => con({ what: "test_hook", name: x.name }), o => o.said) }, "Test"), gone("hooks", x.name)) })), action("Add a shortcut", press(async () => {
      const f = await sheet({ title: "Add a shortcut", body: h(".rows", {}, field("Name", { name: "name", maxLength: 30, required: true, placeholder: "Dinner's ready" }), field("What it does", { name: "about", maxLength: 160, placeholder: "Texts everyone" }), field("Webhook", { name: "url", type: "url", required: true, placeholder: "https://…" })) });
      if (!f) return false; set(await con({ what: "hook", name: val(f, "name"), about: val(f, "about"), url: val(f, "url") }));
    }))))];
}

function updatePage() {
  const u = M.updates, news = h(".page"), prog = h("p.foot", { role: "status" });
  const day = d => new Date(d + "T12:00").toLocaleDateString(undefined, { month: "long", day: "numeric", year: "numeric" });
  const entry = (x, when) => h(".stack", {}, h(".top", {}, h("strong", {}, x.title), h("span.soft.num", {}, x.v)), h("ul.notes", {}, x.notes.map(t => h("li", {}, t))), when && h("span.small.soft", {}, when));
  const show = () => {
    const got = u.past.filter(x => u.got.includes(x.v)), old = u.past.filter(x => !u.got.includes(x.v)), older = h("");
    news.replaceChildren(
      h("section.group", {}, h(".rows", {}, row(u.new.length ? "An update is available" : u.checked ? `${names} is up to date` : "Checking for updates…", { note: u.mine ? `Version ${u.mine}` + (u.at ? `, installed ${when(u.at)}` : "") : null, value: u.new.length ? u.new[0].v : null }),
        u.new.map(x => entry(x)), action(u.new.length ? "Update now" : "Install it again", press(async () => { await tell("update"); watch(); }, "Updating. He'll be back in a minute or two.")),
        action("Check for updates", press(async () => { Object.assign(u, await tell("check_updates")); show(); }, () => u.new.length ? "There's an update" : "You have the newest version"))), prog),
      group("What's new", "You can also ask him, “What's new?”", got.map(x => entry(x))),
      old.length ? h("section.group", {}, h("h2", {}, "Past updates"), h(".rows", {}, older, action(`Show ${plural(old.length, "past update")}`, e => { older.replaceChildren(...old.map(x => entry(x, x.at ? "Installed " + when(x.at) : "From " + day(x.date)))); e.currentTarget.remove(); }))) : "");
  };
  show();
  tell("check_updates").then(x => { Object.assign(u, x); show(); }, e => { const t = $(".r .t span", news); if (!u.checked && t) t.textContent = e.message; });
  const watch = async () => {
    for (let i = 0; i < 150; i++) {
      try { const x = await api("update"); prog.textContent = (x.log.at(-1) || "Starting").replace(/^== /, ""); if (!x.going && i > 3) { M = await api("more"); Object.assign(u, M.updates); show(); prog.textContent = x.result || ""; await refresh(); return; } }
      catch { prog.textContent = "Restarting. This page will come back by itself."; }
      await new Promise(r => setTimeout(r, 2000));
    }
  };
  return [news, h(".page", { style: "margin-top:26px" }, group(null, "It checks at 4 in the morning. If a new version doesn't start, he goes back to the old one.", toggle("auto_update", "Update automatically")))];
}

function healthPage() {
  const p = S.pi, sp = S.speed || {}, checks = h(""), log = h("pre", { hidden: true }), mic = h("p.foot", { role: "status" });
  const stat = (v, name) => v != null && h("", {}, h("b.num", {}, v), h("span", {}, name));
  const secs = v => `${v} s`;
  const stats = [stat(p.temp != null ? `${Math.round(p.temp * 9 / 5 + 32)}°F` : null, "Temperature"), stat(p.memory != null ? p.memory + "%" : null, "Memory in use"), stat(p.disk_free != null ? p.disk_free + " GB" : null, "Storage free"), stat(p.wifi != null ? p.wifi + "%" : null, "Wi-Fi signal"),
    stat({ good: "Good", "was low": "Was low", "low now": "Too low" }[p.power], "Power supply"), stat(p.up != null ? p.up > 86400 ? plural(Math.floor(p.up / 86400), "day") : plural(Math.max(1, Math.round(p.up / 3600)), "hour") : null, "Running for"), stat(sp.start ? secs(Math.round(sp.start.ready)) : null, sp.before ? `To turn on (was ${Math.round(sp.before)} s)` : "To turn on"), stat(sp.answers ? secs(sp.answers) : null, "To answer you"), stat(sp.behind != null ? sp.behind < .15 ? "Keeping up" : secs(sp.behind) : null, sp.behind < .15 ? "In chats" : "Behind you, at worst")].filter(Boolean);
  if (stats.length % 2) stats.push(h(""));
  return [h(".page", {}, group(null, null, h(".stats", {}, stats)),
    h("section.group", {}, h("h2", {}, "Checkup"), h(".rows", {}, checks, action("Check everything", press(async () => { const { checks: all } = await tell("checkup"); checks.replaceChildren(...all.map(c => row(c.what, { note: c.more || null, end: h("span." + (c.good ? "ok" : "no"), {}, c.good ? "Good" : "Needs attention") }))); })))),
    h("section.group", {}, h("h2", {}, "Test his parts"), h(".rows", {}, action("Play four notes on the speaker", press(() => tell("beep"), "You should have heard four notes")), action("Show color bars on the screen", press(() => tell("bars"), "White should be on the left")), action("Record and play back the mic", press(async () => { mic.textContent = "After the beep, talk for 3 seconds. Then he plays it back."; const o = await tell("mic"); mic.textContent = `Loudest sound: ${o.loudest} out of 100. ` + (o.loudest < 6 ? "That's very quiet. Check the mic board." : "That's good."); })), action("Look through the camera", () => tLook.click())), mic),
    h("section.group", {}, h("h2", {}, "Log"), h(".rows", {}, log, action("Show the log", press(async () => { log.textContent = (await api("log")).log || "Nothing yet"; log.hidden = false; log.scrollTop = 1e9; })), action("Copy the log", press(async () => { log.textContent = (await api("log")).log; log.hidden = false; const r = document.createRange(); r.selectNodeContents(log); getSelection().removeAllRanges(); getSelection().addRange(r); document.execCommand("copy"); }, "Copied")))))];
}

// ---- moving around
const main = h("main"), tabs = h("nav.tabs", { "aria-label": "Main" }), sidebar = h("aside.sidebar");
function draw() {
  if (!S || !M) return;
  route = location.hash.slice(1); if (!PAGES[route]) route = "home";
  const top = ["home", "recordings", "settings"], here = top.includes(route) ? route : "settings";
  const link = (id, cls) => h("a", { href: "#" + id, "aria-current": (cls ? here : route) === id ? "page" : null }, cls || !PAGES[id][2] ? icon(PAGES[id][1]) : chip(PAGES[id][1], PAGES[id][2]), PAGES[id][0]);
  tabs.replaceChildren(...top.map(id => link(id, true)));
  const keep = sidebar.scrollTop;
  sidebar.replaceChildren(h(".me", {}, h("img", { src: "/icon.png", alt: "" }), h("", {}, h("strong", {}, S.settings.name), h("small#mestate"))), h("nav", { "aria-label": "Main" }, link("home"), link("recordings")), ...SECTIONS.map((ids, i) => h("nav", { "aria-label": ["Claude", "Network", "Character", "Privacy", "Device"][i] }, ids.map(id => link(id)))));
  sidebar.scrollTop = keep;
  main.className = route === "home" ? "wide" : "";
  main.replaceChildren(h("header.head", {}, here !== route && h("a.back", { href: "#settings" }, icon("back"), "Settings"), h("h1", { tabIndex: -1 }, route === "home" ? S.settings.name : PAGES[route][0])), ...PAGES[route][3]());
  patch();
}
addEventListener("hashchange", () => { if ($("#sheet").open) $("#sheet").close(); draw(); scrollTo(0, 0); $("h1", main)?.focus({ preventScroll: true }); });
async function load() { [S, M] = await Promise.all([api("state"), api("more")]); names = S.settings.name; draw(); }
async function start() {
  try {
    const hi = await api("hello"); names = hi.name;
    if (!hi.in) return join();
    [S, M] = await Promise.all([api("state"), api("more")]);
    app.className = "shell"; app.replaceChildren(sidebar, main, tabs); draw();
    clearInterval(timers.state); timers.state = setInterval(() => document.hidden || refresh(), 1500);
  } catch (e) {
    app.className = "shell"; app.replaceChildren(h(".join", {}, h("img", { src: "/icon.png", alt: "" }), h(".mood", {}, h("h1", {}, "Can't reach him"), h("p.soft", {}, e.message)), h("button.btn.wide", { type: "button", onclick: start }, "Try again")));
  }
}
start(); mirror();
