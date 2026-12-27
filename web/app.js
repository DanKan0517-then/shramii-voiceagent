// The browser is the phone: it speaks the agent's lines and turns the customer's voice into text.
// Speech uses the browser's own voices and recognition, so it is free and needs no key.
const $ = id => document.getElementById(id);
const SLOTS = ["09-11", "11-13", "14-16", "16-18"], TECHS = ["Ravi", "Salman", "Priya"];
const wait = ms => new Promise(r => setTimeout(r, ms));
const isHindi = text => /[\u0900-\u097F]/.test(text);
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; };

async function api(path, body) {
  const options = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const res = await fetch(path, options), data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The server did not respond. Try again.");
  return data;
}
async function act(fn) { $("note").textContent = ""; try { await fn(); } catch (e) { $("note").textContent = e.message; } }

// ---------- sounds ----------
let audio;
function tone(freqs, seconds, volume = 0.06) {
  if (!$("sound").checked) return;
  audio ||= new AudioContext(); audio.resume();
  const gain = audio.createGain(); gain.gain.value = volume; gain.connect(audio.destination);
  freqs.forEach(f => { const o = audio.createOscillator(); o.frequency.value = f; o.connect(gain); o.start(); o.stop(audio.currentTime + seconds); });
}
const ROWS = [697, 770, 852, 941], COLS = [1209, 1336, 1477], KEYS = "123456789*0#";
const keyTone = key => { const i = KEYS.indexOf(key); tone([ROWS[Math.floor(i / 3)], COLS[i % 3]], 0.15); };
async function ring() { for (let i = 0; i < 2; i++) { tone([400, 450], 0.4); await wait(600); } await wait(300); }

// ---------- the cord ----------
let energy = 0, target = 0;      // 0 = still, 1 = someone is talking
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
function drawCord(time) {
  energy += (target - energy) * 0.08;
  let d = "";
  for (let i = 0; i <= 620; i++) {
    const t = i / 620, a = t * 44 * Math.PI, edge = Math.sin(Math.PI * t);
    const swing = energy * edge * (13 * Math.sin(t * 15 - time / 130) + 7 * Math.sin(t * 34 + time / 90));
    d += `${i ? "L" : "M"}${(t * 460 - 10 + 11 * Math.cos(a)).toFixed(1)} ${(36 + 10 * edge + swing + 15 * Math.sin(a)).toFixed(1)}`;
  }
  $("coil").setAttribute("d", d);
  if (!still) requestAnimationFrame(drawCord);
}
drawCord(0);

// ---------- speaking ----------
const synth = window.speechSynthesis;
let voices = [];
const loadVoices = () => { voices = synth ? synth.getVoices() : []; };
loadVoices(); if (synth) synth.onvoiceschanged = loadVoices;
function pickVoice(lang) {
  const find = test => voices.find(test);
  if (lang === "hi") return find(v => v.lang.startsWith("hi") && /madhur|hemant|\bmale\b/i.test(v.name)) || find(v => v.lang.startsWith("hi"));
  return find(v => /en.IN/.test(v.lang) && /prabhat|ravi|rishi|\bmale\b/i.test(v.name)) || find(v => /en.IN/.test(v.lang)) || find(v => v.lang.startsWith("en"));
}
let stopSpeaking = () => {};
function speak(text) {
  $("caption").textContent = text; $("caption").className = ""; $("status").textContent = "DK is speaking"; target = 1;
  return new Promise(resolve => {
    let timer;
    const finish = () => { clearTimeout(timer); target = 0; resolve(); };
    stopSpeaking = () => { if (synth) synth.cancel(); finish(); };
    const lang = isHindi(text) ? "hi" : "en", voice = pickVoice(lang);
    if (!$("sound").checked || !synth || !voice) {
      if ($("sound").checked) $("note").textContent = lang === "hi" ? "This device has no Hindi voice, so read DK’s words here." : "This browser has no voice, so read DK’s words here.";
      timer = setTimeout(finish, 700); return;
    }
    const u = new SpeechSynthesisUtterance(text.replace(/\bAM\b/g, "A M").replace(/\bPM\b/g, "P M"));
    u.voice = voice; u.lang = voice.lang; u.rate = 1.02; u.pitch = 0.95; u.onend = u.onerror = finish;
    timer = setTimeout(finish, 3000 + text.length * 110);   // some browsers forget to say when they are done
    synth.speak(u);
  });
}

// ---------- listening ----------
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let ear = null, micBlocked = !Recognition, hindi = false;
function stopListening() { if (ear) { const e = ear; ear = null; e.onresult = e.onend = e.onerror = null; e.abort(); } $("mic").className = ""; $("mic").textContent = "Talk"; target = 0; }
function listen() {
  if (micBlocked || ear || !myTurn) return;
  ear = new Recognition();
  ear.lang = hindi ? "hi-IN" : "en-IN"; ear.interimResults = true;
  let heard = "";
  ear.onresult = e => {
    heard = [...e.results].map(r => r[0].transcript).join(" ").trim(); target = 0.8;
    $("caption").textContent = heard; $("caption").className = "you";
    if (e.results[e.results.length - 1].isFinal) act(() => send(heard));
  };
  ear.onerror = e => {
    if (e.error === "not-allowed" || e.error === "service-not-allowed") { micBlocked = true; $("note").textContent = "The microphone is blocked. Allow it in the browser’s site settings, or type below."; }
    else if (e.error === "network") { micBlocked = true; $("note").textContent = "This browser cannot turn speech into text. Use Chrome or Edge, or type below."; }
  };
  ear.onend = () => { stopListening(); if (myTurn) { $("status").textContent = "Your turn"; $("mic").disabled = micBlocked; } };
  $("mic").className = "on"; $("mic").textContent = "Listening"; $("status").textContent = "Your turn, speak now"; target = 0.25;
  try { ear.start(); } catch { stopListening(); }
}

// ---------- a call ----------
let live = false, myTurn = false, started = 0;
function setTurn(on) {
  myTurn = on;
  document.querySelectorAll("#keys button, #form button, #text, #silent").forEach(e => e.disabled = !on);
  $("mic").disabled = !on || micBlocked;
}
async function send(text) {
  if (!myTurn) return;
  setTurn(false); stopListening(); $("text").value = ""; $("status").textContent = "DK is thinking";
  $("caption").textContent = text || "(silence)"; $("caption").className = "you";
  await api("/api/reply", { text });
}
function addLine(line) {
  const li = el("li", null, line.speaker);
  li.append(el("b", { agent: "DK", customer: "You", system: "Note" }[line.speaker]), el("span", line.text || "(silence)"));
  $("log").append(li); $("log").scrollTop = $("log").scrollHeight;
}
// With a script (a test case), the replies are sent for the customer. null means silence.
async function call(visit = $("who").value, script = []) {
  script = [...script];
  live = true; hindi = false; started = Date.now(); $("log").replaceChildren();
  $("call").textContent = "Hang up"; $("call").classList.add("live"); setBusy(true);
  $("status").textContent = "Ringing"; $("caption").textContent = ""; $("caption").className = "";
  try { await api("/api/call/" + visit, {}); } catch (e) { endCall(); throw e; }
  await ring();
  let shown = 0, done = false;
  while (live && !done) {
    let c;
    try { c = await api("/api/call"); } catch (e) { $("note").textContent = e.message; await wait(1000); continue; }
    while (live && shown < c.lines.length) {
      const line = c.lines[shown++]; addLine(line);
      if (line.speaker === "agent") { hindi = isHindi(line.text); await speak(line.text); }
      if (line.speaker === "system") $("caption").textContent = line.text;
    }
    if (c.done) { done = shown >= c.lines.length; }
    else if (live && c.waiting && !myTurn && shown >= c.lines.length) {
      const now = await api("/api/call");                    // still our turn after all that talking?
      if (live && now.waiting && now.lines.length === shown) { setTurn(true); $("status").textContent = "Your turn"; if (script.length) { await wait(700); await send(script.shift()); } else listen(); }
    } else if (!c.waiting && myTurn) { setTurn(false); stopListening(); }
    await wait(300);
  }
  if (!done) await api("/api/hangup", {});
  while (!(await api("/api/call")).done) await wait(300);     // let the agent save the call
  tone([480, 620], 0.35); endCall();
  await refresh();
}
function endCall() {
  live = false; setTurn(false); stopListening(); $("timer").textContent = "";
  $("call").textContent = "Call"; $("call").classList.remove("live"); $("status").textContent = "Call ended"; setBusy(false);
}
function hangUp() { live = false; $("call").disabled = true; $("status").textContent = "Hanging up"; setTurn(false); stopListening(); stopSpeaking(); }
setInterval(() => { if (live) { const s = Math.floor((Date.now() - started) / 1000); $("timer").textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; } }, 500);

// ---------- the board ----------
const before = {};
function setBusy(on) {
  $("day").disabled = $("reset").disabled = $("who").disabled = on;
  document.querySelectorAll("#cases button").forEach(b => b.disabled = on);
  $("call").disabled = !live && (on || !$("who").options.length);
}
async function refresh() {
  const s = await api("/api/state"), picked = $("who").value;
  $("date").textContent = new Date(s.date + "T00:00").toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" });
  $("mode").textContent = s.llm ? "Groq reads the replies. If it fails, simple keyword rules take over." : "No Groq key is set, so simple keyword rules read the replies.";
  $("who").replaceChildren(...s.to_call.map(v => { const o = el("option", `${v.name}, ${v.appliance}, ${v.slot}`); o.value = v.id; return o; }));
  if (s.to_call.some(v => v.id == picked)) $("who").value = picked;
  const head = el("tr"); ["Slot", ...TECHS].forEach(t => head.append(el("th", t)));
  $("schedule").replaceChildren(head, ...SLOTS.map(slot => {
    const row = el("tr"); row.append(el("th", slot));
    TECHS.forEach(t => {
      const v = s.schedule.find(x => x.technician === t && x.slot === slot), id = t + slot, now = v ? v.customer + v.status : "";
      const cell = el("td", v ? null : "Free", v ? (v.needs_human ? "person" : v.status) : "free");
      if (v) cell.append(el("b", v.customer), el("div", `${v.appliance}, ${v.status === "booked" ? "not called yet" : v.status}`));
      if (v && v.status !== "booked") cell.append(el("div", v.reason, "why"));
      if (id in before && before[id] !== now) cell.classList.add("changed");
      before[id] = now; row.append(cell);
    });
    return row;
  }));
  $("humans").replaceChildren(...(s.humans.length ? s.humans.map(h => { const li = el("li"); li.append(el("b", h.customer), h.human_reason); return li; }) : [el("li", "Nobody yet. Try saying there is a burning smell.")]));
  $("json").textContent = s.last_call ? JSON.stringify(s.last_call, null, 2) : "Finish a call to see it here.";
  setBusy(s.busy);
  return s;
}

// ---------- test cases ----------
async function playCase(c, result) {
  document.querySelectorAll("#cases .result").forEach(r => { r.textContent = ""; r.className = "result"; });
  result.textContent = "Playing";
  try {
    await api("/api/reset", {}); await refresh(); $("who").value = c.visit;
    await call(c.visit, c.replies);
    const s = await api("/api/state"), last = s.last_call, name = last && last.customer;
    const slot = (s.schedule.find(v => v.customer === name) || {}).slot;
    const ok = last && last.status === c.status && slot === c.slot && (last.human_reason || "").includes(c.human || "") && last.needs_human === !!c.human;
    result.textContent = ok ? "Passed" : "Different result"; result.classList.add(ok ? "ok" : "bad");
  } catch (e) { result.textContent = ""; throw e; }
}
async function loadCases() {
  $("cases").replaceChildren(...(await api("/api/cases")).map(c => {
    const li = el("li"), b = el("button"), result = el("span", "", "result");
    b.append(el("b", c.title.replace(/^\d+[ab]?\. /, "")), el("span", c.expect));
    b.onclick = () => act(() => playCase(c, result));
    li.append(b, result); return li;
  }));
}

// ---------- buttons ----------
KEYS.split("").forEach(key => {
  const b = el("button"); b.type = "button"; b.append(el("b", key));
  const hint = { 1: "confirm", 2: "cancel", 3: "move" }[key]; if (hint) b.append(el("span", hint));
  b.onclick = () => { keyTone(key); act(() => send(key)); };
  $("keys").append(b);
});
$("call").onclick = () => act(live ? hangUp : () => call());
$("mic").onclick = () => ear ? stopListening() : listen();
$("silent").onclick = () => act(() => send(null));
$("text").onfocus = stopListening;
$("form").onsubmit = e => { e.preventDefault(); const t = $("text").value.trim(); if (t) act(() => send(t)); };
$("sound").onchange = () => { if (!$("sound").checked) stopSpeaking(); };
$("reset").onclick = () => act(async () => { await api("/api/reset", {}); $("log").replaceChildren(); await refresh(); $("caption").textContent = "Pick a customer and press Call."; $("caption").className = ""; $("status").textContent = "Line is free"; });
$("day").onclick = () => act(async () => {
  await api("/api/run-day", {}); $("log").replaceChildren(); $("status").textContent = "Calling everyone"; $("caption").textContent = "Scripted customers are answering. Watch the board."; target = 0.6;
  while ((await refresh()).busy) await wait(700);
  target = 0; $("status").textContent = "Line is free"; $("caption").textContent = "Everyone has been called. Press Reset data to start again."; $("caption").className = "";
});
if (micBlocked) $("mic").textContent = "Talking needs Chrome or Edge";
setTurn(false); act(async () => { await loadCases(); await refresh(); });
