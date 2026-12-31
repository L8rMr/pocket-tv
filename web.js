"use strict";
const $ = (s, el = document) => el.querySelector(s), app = $("#app");
let S = null, M = null, tab = "home", names = "Poopsik", timers = [], pending = {}, seen = "";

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
  el.append(...kids.flat(9).filter(k => k != null && k !== false));
  return el;
}
let toastTimer;
function toast(text) {
  const t = $("#toast");
  t.textContent = text; t.className = "show";
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.className = "", Math.max(2200, text.length * 65));
}
async function api(path, body) {
  let r;
  try {
    r = await fetch("/api/" + path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json", "X-Poopsik": "1" }, body: JSON.stringify(body) });
  } catch { throw new Error("Can't reach the Pi. Is it plugged in, and are you on the same Wi-Fi or hotspot?"); }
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
    try { const out = await job(e, b); const say = typeof done === "function" ? done(out) : done; if (say) toast(say); }
    catch (err) { toast(err.message); }
    finally { if (btn) btn.disabled = false; }
  };
}
async function save(changes, quiet) {
  const old = { ...S.settings };
  Object.assign(S.settings, changes);
  try {
    const out = await tell("set", { changes });
    if (out.restarting) toast("Saved. He's restarting, so give him a minute."); else if (!quiet) toast("Saved");
  } catch (e) { S.settings = old; toast(e.message); draw(); }
}
function ago(t) {
  const m = (Date.now() / 1000 - t) / 60;
  return m < 2 ? "just now" : m < 60 ? `${Math.round(m)} minutes ago` : m < 1440 ? `${Math.round(m / 60)} hours ago` : new Date(t * 1000).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
const clock = t => new Date(t * 1000).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });

// ---- building blocks for settings
const panel = (title, ...kids) => h("section.panel", {}, h("h2", {}, title), ...kids);
const btn = (text, onclick, kind = "", more = {}) => h("button.btn" + kind, { type: "button", onclick, ...more }, text);
let n = 0;
function toggle(key, name, note) {
  const id = "f" + ++n;
  return h(".item", {}, h(".flip", {}, h("label.name", { htmlFor: id }, name),
    h("input.toggle", { type: "checkbox", role: "switch", id, checked: S.settings[key] === "yes", onchange: e => save({ [key]: e.target.checked ? "yes" : "no" }) })), note && h("p.soft", {}, note));
}
function range(key, name, min, max, step, show, note) {
  const id = "f" + ++n, v = h("span.value", {}, show(+S.settings[key]));
  return h(".item", {}, v, h("label.name", { htmlFor: id }, name),
    h("input", { type: "range", id, min, max, step, value: S.settings[key], oninput: e => v.textContent = show(+e.target.value), onchange: e => save({ [key]: e.target.value }) }), note && h("p.soft", {}, note));
}
function choose(key, name, options, note, wrap) {
  const about = h("p.soft", {}, typeof note === "function" ? note(S.settings[key]) : note || "");
  const seg = h(".seg" + (wrap ? ".wrap" : ""), { role: "group", "aria-label": name }, options.map(([v, text]) => h("button", {
    type: "button", "aria-pressed": String(S.settings[key] === v), onclick: e => {
      for (const b of seg.children) b.setAttribute("aria-pressed", String(b === e.currentTarget));
      if (typeof note === "function") about.textContent = note(v);
      save({ [key]: v });
    }
  }, text)));
  return h(".item", {}, h(".name", {}, name), seg, note && about);
}
function text(key, name, note, more = {}) {
  const id = "f" + ++n;
  return h(".item", {}, h("label.name", { htmlFor: id }, name), h("input", { type: "text", id, value: S.settings[key] || "", onchange: e => save({ [key]: e.target.value.trim() }), ...more }), note && h("p.soft", {}, note));
}
function field(name, props, note) {
  const id = "f" + ++n;
  return h("", {}, h("label.name", { htmlFor: id }, name), h(props.tag || "input", { id, type: "text", autocomplete: "off", ...props, tag: null }), note && h("p.soft", {}, note));
}
const val = (form, name) => form.elements[name].value.trim();

// ---- first time on this phone
function join() {
  if ($(".join")) return;
  S = null; clearInterval(timers.state);
  const code = h("input.code", { type: "text", name: "code", inputMode: "numeric", autocomplete: "one-time-code", maxLength: 6, "aria-label": "The 6-digit code", placeholder: "······" });
  const form = h("form", { hidden: true, onsubmit: press(async () => { await api("pair", { code: code.value }); start(); }) },
    h("p", { id: "hint" }), code, h("button.btn", { type: "submit" }, "Connect this phone"));
  code.addEventListener("input", () => { if (code.value.length === 6) form.requestSubmit(); });
  const hint = t => { form.hidden = false; $("#hint", form).textContent = t; code.value = ""; code.focus(); };
  app.className = "solo";
  app.replaceChildren(h(".join", {}, h("img", { src: "/web-monster-hat.png", alt: "" }), h("section.panel", {},
    h("h1", {}, "Who are you?"), h("p", { style: "margin:12px 0 18px" }, `Only people who can see ${names}'s screen can control him. He'll show you a code to type here. You only do this once.`),
    btn("Show me the code", async e => {
      const b = e.currentTarget; b.disabled = true;
      try { await api("code", {}); hint("Type the 6 numbers on his screen. They work for 5 minutes."); }
      catch (err) { toast(err.message); if (/isn't running/.test(err.message)) hint("He's off, so he can't show it. On the Pi, type: ~/pocket-tv/env/bin/python ~/pocket-tv/web.py --code"); }
      b.disabled = false; b.textContent = "Show me a new code"; b.className = "btn quiet";
    }), form)));
}

// ---- the TV itself
const MOODS = {
  idle: () => S.settings.wake === "yes" ? `Resting. Say “Hey ${names}” to wake him.` : "Resting. Press his button to wake him.",
  live: () => "Listening, and looking through his camera.", listen: () => "Listening to you.", think: () => "Thinking.", talk: () => "Talking.",
  error: () => S.him.text || "Something went wrong.", starting: () => "Waking up. This takes about a minute."
};
const words = h("p.said"), status = h("p.status", { role: "status" }), shot = h("img", { alt: `What's on his screen`, hidden: true }), dark = h("div.off", {}, "Off");
const bListen = btn("Listen", press(() => tell(S.him.live || S.him.mood === "talk" ? "stop" : "listen"))),
  bLook = btn("Look", press(async () => { go("home"); $("#look").replaceChildren(h("p.soft", { style: "margin-top:14px" }, "He's opening his eyes.")); try { const p = await tell("photo"); $("#look").replaceChildren(h("img.look", { src: "data:image/jpeg;base64," + p.jpg, alt: "What he sees right now" })); $("#look").scrollIntoView({ block: "nearest" }); } catch (e) { $("#look").replaceChildren(); throw e; } }), ".quiet"),
  bView = btn("Viewfinder", press(async () => { const on = !S.him.view; await tell("view", { on }); await refresh(); return on; }, on => on ? "His camera is on his screen." : "His face is back."), ".quiet"),
  bPower = btn("Turn off", press(async () => { const on = S.on; await tell(on ? "off" : "on"); await refresh(); return on; }, on => on ? "He's off. The Pi is still on." : "He's waking up. Give him a minute."), ".quiet");
const side = h("aside.side", {}, h(".tv", { "aria-hidden": "false" }, h(".glass", {}, shot, dark), h(".knobs", { "aria-hidden": "true" }, h(".dial"), h(".key"), h(".badge", {}, "")), h("i"), h("i")), status, h(".row", {}, bListen, bLook, bView, bPower));

function patch() {
  names = S.settings.name; document.title = names;
  $(".badge", side).textContent = names.length < 9 ? names : "";
  const mood = S.on ? S.him.mood || "starting" : "off";
  status.textContent = S.on ? (MOODS[mood] || MOODS.idle)() : "He's off.";
  bListen.textContent = S.him.live || mood === "talk" ? "Stop" : "Listen";
  bView.textContent = S.him.view ? "Show his face" : "Viewfinder";
  bListen.disabled = bLook.disabled = bView.disabled = !S.on || mood === "starting";
  bPower.textContent = S.on ? "Turn off" : "Turn on"; bPower.className = "btn" + (S.on ? " quiet" : "");
  if (S.him.text && mood !== "error") seen = S.him.text;
  words.textContent = seen || "Nothing yet.";
  if (!S.on || mood === "starting") { shot.hidden = true; dark.hidden = false; dark.textContent = S.on ? "Warming up" : "Off"; }
  const list = JSON.stringify(S.him.alarms || []);
  if ($("#alarms", pages) && $("#alarms", pages).dataset.was !== list) drawAlarms(list);
  const left = $("#used"); if (left) left.textContent = `${S.used} of ${S.settings.daily_limit} used today`;
}
async function refresh() {
  try { const s = await api("state"); if (pending.set) return; const first = !S; S = s; if (first) draw(); patch(); }
  catch (e) { if (S) { status.textContent = e.message; } }
}
let url;
async function mirror() {
  const wide = matchMedia("(min-width:900px)").matches;
  if (S && S.on && S.him.mood !== "starting" && !document.hidden && (wide || tab === "home")) {
    try {
      const r = await fetch("/api/screen.png");
      if (r.ok) { const u = URL.createObjectURL(await r.blob()); await new Promise(ok => { shot.onload = shot.onerror = ok; shot.src = u; }); if (url) URL.revokeObjectURL(url); url = u; shot.hidden = false; dark.hidden = true; }
    } catch { }
  }
  setTimeout(mirror, document.hidden ? 1500 : 280);
}

// ---- pages
function drawAlarms(was = JSON.stringify(S.him.alarms || [])) {
  const el = $("#alarms", pages), list = JSON.parse(was); el.dataset.was = was;
  el.replaceChildren(...(list.length ? [h("ul.list", {}, list.map(a => h("li", {}, h("", {}, h("strong", {}, a.label), h("p.soft", {},
    a.kind === "timer" ? `Rings at ${clock(a.at)}` : a.daily ? `Every day at ${clock(a.at)}` : new Date(a.at * 1000).toLocaleString(undefined, { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }))),
    h("button.x", { type: "button", "aria-label": "Cancel " + a.label, onclick: press(async () => { await tell("unalarm", { id: a.id }); await refresh(); }, "Canceled") }, "Cancel"))))] : [h("p.soft", {}, "Nothing set. You can also just ask him.")]));
}
const PAGES = {
  home() {
    const kid = S.settings.attitude !== "spicy", say = h("textarea", { name: "text", maxLength: 600, placeholder: `Type to ${names}`, "aria-label": `Type to ${names}`, style: "min-height:84px" });
    const send = exact => press(async () => { await tell("say", { text: say.value, exact }); say.value = ""; }, exact ? "" : "");
    const soon = m => press(async () => { await tell("alarm", { at: Date.now() / 1000 + m * 60, label: "timer", timer: true }); await refresh(); }, `${m} minutes. Starting now.`);
    return [
      panel("Talk to him", say, h(".row", { style: "margin-top:10px" }, btn("Ask him", send(false)), btn("Make him say it", send(true), ".quiet")),
        h(".item", { style: "margin-top:16px" }, h(".name", {}, "The last thing he said"), words), h("#look")),
      panel("Right now", h(".item", {}, h(".flip", {}, h("label.name", { htmlFor: "kids" }, "Kids are around"), h("input.toggle", {
        type: "checkbox", role: "switch", id: "kids", checked: kid, onchange: e => save({ attitude: e.target.checked ? "clean" : "spicy" }, true).then(() => toast(e.target.checked ? "Clean mouth from now on." : "He's free to swear again."))
      })), h("p.soft", {}, "Turns off the swearing. The rest of his attitude stays.")),
        range("volume", "Volume", 10, 100, 5, v => v + "%")),
      panel("Timers and reminders", h("#alarms"), h(".row", { style: "margin-top:12px" }, [5, 10, 20].map(m => btn(`${m} min`, soon(m), ".quiet"))),
        h("details", { style: "margin-top:10px" }, h("summary", {}, "Remind me at a certain time"), h("form", {
          onsubmit: press(async (e, f) => {
            const d = new Date(val(f, "at")); if (isNaN(d)) throw new Error("Pick a day and time first.");
            await tell("alarm", { at: d / 1000, label: val(f, "label"), daily: f.elements.daily.checked }); f.reset(); await refresh();
          }, "Saved")
        }, field("What for?", { name: "label", maxLength: 80, placeholder: "Take out the trash" }), field("When?", { name: "at", type: "datetime-local" }),
          h(".checks", {}, h("label", {}, h("input", { type: "checkbox", name: "daily" }), "Every day at this time")), h("button.btn", { type: "submit" }, "Save the reminder"))))
    ];
  },
  character() {
    const s = S.settings, looks = [["carpet", null, "Carpet", "carpet"], ["monster", "ushanka", "Uncle", "monster-hat"], ["monster", "none", "Monster", "monster"], ["tv", null, "Little TV", "tv"], ["baby", null, "Baby", "baby"], ["classic", null, "Green eyes", "classic"]];
    const faces = h(".faces", { role: "group", "aria-label": "His face" }, looks.map(([face, hat, name, pic]) => h("button", {
      type: "button", "aria-pressed": String(s.face === face && (hat === null || s.hat === hat)), onclick: e => {
        for (const b of faces.children) b.setAttribute("aria-pressed", String(b === e.currentTarget));
        save(hat === null ? { face } : { face, hat });
      }
    }, h("img", { src: `/web-${pic}.png`, alt: "", width: 320, height: 256 }), name)));
    const notes = h("textarea", { id: "notes", maxLength: 2000, value: M.notes, placeholder: "Our cat is called Pickles.\nKeep it short at dinner time." });
    const hours = k => h("input", { type: "time", value: s[k] || "", "aria-label": k === "clean_from" ? "From" : "Until", onchange: e => save({ [k]: e.target.value }) });
    return [
      panel("His face", faces, toggle("smoking", "The Carpet smokes", "Off gives him a lollipop. So do the no-swearing hours.")),
      panel("His voice", h(".item", {}, h("label.name", { htmlFor: "voice" }, "Voice"), h(".row", {}, h("select", { id: "voice", style: "flex:1 1 150px", onchange: e => save({ voice: e.target.value }) },
        M.voices.map(v => h("option", { value: v, selected: v === s.voice }, v + ({ Algenib: ", gravelly man", Charon: ", calm", Orus: ", firm", Fenrir: ", excitable", Puck: ", upbeat", Kore: ", firm", Aoede: ", breezy", Leda: ", youthful", Sulafat: ", warm", Gacrux: ", mature" }[v] || "")))),
        btn("Hear him", press(() => tell("say", { text: "Say hello and tell me, in one sentence, how you slept." })), ".quiet")), h("p.soft", {}, "Hearing him counts as one question.")),
        range("depth", "Deeper", 0, 30, 1, v => v ? v + "%" : "Natural"),
        choose("accent", "Accent", [["russian", "Russian"], ["british", "British"], ["french", "French"], ["italian", "Italian"], ["none", "None"]], null, true),
        range("longest_pause", "Longest pause while talking", 0, 1, .05, v => v ? v.toFixed(2) + " s" : "Leave alone", "Lower is snappier. Higher is calmer.")),
      panel("His attitude", choose("attitude", "How he talks to you", [["spicy", "Spicy"], ["clean", "Clean"], ["none", "Cheerful"]], v => ({ spicy: "A gruff Russian uncle with a huge heart. He swears.", clean: "The same uncle, with no swearing.", none: "Plain and friendly." })[v]),
        h(".item", {}, h(".name", {}, "Never swear between"), h(".row", {}, hours("clean_from"), hours("clean_to")), h("p.soft", {}, "For when the kids are up. Leave these empty to turn it off."))),
      panel("What he knows", text("name", "His name", `This is what he calls himself. The wake phrase stays “Hey Poopsik.”`, { maxLength: 24 }),
        h(".item", {}, h("label.name", { htmlFor: "notes" }, "Things to remember, and house rules"), notes, h("p.soft", { style: "margin-bottom:10px" }, "Google sees this whenever you talk to him, so leave out passwords and anything private."),
          btn("Save", press(async () => { await tell("notes", { text: notes.value }); M.notes = notes.value; }, "Saved. He knows it now."))))
    ];
  },
  settings() {
    const sec = v => v + (v === 1 ? " second" : " seconds"), min = v => v + (v === 1 ? " minute" : " minutes");
    const list = h("#chats");
    const show = async () => {
      const { chats } = await api("history");
      list.replaceChildren(...(chats.length ? chats.map(c => h(".chat", {}, h("p.soft", {}, ago(c.at)), c.you && h("p", {}, h("strong", {}, "You: "), c.you), h("p", {}, h("strong", {}, names + ": "), c.him))) : [h("p.soft", {}, "No chats saved yet.")]));
    };
    return [
      phonePanel(),
      panel("Listening", toggle("wake", `Wake up to “Hey Poopsik”`, "He listens for this on the Pi itself. Nothing goes to Google until he hears it."),
        choose("wake_level", "How easily he wakes", [["low", "Hard"], ["normal", "Normal"], ["high", "Easy"]], "Pick Hard if he wakes up by mistake."),
        choose("reply_speed", "How soon he answers", [["patient", "Patient"], ["normal", "Normal"], ["quick", "Quick"]], "Quick can cut you off if you pause. It counts from the next chat."),
        choose("interrupt", "Cut him off by", [["voice", "Talking"], ["name", "His name"], ["no", "Button only"]], "If he keeps stopping for no reason, pick His name."),
        range("listen_seconds", "Keeps listening after he answers", 2, 15, 1, sec), range("live_minutes", "Stays on after a button tap", 1, 60, 1, min, "Counts quiet time only.")),
      panel("Screen and camera", toggle("captions", "Show his words"), range("nap_minutes", "Falls asleep after", 1, 30, 1, min), range("viewfinder_minutes", "Viewfinder closes after", 1, 30, 1, min), toggle("mirror", "Flip the viewfinder like a mirror", "Turn this off to read writing in it."), toggle("flip_screen", "Screen is upside down"),
        choose("camera_kind", "Camera colors", [["night", "Night camera"], ["normal", "Normal"]], "Yours sees infrared, so it needs Night camera."),
        choose("camera_rotation", "Turn the camera picture", [["0", "None"], ["90", "90°"], ["180", "180°"], ["270", "270°"]], "This, the camera colors, and the upside-down switch restart him, which takes about a minute.")),
      panel("Google", range("daily_limit", "Questions a day", 10, 300, 10, v => v, "A stuck button can't run up a bill past this."), h("p.soft#used", {}, `${S.used} of ${S.settings.daily_limit} used today`),
        h("details", { style: "margin-top:12px" }, h("summary", {}, "Google models, in the order he tries them"), h("", { style: "margin-top:8px" }, text("models", "Models", "Only change this if one stops working.", { autocapitalize: "none", spellcheck: false })))),
      panel("Chat history", toggle("history", "Keep a written record", "It stays on the Pi. Let people know if you turn this on, since it saves what they say, too."),
        h(".row", { style: "margin-top:14px" }, btn("Show chats", press(show), ".quiet"), btn("Erase them all", press(async () => { if (!confirm("Erase every saved chat? You can't undo this.")) return; await tell("clear_history"); await show(); return true; }, x => x && "Erased"), ".bad")), list)
    ];
  },
  connect() {
    const c = M.connectors, set = out => { M.connectors = out.connectors; draw(); if (out.said) toast(out.said); }, gone = (kind, name) => press(async () => { set(await tell("connect", { what: "remove", kind, name })); }, "Removed");
    const con = more => tell("connect", more), places = h("ul.list");
    const units = h("select", { name: "units", "aria-label": "Units" }, h("option", { value: "f" }, "Fahrenheit"), h("option", { value: "c", selected: c.weather?.units === "c" }, "Celsius"));
    const devices = h("");
    const pick = found => {
      const mine = new Set((M.connectors.home?.devices || []).map(d => d.id));
      devices.replaceChildren(h("form", { onsubmit: press(async (e, f) => { const on = [...f.querySelectorAll("input:checked")].map(i => ({ id: i.value, name: i.dataset.name })); set(await con({ what: "devices", devices: on })); }, "Saved. Ask him to turn something on.") },
        h("p", {}, "Pick what he's allowed to control. Locks, doors, and alarms are left out on purpose."),
        h(".checks", {}, found.map(d => h("label", {}, h("input", { type: "checkbox", value: d.id, checked: mine.has(d.id), "data-name": d.name }), d.name))), h("button.btn", { type: "submit" }, "Save these")));
    };
    return [
      panel("Look things up", toggle("web_search", "Search the web", "For scores, news, and store hours. Google may charge extra when he uses it.")),
      panel("Weather", c.weather ? h("ul.list", {}, h("li", {}, h("strong", {}, c.weather.name), h("button.x", { type: "button", onclick: gone("weather") }, "Remove"))) : h("p.soft", {}, "So he can answer “Do I need a coat?” Free, with no account."),
        h("form", { onsubmit: press(async (e, f) => { const out = await con({ what: "find_place", name: val(f, "town") }); places.replaceChildren(...(out.places.length ? out.places.map(p => h("li", {}, h("", {}, p.name), btn("Use this", press(async () => set(await con({ what: "weather", place: p, units: units.value }))), ".quiet.small"))) : [h("p.soft", {}, "No town by that name.")])); }) },
          field("Your town", { name: "town", placeholder: "Springfield" }), units, h("button.btn", { type: "submit" }, "Find it")), places),
      panel("Calendar", c.calendars.length ? h("ul.list", {}, c.calendars.map(x => h("li", {}, h("strong", {}, x.name), h("button.x", { type: "button", onclick: gone("calendars", x.name) }, "Remove")))) : h("p.soft", {}, "So he can answer “What's today look like?” He can read it, but not change it."),
        h("details", {}, h("summary", {}, "Add a calendar"), h("form", { onsubmit: press(async (e, f) => set(await con({ what: "calendar", name: val(f, "name"), url: val(f, "url") }))) },
          field("Name", { name: "name", placeholder: "Family", maxLength: 30 }), field("Private link", { name: "url", type: "url", placeholder: "https://…/basic.ics" }, "Google Calendar, on a computer: Settings, pick the calendar, then “Secret address in iCal format.” Apple: share the calendar as public, and copy the link."), h("button.btn", { type: "submit" }, "Connect it")))),
      panel("Home Assistant", c.home ? h("", {}, h("ul.list", {}, h("li", {}, h("", {}, h("strong", {}, c.home.url), h("p.soft", {}, c.home.devices.length ? "He can control: " + c.home.devices.map(d => d.name).join(", ") : "He can't control anything yet.")), h("button.x", { type: "button", onclick: gone("home") }, "Remove"))),
        btn("Choose what he controls", press(async () => pick((await con({ what: "home" })).found)), ".quiet")) : h("p.soft", {}, "For lights, switches, scenes, and anything else you've set up there."), devices,
        !c.home && h("details", {}, h("summary", {}, "Connect it"), h("form", { onsubmit: press(async (e, f) => { const out = await con({ what: "home", url: val(f, "url"), token: val(f, "token") }); M.connectors = out.connectors; pick(out.found); }, "Connected") },
          field("Address", { name: "url", type: "url", placeholder: "http://homeassistant.local:8123" }), field("Token", { name: "token", type: "password" }, "In Home Assistant: your profile, Security, then “Create token.”"), h("button.btn", { type: "submit" }, "Connect it")))),
      panel("Shortcuts", h("p.soft", {}, "Anything with a webhook, like IFTTT, Zapier, n8n, or your own apps. He runs it when you ask."),
        h("ul.list", {}, c.hooks.map(x => h("li", {}, h("", {}, h("strong", {}, x.name), h("p.soft", {}, x.about || x.site)), h("", { style: "flex:none" }, h("button.x", { type: "button", onclick: press(() => con({ what: "test_hook", name: x.name }), o => o.said) }, "Test"), h("button.x", { type: "button", onclick: gone("hooks", x.name) }, "Remove"))))),
        h("details", {}, h("summary", {}, "Add a shortcut"), h("form", { onsubmit: press(async (e, f) => set(await con({ what: "hook", name: val(f, "name"), about: val(f, "about"), url: val(f, "url") })), "Saved") },
          field("Name", { name: "name", placeholder: "Dinner's ready", maxLength: 30 }), field("What it does", { name: "about", placeholder: "Texts everyone to come down", maxLength: 160 }, "This helps him know when to use it."), field("Webhook address", { name: "url", type: "url", placeholder: "https://…" }), h("button.btn", { type: "submit" }, "Add it"))))
    ];
  },
  care() {
    const u = M.updates, log = h("pre", { hidden: true }), checks = h("ul.list"), mic = h("p.soft", { style: "margin-top:12px" }), prog = h("p.soft", { style: "margin-top:12px" }), news = h("");
    const draw_news = () => news.replaceChildren(h("p", {}, u.new.length ? h("strong", {}, `${u.new.length} new ${u.new.length === 1 ? "change" : "changes"} ready`) : u.known ? "He's up to date." : "Get the newest version once, and he'll keep track after that."),
      u.new.length ? h("ul.list", {}, u.new.slice(0, 8).map(x => h("li", {}, x.what))) : "");
    draw_news();
    const watch = async () => {
      for (let i = 0; i < 150; i++) {
        try { const x = await api("update"); prog.textContent = (x.log.at(-1) || "Starting").replace(/^== /, ""); if (!x.going && i > 3) { prog.textContent = x.result || prog.textContent; M = await api("more"); Object.assign(u, M.updates); draw_news(); await refresh(); return; } }
        catch { prog.textContent = "Restarting. This page will come back by itself."; }
        await new Promise(r => setTimeout(r, 2000));
      }
    };
    const sure = (what, q, done) => press(async () => { if (!confirm(q)) return false; await tell(what); return true; }, x => x && done);
    return [
      panel("Updates", news, h(".row", { style: "margin-top:14px" }, btn(u.new.length || !u.known ? "Update now" : "Update anyway", press(async () => { await tell("update"); watch(); }, "Updating. He'll be back in a minute or two."), u.new.length || !u.known ? "" : ".quiet"),
        btn("Check again", press(async () => { Object.assign(u, await tell("check_updates")); draw_news(); }, "Checked"), ".quiet")), prog, h("", { style: "margin-top:16px" }, toggle("auto_update", "Update by itself at 4 in the morning", "If a new version doesn't start, he goes back to the old one."))),
      panel("Is everything OK?", h("p.soft", { style: "margin-bottom:12px" }, pi()), pace() && h("p.soft", { style: "margin-bottom:12px" }, pace()), btn("Check everything", press(async () => {
        const { checks: all } = await tell("checkup"); checks.replaceChildren(...all.map(c => h("li", {}, h("", {}, h("strong", {}, c.what), c.more && h("p.soft", {}, c.more)), h("span.mark." + (c.good ? "yes" : "no"), {}, c.good ? "Good" : "Fix"))));
      })), checks),
      panel("Test his parts", h(".row", {}, btn("Speaker", press(() => tell("beep"), "You should have heard four notes."), ".quiet"), btn("Screen", press(() => tell("bars"), "Color bars, with white on the left."), ".quiet"), btn("Camera", press(async () => { go("home"); bLook.click(); }), ".quiet"),
        btn("Mic", press(async () => { mic.textContent = "After the beep, talk for 3 seconds. Then he plays it back."; const o = await tell("mic"); mic.textContent = `Loudest sound: ${o.loudest} out of 100. ` + (o.loudest < 6 ? "That's very quiet. Check the mic board." : "That's good."); }), ".quiet")), mic),
      panel("Power", h(".row", {}, btn("Restart Poopsik", press(() => tell("restart"), "Restarting. Give him a minute."), ".quiet"), btn("Restart the Pi", sure("reboot", "Restart the whole Pi? It takes about 2 minutes.", "Restarting the Pi."), ".quiet"),
        btn("Shut down", sure("poweroff", "Shut the Pi down? To turn it back on, you'll have to unplug it and plug it back in.", "Shutting down. Wait 20 seconds before you unplug it."), ".bad"))),
      panel("Who can control him", h("ul.list", {}, M.phones.map(p => h("li", {}, h("", {}, h("strong", {}, p.phone + (p.me ? " (this one)" : "")), h("p.soft", {}, "Last here " + ago(p.seen))),
        h("button.x", { type: "button", onclick: press(async () => { await tell("forget", { id: p.id }); if (p.me) return join(); M = await api("more"); draw(); }, "Removed") }, "Remove")))), h("p.soft", {}, "Away from home? Put Tailscale on the Pi, then use its address. Don't open this to the internet any other way.")),
      panel("Google key", h("p.soft", {}, S.key ? "There's a key saved. It never leaves the Pi, and nobody can read it here." : "He needs a key from aistudio.google.com before he can talk."),
        h("details", {}, h("summary", {}, S.key ? "Replace it" : "Add it"), h("form", { onsubmit: press(async (e, f) => { await tell("key", { key: val(f, "key") }); f.reset(); S.key = true; }, "Saved. He's restarting.") }, field("New key", { name: "key", type: "password" }, "Only do this on your own Wi-Fi."), h("button.btn", { type: "submit" }, "Save the key")))),
      panel("Backup", h("p.soft", { style: "margin-bottom:12px" }, "His settings and what he knows. Your Google key, connectors, and chats aren't in it."), h(".row", {}, btn("Download", () => location.href = "/api/backup", ".quiet"),
        btn("Restore", () => $("#file").click(), ".quiet")), h("input", { type: "file", id: "file", accept: ".json,application/json", hidden: true, onchange: async e => { try { const o = await tell("restore", { backup: JSON.parse(await e.target.files[0].text()) }); toast(`Restored ${o.restored} settings.`); await load(); } catch (x) { toast(x instanceof SyntaxError ? "That isn't one of his backups." : x.message); } } })),
      panel("His log", h(".row", {}, btn("Show the log", press(async () => { log.textContent = (await api("log")).log || "Nothing yet."; log.hidden = false; log.scrollTop = 1e9; }), ".quiet"), btn("Copy it", press(async () => { if (log.hidden) log.textContent = (await api("log")).log; log.hidden = false; const r = document.createRange(); r.selectNodeContents(log); getSelection().removeAllRanges(); getSelection().addRange(r); document.execCommand("copy"); }, "Copied"), ".quiet")), log)
    ];
  }
};
// Your phone's hotspot, and other networks he knows. It loads after the page, so a slow Pi doesn't hold up the rest
function phonePanel() {
  const box = h("", {}, h("p.soft", {}, "Looking…")), found = h("ul.list");
  const where = n => n.busy ? "Switching. This can take a minute." : ({ phone: "He's on your phone's hotspot now, and using its data.", wifi: "He's on Wi-Fi now.", wire: "He's plugged into your network.", setup: "He's on his own setup network, with no internet.", none: "He isn't on any network.", unknown: "" })[n.kind] || "";
  const net = more => tell("network", more);
  const moving = o => { toast(o.moving ? "Switching. Look at his screen: it shows how it went, and where to find the app." : "Saved"); if (o.moving) box.replaceChildren(h("p", {}, "He's switching. If this page stops working, use the address on his screen.")); else if (o.kind) show(o); };
  const form = (what, title, nameNote, go) => {
    const f = h("form", { onsubmit: press(async (e, f) => { const o = await net({ what, name: val(f, "name"), password: f.elements.password.value }); f.reset(); moving(o); }) },
      field(title, { name: "name", maxLength: 32, autocapitalize: "none", autocorrect: "off", spellcheck: false }, nameNote), field("Password", { name: "password", type: "password", maxLength: 63, autocomplete: "off" }), h("button.btn", { type: "submit" }, go));
    return f;
  };
  function show(n) {
    if (!n.ready) return box.replaceChildren(h("p", {}, "One step first. On the Pi, type ", h("strong", {}, "tv-update"), ", and enter your Pi password. Then come back here."));
    const phone = form("phone", "Hotspot name", "Exactly as it is in Settings, General, About, Name.", "Save my phone"), other = form("wifi", "Network name", null, "Save this network");
    const steps = h("details", { open: !n.phone }, h("summary", {}, n.phone ? "Change it" : "Add my phone"),
      h("ol.steps", {}, h("li", {}, "On your iPhone, open Settings, then Personal Hotspot. On some, it's under Cellular."), h("li", {}, "Turn on Allow Others to Join and Maximize Compatibility."), h("li", {}, "Type its name here, and the password from that same screen.")), phone);
    box.replaceChildren(...[h("p#where", {}, where(n)), n.note && h("p.warn", {}, "Last try: " + n.note),
      n.phone && h("ul.list", {}, h("li", {}, h("", {}, h("strong", {}, n.phone), h("p.soft", {}, "He uses it when your Wi-Fi isn't around.")), h("button.x", { type: "button", onclick: press(async () => show(await net({ what: "forget", id: "poopsik-phone" })), "Removed") }, "Remove"))),
      n.phone && h(".row", { style: "margin:14px 0" }, n.kind === "phone" ? btn("Go back to Wi-Fi", press(async () => moving(await net({ what: "use_home" }))), ".quiet") : btn("Switch to my phone now", press(async () => { if (confirm("Is the Personal Hotspot screen open on your phone? Keep it open until he connects.")) moving(await net({ what: "use_phone" })); }), "")),
      steps,
      h("details", {}, h("summary", {}, "Other Wi-Fi networks"), n.others.length ? h("ul.list", {}, n.others.map(o => h("li", {}, h("strong", {}, o.name), o.mine && h("button.x", { type: "button", onclick: press(async () => show(await net({ what: "forget", id: o.id })), "Removed") }, "Remove")))) : "",
        h("p.soft", {}, "For a friend's house, or a new router."), btn("Look for networks", press(async () => {
          const o = await net({ what: "scan" });
          found.replaceChildren(...(o.found.length ? o.found.filter(x => x.name !== n.phone).map(x => h("li", {}, h("", {}, h("strong", {}, x.name), h("p.soft", {}, x.locked ? `Signal ${x.signal}%` : "No password, so he can't use it")), x.locked && btn("Pick", () => { other.elements.name.value = x.name; other.elements.password.focus(); }, ".quiet.small"))) : [h("p.soft", {}, "Nothing nearby.")]));
        }), ".quiet", { style: "margin-top:10px" }), found, other),
      toggle("setup_wifi", "Make his own network when he's lost", "If he finds nothing for 2 minutes, his screen shows a network to join, so you can add one from your phone. He can't chat until he's back online.")].filter(Boolean));
  }
  api("networks").then(show, e => box.replaceChildren(h("p.soft", {}, e.message)));
  return panel("Away from home", box);
}
function pace() {
  const p = S.speed || {}, out = [], sec = v => `${v} second${v === 1 ? "" : "s"}`;
  if (p.start) out.push(`Turned on in ${sec(Math.round(p.start.ready))}, with his face up after ${Math.round(p.start.face)}${p.before ? `. It took ${Math.round(p.before)} before the speed update` : ""}.`);
  if (p.answers) out.push(`Usually starts answering ${sec(p.answers)} after you stop talking.`);
  return out.join(" ");
}
function pi() {
  const p = S.pi, out = [];
  if (p.temp != null) out.push(`${Math.round(p.temp * 9 / 5 + 32)}°F inside`);
  if (p.wifi != null && S.net !== "setup") out.push(`${S.net === "phone" ? "Your hotspot" : "Wi-Fi"} ${p.wifi}%`);
  if (p.disk_free != null) out.push(`${p.disk_free} GB free`);
  if (p.up != null) out.push(p.up > 86400 ? `up ${Math.floor(p.up / 86400)} days` : `up ${Math.max(1, Math.round(p.up / 3600))} h`);
  if (p.power && p.power !== "good") out.push("weak power supply");
  return out.join(" · ");
}
const ICONS = {
  home: "M4 8h16v11H4zM8 3l4 5 4-5M16 12v3", character: "M12 21a8 8 0 1 0 0-16 8 8 0 0 0 0 16M9 12v.5M15 12v.5M9 16c2 1.6 4 1.6 6 0M7 6 5 3M17 6l2-3",
  settings: "M4 7h9M19 7h1M4 17h1M11 17h9M16 4.5v5M8 14.5v5", connect: "M9 7V3M15 7V3M6 7h12v4a6 6 0 0 1-12 0zM12 17v4", care: "M14.5 6.5a4 4 0 0 0-5 5L4 17l3 3 5.5-5.5a4 4 0 0 0 5-5L15 12l-3-3z"
};
const LABELS = { home: "Home", character: "Character", settings: "Settings", connect: "Connect", care: "Care" };
const pages = h("main.pages");
const nav = h("nav", { "aria-label": "Pages" }, Object.keys(LABELS).map(k => {
  const b = h("button", { type: "button", onclick: () => go(k) }), svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("aria-hidden", "true"); path.setAttribute("d", ICONS[k]); svg.append(path); b.append(svg, LABELS[k]); b.dataset.tab = k; return b;
}));
function go(k) { if (k === tab && pages.children.length) return; tab = k; draw(); scrollTo(0, 0); }
function draw() {
  if (!S || !M) return;
  side.classList.toggle("here", tab === "home");
  for (const b of nav.children) b.dataset.tab === tab ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current");
  pages.replaceChildren(...PAGES[tab]());
  if (tab === "home") drawAlarms();
  patch();
}
async function load() { [S, M] = await Promise.all([api("state"), api("more")]); names = S.settings.name; draw(); }
async function start() {
  try {
    const hi = await api("hello"); names = hi.name; document.title = names;
    if (!hi.in) return join();
    [S, M] = await Promise.all([api("state"), api("more")]);
    app.className = ""; app.replaceChildren(side, pages, nav); draw();
    clearInterval(timers.state); timers.state = setInterval(() => document.hidden || refresh(), 1500);
  } catch (e) {
    app.className = "solo"; app.replaceChildren(h(".join", {}, h("img", { src: "/web-monster-hat.png", alt: "" }), h("section.panel", {}, h("h1", { style: "margin-bottom:12px" }, "Can't reach him"), h("p", { style: "margin-bottom:16px" }, e.message), btn("Try again", start))));
  }
}
start(); mirror();
