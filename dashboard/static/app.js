// The map page. Once a second it asks the dashboard server for the latest state and redraws.
// It never decides whether an aircraft is suspicious: the status always comes from Black Picket.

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
    text.append(textElement("small", STATUSES[status].meaning));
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

// ------------------------------------------------------------------ polling

function show(state) {
  const message = document.getElementById("message");
  const tracks = state.connected ? state.tracks : [];
  drawAircraft(tracks);
  drawTable(tracks);
  drawLegend(state.connected ? state.summary.status_counts : {});
  if (!state.connected) {
    message.textContent = "Black Picket is not running. Start it with: python rc.py picket";
    return;
  }
  drawStation(state.summary.range_station);
  message.textContent = tracks.length
    ? `Recording time ${new Date(state.summary.clock * 1000).toLocaleString()}`
    : "Waiting for traffic. In another terminal, run: python rc.py replay mixed";
}

async function poll() {
  try {
    const response = await fetch("/api/state");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    show(await response.json());
  } catch (error) {
    console.error(error);
    document.getElementById("message").textContent = "The dashboard has stopped. Start it with: python rc.py dashboard";
  }
  setTimeout(poll, POLL_MS); // ask again only after this answer, so requests never pile up
}

poll();
