/* SCARA Web Control - logika GUI. */

const $ = id => document.getElementById(id);
let robotStatus = {};
let points = [];
let editorSteps = [];
let connected = false;
let serverUp = true;

// ------------------------------------------------------------------ HTTP
async function api(path, method = "GET", body = null) {
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body !== null) opts.body = JSON.stringify(body);
  let res;
  try { res = await fetch(path, opts); }
  catch (_) {
    throw new Error("BRAK SERWERA: polecenie nie dotarło do robota. Zatrzymanie tylko wyłącznikiem 24 V.");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "object"
        ? `${j.detail.code}: ${j.detail.message}` : (j.detail || detail);
    } catch (_) {}
    throw new Error(detail);
  }
  return res.json();
}

function toast(msg, ok = false, ms = 3500) {
  const el = $("toast");
  el.textContent = msg;
  el.className = ok ? "ok" : "";
  el.style.display = "block";
  clearTimeout(el._t);
  el._t = setTimeout(() => { el.style.display = "none"; }, ms);
}

async function guarded(fn) {
  try { await fn(); }
  catch (e) {
    const msg = e.message || String(e);
    const long = /PORT_|NO_RESPONSE|BRAK SERWERA|BAD_PROGRAM|krok |zajęty|Serial Monitor/i.test(msg);
    toast(msg, false, long ? 8000 : 3500);
  }
}

// ------------------------------------------------------------- websocket
function connectWS() {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  ws.onopen = () => {
    if (serverUp) return;
    serverUp = true;  // po przerwie stan mogl sie zmienic
    guarded(async () => { await loadStatus(); await loadPoints(); await loadPrograms(); });
  };
  ws.onmessage = ev => handleEvent(JSON.parse(ev.data));
  ws.onclose = () => {
    serverUp = false;
    setConnected(false);
    setTimeout(connectWS, 1500);
  };
}

function handleEvent(ev) {
  if (ev.type === "status") {
    robotStatus = ev.data;
    updateReadouts();
    drawRobot();
  } else if (ev.type === "log") {
    logLine(ev.direction, ev.line);
  } else if (ev.type === "connection") {
    setConnected(ev.connected);
    if (!ev.connected && ev.detail) toast(ev.detail);
  } else if (ev.type === "points_changed") {
    loadPoints();
  } else if (ev.type === "programs_changed") {
    loadPrograms();
  } else if (ev.type === "program") {
    updateProgramStatus(ev);
  } else if (ev.type === "alarm") {
    toast(ev.detail);
  } else if (ev.type === "linear") {
    if (ev.state === "error") toast("Ruch liniowy: " + ev.detail);
    else if (ev.state === "stopped") toast("Ruch liniowy zatrzymany", true);
  }
}

// ------------------------------------------------------------------- UI
// Bez polaczenia ostatnia pozycja jest nieaktualna, wiec znika z ekranu.
function setConnected(value) {
  connected = value;
  if (!connected) {
    robotStatus = {};
    updateReadouts();
  }
  updateConnBadge();
  drawRobot();
}

async function loadStatus() {
  const st = await api("/api/status");
  setConnected(st.connected);
  if (st.connected) {
    robotStatus = st.robot || {};
    updateReadouts();
  }
  drawRobot();
  st.warnings.forEach(w => toast(w, false, 15000));
}

function updateConnBadge() {
  $("badge-conn").textContent = !serverUp ? "BRAK SERWERA"
    : connected ? "POŁĄCZONY" : "ROZŁĄCZONY";
  $("badge-conn").className = "badge" + (connected ? " on" : "");
  $("btn-connect").textContent = connected ? "Rozłącz" : "Połącz";
  $("btn-connect").className = connected ? "" : "primary";
}

// Nazwy punktow i programow wpisuje uzytkownik - nie moga trafic do innerHTML wprost.
function esc(text) {
  const el = document.createElement("span");
  el.textContent = text;
  return el.innerHTML;
}

function fmt(v, digits = 1) {
  return v === undefined ? "—" : Number(v).toFixed(digits);
}

const wrap180 = a => a - 360 * Math.round(a / 360);

function updateReadouts() {
  const s = robotStatus;
  $("val-j1").textContent = fmt(s.j1) + "°";
  $("val-j2").textContent = fmt(s.j2) + "°";
  $("val-z").textContent = fmt(s.z) + " mm";
  $("val-tool").textContent = fmt(s.tool) + "°";
  $("val-phi").textContent = s.j1 === undefined ? "—"
    : fmt(wrap180(s.j1 + s.j2 + s.tool)) + "°";
  $("val-x").textContent = fmt(s.x) + " mm";
  $("val-y").textContent = fmt(s.y) + " mm";
  $("ro-x").textContent = fmt(s.x, 2); $("ro-y").textContent = fmt(s.y, 2);
  $("ro-z").textContent = fmt(s.z, 2); $("ro-j1").textContent = fmt(s.j1, 2);
  $("ro-j2").textContent = fmt(s.j2, 2); 
  // Po SETHOME TOOL skret przewodu J3 jest inny niz kat osi.
  $("ro-tool").textContent = fmt(s.tool, 2)
    + (s.twist !== undefined && s.twist !== s.tool ? ` (przewód ${fmt(s.twist)})` : "");
  $("badge-homed").textContent = "HOMED: " + (s.homed ? "TAK" : "NIE");
  $("badge-homed").className = "badge" + (s.homed ? " on" : " warn");
  $("badge-state").textContent = s.state || "—";
  $("badge-state").className = "badge" + (s.state === "MOVING" ? " warn" : "");
  $("badge-grip").textContent = "SZCZĘKI: " + (s.jaw == null ? "—" : fmt(s.jaw) + " mm");
  $("badge-tool").textContent = "CHWYTAK: "
    + (s.tool_mounted === undefined ? "—" : s.tool_mounted ? "ZAŁOŻONY" : "BRAK");
  $("badge-tool").className = "badge" + (s.tool_mounted ? " on" : "");
  if (s.speed !== undefined && document.activeElement !== $("speed-slider")) {
    $("speed-slider").value = s.speed;
    $("speed-value").textContent = s.speed + "%";
  }
}

function logLine(direction, line) {
  const log = $("console-log");
  const div = document.createElement("div");
  div.className = line.startsWith("ERR") ? "err" : direction;
  div.textContent = (direction === "tx" ? "> " : "< ") + line;
  log.appendChild(div);
  while (log.children.length > 400) log.removeChild(log.firstChild);
  log.scrollTop = log.scrollHeight;
}

// ------------------------------------------------------------ widok 2D / 3D
let view3d = null;         // null = niewczytany albo WebGL odpadl
let viewMode = "2d";
let robotGeometry = null;

function drawRobot() {
  const status = connected ? robotStatus : {};
  VIZ.draw(status, points, viewMode === "2d");
  if (view3d) view3d.update(status, points);
  const warning = status.j1 === undefined
    ? "BRAK POŁĄCZENIA — to nie jest pozycja robota"
    : status.homed ? "" : "POZYCJA NIEPEWNA — robot nie jest zbazowany (HOME)";
  $("viz-warning").textContent = warning;
  $("viz-warning").hidden = !warning;
}

function clearTrail() {
  VIZ.clearTrail();
  if (view3d) view3d.clearTrail();
}

function showView(mode) {
  viewMode = mode;
  const is3d = mode === "3d";
  $("canvas").hidden = is3d;
  $("view3d").hidden = !is3d;
  $("btn-reset-camera").hidden = !is3d;
  $("btn-view-2d").classList.toggle("sel", !is3d);
  $("btn-view-3d").classList.toggle("sel", is3d);
  if (view3d) view3d.setActive(is3d);
  if (!is3d) drawRobot();
}

function rememberView(mode) {
  try { localStorage.setItem("scaraView", mode); } catch (_) { /* tryb prywatny */ }
}

// Do czasu wczytania siatek i przy kazdym bledzie zostaje widok 2D.
async function open3D() {
  $("btn-view-3d").disabled = true;
  try {
    if (!view3d) {
      const { createView3D } = await import("/static/view3d.mjs");
      view3d = await createView3D($("view3d"), robotGeometry, () => {
        view3d = null;
        showView("2d");
        toast("Przeglądarka wyłączyła WebGL — widok 2D. Kliknij 3D, żeby spróbować ponownie.");
      });
    }
    showView("3d");
    drawRobot();
  } catch (e) {
    console.error(e);
    showView("2d");
    toast("Widok 3D nie działa (WebGL albo siatki) — zostaje 2D");
  } finally {
    $("btn-view-3d").disabled = false;
  }
}

$("btn-view-2d").onclick = () => { rememberView("2d"); showView("2d"); };
$("btn-view-3d").onclick = () => { rememberView("3d"); open3D(); };
$("btn-reset-camera").onclick = () => { if (view3d) view3d.resetCamera(); };

// ------------------------------------------------------------ polaczenie
async function refreshPorts() {
  const ports = await api("/api/ports");
  const sel = $("port-select");
  const prev = sel.value;
  sel.innerHTML = "";
  ports.forEach(p => {
    const o = document.createElement("option");
    o.value = p.device;
    o.textContent = `${p.device} — ${p.description}`;
    sel.appendChild(o);
  });
  if (prev && [...sel.options].some(o => o.value === prev)) {
    sel.value = prev;
  } else {
    // Preferuj prawdziwy port COM/tty nad symulatorem, jesli jest.
    const hw = [...sel.options].find(o => !o.value.startsWith("sim"));
    if (hw) sel.value = hw.value;
  }
  const hint = $("conn-hint");
  if (hint) {
    const hwCount = ports.filter(p => !p.device.startsWith("sim")).length;
    hint.textContent = hwCount
      ? "Zamknij Serial Monitor w Arduino IDE przed Połącz"
      : "Brak portów USB — podłącz Mega albo użyj sim";
  }
}

$("btn-refresh-ports").onclick = () => guarded(refreshPorts);
$("btn-connect").onclick = () => guarded(async () => {
  if (connected) { await api("/api/disconnect", "POST"); }
  else {
    const port = $("port-select").value;
    if (!port) throw new Error("brak portu — odśwież listę (⟳) lub podłącz Arduino");
    toast("Łączenie z " + port + "…", true, 2000);
    await api("/api/connect", "POST", { port });
    toast("Połączono z " + port, true);
    clearTrail();
  }
});

// ------------------------------------------------------------------- jog
let jointStep = 1, cartStep = 5;
document.querySelectorAll("#joint-steps button").forEach(b => b.onclick = () => {
  jointStep = parseFloat(b.dataset.step);
  document.querySelectorAll("#joint-steps button").forEach(x => x.classList.remove("sel"));
  b.classList.add("sel");
});
document.querySelectorAll("#cart-steps button").forEach(b => b.onclick = () => {
  cartStep = parseFloat(b.dataset.step);
  document.querySelectorAll("#cart-steps button").forEach(x => x.classList.remove("sel"));
  b.classList.add("sel");
});

// Jog osiowy jest WZGLEDNY (JOGR) - dziala takze przed homingiem,
// co umozliwia reczne dojechanie do pozycji krancowych (homing reczny).
document.querySelectorAll("[data-jog]").forEach(b => b.onclick = () => guarded(async () => {
  const axis = b.dataset.jog;
  const delta = jointStep * parseFloat(b.dataset.dir);
  await api("/api/jog_relative", "POST", { axis, delta });
}));

document.querySelectorAll("[data-cart]").forEach(b => b.onclick = () => guarded(async () => {
  const dx = b.dataset.cart === "x" ? cartStep * parseFloat(b.dataset.dir) : 0;
  const dy = b.dataset.cart === "y" ? cartStep * parseFloat(b.dataset.dir) : 0;
  await api("/api/jog_cartesian", "POST",
    { dx, dy, straight_elbow_up: $("elbow-up").checked,
      keep_orientation: $("keep-orientation").checked });
}));

$("btn-home").onclick = () => guarded(async () => {
  // Bez wczesniejszego bazowania firmware nie zna katow i nie sprawdzi tego sam.
  if (connected && !robotStatus.homed && !confirm(robotStatus.tool_mounted
    ? "HOME z chwytakiem: czy J1 i J2 są ustawione w zakresie ±45°?\nInaczej palce uderzą w podstawę, a łokieć w ramę."
    : "HOME: czy J1 jest ustawione w zakresie ±45°?\nInaczej łokieć uderzy w ramę.")) return;
  toast("Homing w toku…", true);
  await api("/api/home", "POST", {});
  toast("Homing zakończony", true);
  clearTrail();
});
$("btn-stop").onclick = () => guarded(() => api("/api/stop", "POST"));
// Esc = STOP z kazdego miejsca panelu, takze przy pisaniu w polu.
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && !e.repeat && connected) $("btn-stop").click();
});
$("btn-estop").onclick = () => guarded(async () => {
  await api("/api/estop", "POST");
  toast("E-STOP: silniki J1, J2, TOOL odłączone, Z trzyma. Wymagany HOME");
});
$("btn-ready").onclick = () => guarded(() => api("/api/jog", "POST", { axis: "J1", value: 0 }));
$("btn-enable").onclick = () => guarded(async () => {
  await api("/api/enable", "POST");
  toast("Silniki załączone — pozycja nadal wymaga HOME", true);
});
$("btn-grip-open").onclick = () => guarded(() => api("/api/grip", "POST", { closed: false }));
$("btn-jaw").onclick = () => guarded(() =>
  api("/api/jaw", "POST", { spread: parseFloat($("jaw-spread").value) }));
$("btn-grip-close").onclick = () => guarded(() => api("/api/grip", "POST", { closed: true }));

$("btn-sethome-all").onclick = () => guarded(async () => {
  await api("/api/sethome", "POST", {});
  toast("HOME ustawiony ręcznie (wszystkie osie)", true);
  clearTrail();
});
document.querySelectorAll("[data-sethome]").forEach(b => b.onclick = () => guarded(async () => {
  await api("/api/sethome", "POST", { axis: b.dataset.sethome });
  toast(`HOME osi ${b.dataset.sethome} ustawiony ręcznie`, true);
}));

$("speed-slider").oninput = () => {
  $("speed-value").textContent = $("speed-slider").value + "%";
};
$("speed-slider").onchange = () => guarded(() =>
  api("/api/speed", "POST", { percent: parseInt($("speed-slider").value) }));

// ---------------------------------------------------------------- punkty
async function loadPoints() {
  points = await api("/api/points");
  const list = $("points-list");
  list.innerHTML = "";
  points.forEach(p => {
    const li = document.createElement("li");
    li.innerHTML = `<span class="grow"><b>${esc(p.name)}</b>
      <small>(${p.x.toFixed(1)}, ${p.y.toFixed(1)}, Z${p.z.toFixed(1)})</small></span>`;
    const go = document.createElement("button");
    go.textContent = "Go";
    go.title = "Ruch joint do punktu";
    go.onclick = () => guarded(() => api(`/api/points/${encodeURIComponent(p.name)}/goto?keep=${$("keep-orientation").checked}`, "POST"));
    const gol = document.createElement("button");
    gol.textContent = "Go⎯";
    gol.title = "Ruch liniowy do punktu";
    gol.onclick = () => guarded(() => api(`/api/points/${encodeURIComponent(p.name)}/goto?linear=true&keep=${$("keep-orientation").checked}`, "POST"));
    const del = document.createElement("button");
    del.textContent = "✕";
    del.onclick = () => guarded(async () => {
      if (!confirm(`Usunąć punkt "${p.name}"${usedIn(p.name)}?`)) return;
      await api(`/api/points/${encodeURIComponent(p.name)}`, "DELETE");
    });
    li.append(go, gol, del);
    list.appendChild(li);
  });
  updateStepPointSelect();
  drawRobot();
}

$("btn-teach").onclick = () => guarded(async () => {
  const name = $("teach-name").value.trim();
  if (!name) throw new Error("podaj nazwę punktu");
  if (points.some(p => p.name === name)
      && !confirm(`Punkt "${name}" już istnieje${usedIn(name)}. Nadpisać bieżącą pozycją?`)) return;
  await api(`/api/points/teach/${encodeURIComponent(name)}`, "POST");
  $("teach-name").value = "";
  toast(`Punkt "${name}" zapisany`, true);
});

// -------------------------------------------------------------- programy
let editedProgram = null;  // program wczytany do edytora albo ostatnio zapisany

function usedIn(point) {
  const names = (window._programs || [])
    .filter(p => p.steps.some(s => s.point === point)).map(p => p.name);
  return names.length ? ` (używany w programach: ${names.join(", ")})` : "";
}

function orientLabel(p) {
  if (p.orient === "keep") return ", utrzymaj orientację";
  if (p.orient === "phi") return p.phi == null ? ", φ z punktu" : `, φ = ${p.phi}°`;
  return "";
}

const STEP_LABELS = {
  move_joint: p => `Ruch do "${p.point}" (joint)${orientLabel(p)}`,
  move_linear: p => `Ruch liniowy do "${p.point}"${orientLabel(p)}`,
  move_over: p => `Z góry do "${p.point}" (przejazd Z ${p.value} mm)${orientLabel(p)}`,
  move_z: p => `Z do ${p.value} mm`,
  tool: p => `TOOL do ${p.value}°`,
  grip: p => p.value ? "Chwytak: zamknij" : "Chwytak: otwórz",
  jaw: p => `Chwytak: rozstaw ${p.value} mm`,
  wait: p => `Czekaj ${p.value} s`,
};

function updateStepPointSelect() {
  const sel = $("step-point");
  sel.innerHTML = "";
  points.forEach(p => {
    const o = document.createElement("option");
    o.value = p.name; o.textContent = p.name;
    sel.appendChild(o);
  });
}

$("step-type").onchange = () => {
  const t = $("step-type").value;
  const toPoint = t.startsWith("move_") && t !== "move_z";
  $("step-point").style.display = toPoint ? "" : "none";
  $("step-orient").style.display = toPoint ? "" : "none";
  $("step-phi").style.display = toPoint && $("step-orient").value === "phi" ? "" : "none";
  $("step-value").style.display = ["move_z", "move_over", "tool", "wait", "jaw"].includes(t) ? "" : "none";
};

$("step-orient").onchange = () => $("step-type").onchange();

$("btn-add-step").onclick = () => {
  let t = $("step-type").value;
  const step = { type: t, point: null, value: null };
  if (t === "grip_close") { step.type = "grip"; step.value = 1; }
  else if (t === "grip_open") { step.type = "grip"; step.value = 0; }
  else if (t.startsWith("move_") && t !== "move_z") {
    if (t === "move_over") step.value = parseFloat($("step-value").value || "0");
    step.point = $("step-point").value;
    if (!step.point) { toast("najpierw zapisz jakiś punkt (Teach)"); return; }
    const orient = $("step-orient").value;
    step.orient = orient === "point" ? "phi" : orient;
    step.phi = orient === "phi" ? parseFloat($("step-phi").value || "0") : null;
  } else {
    step.value = parseFloat($("step-value").value || "0");
  }
  editorSteps.push(step);
  renderSteps();
};

function renderSteps(activeIndex = null) {
  const list = $("steps-list");
  list.innerHTML = "";
  editorSteps.forEach((s, i) => {
    const li = document.createElement("li");
    if (i === activeIndex) li.classList.add("active-step");
    li.innerHTML = `<span class="grow">${i + 1}. ${esc(STEP_LABELS[s.type](s))}</span>`;
    const up = document.createElement("button");
    up.textContent = "↑";
    up.onclick = () => {
      if (i > 0) { [editorSteps[i - 1], editorSteps[i]] = [editorSteps[i], editorSteps[i - 1]]; renderSteps(); }
    };
    const down = document.createElement("button");
    down.textContent = "↓";
    down.onclick = () => {
      if (i < editorSteps.length - 1) { [editorSteps[i + 1], editorSteps[i]] = [editorSteps[i], editorSteps[i + 1]]; renderSteps(); }
    };
    const del = document.createElement("button");
    del.textContent = "✕";
    del.onclick = () => { editorSteps.splice(i, 1); renderSteps(); };
    li.append(up, down, del);
    list.appendChild(li);
  });
}

$("btn-save-prog").onclick = () => guarded(async () => {
  const name = $("prog-name").value.trim();
  if (!name) throw new Error("podaj nazwę programu");
  if (editorSteps.length === 0) throw new Error("program nie ma kroków");
  // Zapis programu wczytanego do edycji jest zamierzony i nie wymaga pytania.
  if (name !== editedProgram && (window._programs || []).some(p => p.name === name)
      && !confirm(`Program "${name}" już istnieje. Nadpisać?`)) return;
  await api("/api/programs", "POST", {
    name, steps: editorSteps,
    repeat: parseInt($("prog-repeat").value || "1"),
  });
  editedProgram = name;
  toast(`Program "${name}" zapisany`, true);
});

async function loadPrograms() {
  const programs = await api("/api/programs");
  const sel = $("prog-select");
  const prev = sel.value;
  sel.innerHTML = "";
  programs.forEach(p => {
    const o = document.createElement("option");
    o.value = p.name;
    o.textContent = `${p.name} (${p.steps.length} kroków, x${p.repeat})`;
    sel.appendChild(o);
  });
  if (prev) sel.value = prev;
  window._programs = programs;
}

$("btn-load-prog").onclick = () => {
  const prog = (window._programs || []).find(p => p.name === $("prog-select").value);
  if (!prog) return;
  editedProgram = prog.name;
  $("prog-name").value = prog.name;
  $("prog-repeat").value = prog.repeat;
  editorSteps = JSON.parse(JSON.stringify(prog.steps));
  renderSteps();
};

$("btn-del-prog").onclick = () => guarded(async () => {
  const name = $("prog-select").value;
  if (!name || !confirm(`Usunąć program "${name}"?`)) return;
  await api(`/api/programs/${encodeURIComponent(name)}`, "DELETE");
});

$("btn-run").onclick = () => guarded(async () => {
  const name = $("prog-select").value;
  if (!name) throw new Error("wybierz program");
  await api(`/api/programs/${encodeURIComponent(name)}/run`, "POST");
});
$("btn-pause").onclick = () => guarded(() => api("/api/programs/pause", "POST"));
$("btn-resume").onclick = () => guarded(() => api("/api/programs/resume", "POST"));
$("btn-stop-prog").onclick = () => guarded(() => api("/api/programs/stop", "POST"));

function updateProgramStatus(ev) {
  const el = $("prog-status");
  const stepInfo = ev.step !== null && ev.step !== undefined ? `, krok ${ev.step + 1}` : "";
  const labels = {
    running: `▶ ${ev.program}: cykl ${ev.cycle}${stepInfo}`,
    paused: `⏸ ${ev.program}: pauza${stepInfo}`,
    finished: `✔ ${ev.program}: zakończony (${ev.cycle} cykli)`,
    stopped: `■ ${ev.program}: zatrzymany`,
    error: `✖ ${ev.program}: BŁĄD — ${ev.detail}`,
  };
  el.textContent = labels[ev.state] || "";
  el.style.color = ev.state === "error" ? "var(--err)"
    : ev.state === "finished" ? "var(--ok)" : "var(--muted)";
  // Podswietlenie kroku w edytorze, jesli edytowany program == uruchomiony.
  if ($("prog-name").value === ev.program && ev.state === "running") {
    renderSteps(ev.step);
  }
}

// ----------------------------------------------------------------- start
$("btn-send-raw").onclick = () => guarded(async () => {
  const cmd = $("raw-cmd").value.trim();
  if (!cmd) return;
  await api("/api/command", "POST", { command: cmd });
  $("raw-cmd").value = "";
});
$("raw-cmd").addEventListener("keydown", e => {
  if (e.key === "Enter") $("btn-send-raw").click();
});

(async function init() {
  connectWS();
  await guarded(async () => {
    const g = await api("/api/geometry");
    VIZ.configure(g);
    robotGeometry = g;
    $("jaw-spread").max = g.jaw_max;
    $("sethome-pose").textContent =
      `J1 = ${g.sethome.j1}°, J2 = ${g.sethome.j2}° (ramię wyprostowane), Z = ${g.sethome.z} mm`;
    $("sethome-j2").textContent = `${g.home_j2}°`;
  });
  await guarded(refreshPorts);
  await guarded(loadPoints);
  await guarded(loadPrograms);
  $("step-type").onchange();
  await guarded(loadStatus);
  let saved = null;
  try { saved = localStorage.getItem("scaraView"); } catch (_) { /* tryb prywatny */ }
  if (saved !== "2d" && robotGeometry) await open3D();
})();
