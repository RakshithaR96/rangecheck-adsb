// The map page. Once a second it asks the dashboard server for the latest state and redraws.
// It never decides whether an aircraft is suspicious: statuses and alerts always come from Black Picket.

// Worst first: this is also the order of the legend and the table.
const STATUSES = {
  SUSPECT:    { colour: "#dc3c3d", ring: "solid",  label: "Suspect",    meaning: "contradicts the evidence" },
  UNVERIFIED: { colour: "#e07b00", ring: "dashed", label: "Unverified", meaning: "no range reply, possible ghost" },
  PENDING:    { colour: "#767676", ring: null,     label: "Pending",    meaning: "not enough evidence yet" },
  VERIFIED:   { colour: "#0a8f1e", ring: null,     label: "Verified",   meaning: "position matches the range" },
};
const ORDER = Object.keys(STATUSES);
const POLL_MS = 1000;

const map = L.map("map").setView([43.6777, -79.6248], 8);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 15,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);

const stationLayer = L.layerGroup().addTo(map);
const aircraft = new Map(); // ICAO address -> { marker, trail }
let stationDrawn = "";

// ------------------------------------------------------------------ drawing

/** A plane pointing along its track. Alerts also get a ring, so colour is never the only signal. */
function planeSvg(status, trackDeg = 0, size = 28) {
  const s = STATUSES[status];
  const ring = s.ring
    ? `<circle cx="14" cy="14" r="12.5" fill="none" stroke="${s.colour}" stroke-width="2"
         ${s.ring === "dashed" ? 'stroke-dasharray="4 3"' : ""}/>`
    : "";
  return `<svg width="${size}" height="${size}" viewBox="0 0 28 28" aria-hidden="true">${ring}
    <path transform="rotate(${Number(trackDeg) || 0} 14 14)" fill="${s.colour}" stroke="#fff" stroke-width="1"
      d="M14 4 L16 11 L23 16 L23 18 L16 16 L15.5 21 L18 23 L18 24.5 L14 23.5 L10 24.5 L10 23 L12.5 21 L12 16 L5 18 L5 16 L12 11 Z"/>
  </svg>`;
}

/** Callsigns come from a radio broadcast anyone can fake, so they are only ever added as plain text. */
function textElement(tag, text, className = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = className;
  return el;
}

const nameOf = (t) => t.callsign || t.icao;
const rangeError = (t) => (t.residual_m == null ? "–"
  : t.residual_m >= 1000 ? `${(t.residual_m / 1000).toFixed(1)} km` : `${Math.round(t.residual_m)} m`);

function drawStation(st) {
  const key = JSON.stringify(st);
  if (key === stationDrawn) return;
  stationDrawn = key;
  stationLayer.clearLayers();
  const centre = [st.lat, st.lon];
  for (let km = 50; km <= st.coverage_m / 1000; km += 50) {
    L.circle(centre, { radius: km * 1000, color: "#6b7680", weight: 1, fill: false, interactive: false })
      .addTo(stationLayer);
    L.marker([st.lat + km / 111.2, st.lon], {
      interactive: false,
      icon: L.divIcon({ className: "ring-label", html: `${km} km`, iconSize: [40, 14], iconAnchor: [-4, 14] }),
    }).addTo(stationLayer);
  }
  L.circleMarker(centre, { radius: 6, color: "#fff", weight: 2, fillColor: "#191919", fillOpacity: 1 })
    .bindTooltip("Range Station (simulated)").addTo(stationLayer);
  map.setView(centre, 8);
}

function drawAircraft(tracks) {
  const seen = new Set();
  for (const t of tracks) {
    seen.add(t.icao);
    let a = aircraft.get(t.icao);
    if (!a) {
      a = { trail: L.polyline([], { weight: 2, opacity: 0.6, interactive: false }).addTo(map),
            marker: L.marker([t.lat, t.lon]).addTo(map) };
      aircraft.set(t.icao, a);
    }
    const look = `${t.status} ${t.track_deg} ${nameOf(t)} ${rangeError(t)} ${t.alt_m}`;
    a.trail.setLatLngs(t.trail).setStyle({ color: STATUSES[t.status].colour });
    a.marker.setLatLng([t.lat, t.lon]);
    if (look === a.look) continue; // nothing but the position changed
    a.look = look;
    const alerting = STATUSES[t.status].ring !== null;
    a.marker.setIcon(L.divIcon({ className: "plane", html: planeSvg(t.status, t.track_deg), iconSize: [28, 28] }));
    a.marker.setZIndexOffset(alerting ? 1000 : 0);
    a.marker.unbindTooltip();
    const tip = document.createElement("div");
    tip.append(textElement("b", nameOf(t)), textElement("div", STATUSES[t.status].label));
    if (!alerting) {
      tip.append(textElement("div", `Range error ${rangeError(t)}, altitude ${Math.round(t.alt_m)} m`));
    }
    a.marker.bindTooltip(tip, { permanent: alerting, direction: "right", offset: [14, 0] });
  }
  for (const [icao, a] of aircraft) {
    if (seen.has(icao)) continue;
    a.marker.remove();
    a.trail.remove();
    aircraft.delete(icao);
  }
}

function drawLegend(counts) {
  document.getElementById("legend").replaceChildren(...ORDER.map((status) => {
    const li = document.createElement("li");
    li.innerHTML = planeSvg(status, 0, 22);
    const text = textElement("span", STATUSES[status].label);
    text.append(" ", textElement("small", STATUSES[status].meaning));
    li.append(text, textElement("b", counts[status] ?? 0));
    return li;
  }));
}

function drawTable(tracks) {
  const sorted = [...tracks].sort((a, b) =>
    ORDER.indexOf(a.status) - ORDER.indexOf(b.status) || nameOf(a).localeCompare(nameOf(b)));
  document.getElementById("rows").replaceChildren(...sorted.map((t) => {
    const tr = document.createElement("tr");
    const status = document.createElement("td");
    status.innerHTML = planeSvg(t.status, 0, 18);
    status.append(STATUSES[t.status].label);
    tr.append(textElement("td", nameOf(t), STATUSES[t.status].ring ? "flag" : ""), status,
      textElement("td", rangeError(t), "num"));
    return tr;
  }));
}

// Black Picket's alert types, in plain words.
const ALERT_TEXT = {
  KINEMATIC_JUMP: "Moved too fast",
  RANGE_MISMATCH: "Range doesn't match",
  NO_RANGE_REPLY: "No range reply",
  RECOVERED: "Back to normal",
};
const timeOf = (t) => new Date(t * 1000).toLocaleTimeString();
let alertsDrawn = "";

function drawAlerts(alerts) {
  const key = JSON.stringify(alerts);
  if (key === alertsDrawn) return; // leave the list alone, so scrolling through it isn't interrupted
  alertsDrawn = key;
  const items = alerts.map((a) => {
    const li = document.createElement("li");
    li.append(textElement("time", timeOf(a.t)));
    li.insertAdjacentHTML("beforeend", planeSvg(a.status, 0, 18));
    li.append(textElement("b", nameOf(a)), ` ${ALERT_TEXT[a.type] ?? a.type}`, textElement("small", a.detail));
    return li;
  });
  document.getElementById("alerts").replaceChildren(
    ...(items.length ? items : [textElement("li", "No alerts in this run", "empty")]));
}

// ------------------------------------------------------------------ scenario buttons

const $ = (id) => document.getElementById(id);
let scenarios = {};

async function post(path, body = {}) {
  const response = await fetch(path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!response.ok) say((await response.json()).detail);
}

async function createButtons() {
  const answer = await (await fetch("/api/scenarios")).json();
  scenarios = answer.scenarios;
  $("traffic").textContent = `Traffic: ${answer.traffic}`;
  $("scenarios").replaceChildren(...Object.entries(scenarios).map(([name, description]) => {
    const button = textElement("button", name[0].toUpperCase() + name.slice(1));
    button.type = "button";
    button.title = description;
    button.dataset.scenario = name;
    button.disabled = true; // until we know Black Picket is running
    button.onclick = () => post("/api/replay", { scenario: name, speed: Number($("speed").value) });
    return button;
  }));
}
$("stop").onclick = () => post("/api/stop");

function drawControls(connected, replay) {
  const running = replay.phase === "running";
  for (const button of $("scenarios").children) {
    button.disabled = running || !connected;
    button.setAttribute("aria-pressed", String(running && button.dataset.scenario === replay.scenario));
  }
  $("stop").disabled = !running;
  $("speed").disabled = running;
  $("progress").value = running ? replay.percent : replay.phase === "finished" ? 100 : 0;
}

// ------------------------------------------------------------------ messages

/** Only touch the page when the words change, so screen readers don't repeat themselves. */
function say(text) {
  if ($("message").textContent !== text) $("message").textContent = text;
}

let lastClock = null;
let clockMovedAt = Date.now();
const QUIET_MS = 10000;

function describe(state) {
  const { replay, summary, tracks } = state;
  if (replay.phase === "running") return scenarios[replay.scenario] ?? "Replay running.";
  const quiet = Date.now() - clockMovedAt > QUIET_MS;
  if (tracks.length && !quiet && replay.phase === "idle") return "Receiving traffic.";
  if (replay.phase === "failed") return `The ${replay.scenario} replay failed: ${replay.error}`;
  if (replay.missing_attacks?.length && replay.phase === "finished") {
    return `Finished, but no aircraft was suitable for the ${replay.missing_attacks.join(" and ")} attack, so it was skipped.`;
  }
  if (replay.phase !== "idle") return `The ${replay.scenario} replay has ${replay.phase}. The map shows its last moment.`;
  if (tracks.length) return "No new traffic. The map shows the last moment received.";
  return "Ready. Choose a scenario to start.";
}

// ------------------------------------------------------------------ polling

function show(state) {
  const { connected, replay } = state;
  const tracks = connected ? state.tracks : [];
  drawAircraft(tracks);
  drawTable(tracks);
  drawLegend(connected ? state.summary.status_counts : {});
  drawAlerts(connected ? state.alerts : []);
  drawControls(connected, replay);
  if (!connected) {
    $("clock").textContent = "";
    say("Black Picket is not running. Start it with: python rc.py picket");
    return;
  }
  const clock = state.summary.clock;
  if (clock !== lastClock) {
    lastClock = clock;
    clockMovedAt = Date.now();
  }
  drawStation(state.summary.range_station);
  $("clock").textContent = clock == null ? "" : `Recording time ${new Date(clock * 1000).toLocaleString()}`;
  say(describe(state));
}

async function poll() {
  try {
    if (!$("scenarios").children.length) await createButtons();
    const response = await fetch("/api/state");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    show(await response.json());
  } catch (error) {
    console.error(error);
    say("The dashboard has stopped. Start it with: python rc.py dashboard");
  }
  setTimeout(poll, POLL_MS); // ask again only after this answer, so requests never pile up
}

poll();
