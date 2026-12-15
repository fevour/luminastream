// LuminaStream frontend — Oxford Navy & Mint Cream daylight UI.
// Renders AI shelves as responsive card grids, 3D tilt/flip cards, a hero spotlight,
// a combobox vibe search, a similarity drawer, a trailer modal, an AI Brain
// popover with live learning meters, toasts, skeletons, and empty states.
// Passive signals (hover >800ms, flip, trailer_click, mood_select) are logged
// to POST /api/signals and continuously re-rank the shelves.

const els = {
  ambient: document.getElementById("ambient-glow"),
  shelves: document.getElementById("shelves"),
  tabs: document.getElementById("mood-tabs"),
  platformSeg: document.getElementById("platform-seg"),
  brainBtn: document.getElementById("brain-btn"),
  brainPopover: document.getElementById("brain-popover"),
  brainSummary: document.getElementById("brain-summary"),
  brainGenres: document.getElementById("brain-genres"),
  brainMoods: document.getElementById("brain-moods"),
  brainCount: document.getElementById("brain-count"),
  resetMemory: document.getElementById("reset-memory-btn"),
  expandBtn: document.getElementById("expand-btn"),
  growNote: document.getElementById("grow-note"),
  heroEyebrow: document.getElementById("hero-eyebrow"),
  heroTitle: document.getElementById("hero-title"),
  heroMeta: document.getElementById("hero-meta"),
  heroSynopsis: document.getElementById("hero-synopsis"),
  heroInsight: document.getElementById("hero-insight"),
  heroBg: document.getElementById("hero-bg"),
  heroPoster: document.getElementById("hero-poster"),
  heroTrailer: document.getElementById("hero-trailer"),
  heroSimilar: document.getElementById("hero-similar"),
  surpriseBtn: document.getElementById("surprise-btn"),
  vibeInput: document.getElementById("vibe-input"),
  comboList: document.getElementById("combo-list"),
  drawer: document.getElementById("drawer"),
  drawerScrim: document.getElementById("drawer-scrim"),
  drawerTitle: document.getElementById("drawer-title"),
  drawerMeta: document.getElementById("drawer-meta"),
  drawerBody: document.getElementById("drawer-body"),
  drawerClose: document.getElementById("drawer-close"),
  modal: document.getElementById("trailer-modal"),
  modalTitle: document.getElementById("modal-title"),
  modalFrame: document.getElementById("trailer-frame"),
  modalFallback: document.getElementById("modal-fallback"),
  modalFallbackPanel: document.getElementById("modal-fallback-panel"),
  panelLink: document.getElementById("panel-link"),
  modalClose: document.getElementById("modal-close"),
  toastStack: document.getElementById("toast-stack"),
};

const state = {
  mood: "",
  platform: "",
  spotlight: null,
  moods: [],
  catalog: new Map(), // media id -> item (across all loaded shelves)
  comboActive: -1,
  comboOptions: [],
  // Persisted so a full tab refresh also rotates "AI Picked For Your Current Vibe".
  lastVibeLeadId: (() => {
    try {
      const saved = localStorage.getItem("lumina.vibeLeadId");
      return saved ? Number(saved) : null;
    } catch {
      return null;
    }
  })(),
};

const DEFAULT_GLOW = "radial-gradient(760px 480px at 50% 10%, rgba(141, 169, 196, 0.40), transparent 70%)";

// The catalog stores per-title glow hexes from an earlier palette. seed_data.py
// stays untouched, so normalize them (by id) into this palette's navy/pewter set.
const PALETTE_GLOWS = ["#134074", "#13315c", "#8da9c4"];
const GLOW_MAP = {
  "#ff5a5f": "#134074", "#f59e0b": "#13315c", "#2563eb": "#134074", "#10b981": "#8da9c4",
  "#ff8c42": "#134074", "#f4a261": "#13315c", "#b8d8e8": "#8da9c4", "#c9e4ca": "#13315c",
  "#0f172a": "#0b2545", "#2b193d": "#0b2545",
};

function glowColor(item) {
  const raw = String(item?.dominant_glow_color || "").toLowerCase();
  if (PALETTE_GLOWS.includes(raw)) return raw;
  if (GLOW_MAP[raw]) return GLOW_MAP[raw];
  return PALETTE_GLOWS[Number(item?.id || 0) % PALETTE_GLOWS.length];
}
const signalled = new Set(); // dedupe hover/flip per title this session
const hoverTimers = new Map();
let lastToastAt = 0;

// Fresh seed per request -> shelves rotate on every visit; the explicit
// Shuffle button requests another rotation on demand.
function freshSeed() {
  return Math.floor(Math.random() * 1_000_000_000);
}

/* ---------------- Helpers ---------------- */
function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function hexToRgba(hex, alpha) {
  const match = /^#?([0-9a-f]{6})$/i.exec(String(hex || "").trim());
  if (!match) return null;
  const int = parseInt(match[1], 16);
  return `rgba(${(int >> 16) & 255}, ${(int >> 8) & 255}, ${int & 255}, ${alpha})`;
}

function setAmbient(glow) {
  const rgba = hexToRgba(glow, 0.34);
  els.ambient.style.background = rgba
    ? `radial-gradient(760px 480px at 50% 10%, ${rgba}, transparent 70%)`
    : DEFAULT_GLOW;
}

function stars() {
  return "★";
}

function toast(message, icon = "✦") {
  const now = Date.now();
  if (now - lastToastAt < 4500) return; // keep it subtle, never spammy
  lastToastAt = now;
  const node = document.createElement("div");
  node.className = "toast";
  node.innerHTML = `<span class="t-ico" aria-hidden="true">${icon}</span><span>${escapeHtml(message)}</span>`;
  els.toastStack.appendChild(node);
  setTimeout(() => {
    node.classList.add("out");
    setTimeout(() => node.remove(), 320);
  }, 3600);
}

async function getJSON(url) {
  const res = await fetch(url, { headers: { Accept: "application/json" } });
  if (!res.ok) throw new Error(`${url} -> ${res.status}`);
  return res.json();
}

/* ---------------- Signals ---------------- */
function sendSignal(signalType, { mediaId = null, mood = null } = {}) {
  if ((signalType === "hover" || signalType === "flip") && mediaId != null) {
    const key = `${signalType}:${mediaId}`;
    if (signalled.has(key)) return;
    signalled.add(key);
  }
  fetch("/api/signals", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ signal_type: signalType, media_id: mediaId, mood }),
    keepalive: true,
  }).catch(() => {
    /* best-effort: the UI never blocks on signal logging */
  });
}

/* ---------------- Card rendering ---------------- */
function hashString(value) {
  let h = 2166136261;
  for (let i = 0; i < value.length; i++) {
    h ^= value.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

// Deterministic per-title art so titles without a verified poster still get a
// distinctive, on-palette image (navy / prussian / pewter) instead of a blank tile.
const POSTER_SCHEMES = [
  ["#0b2545", "#134074", "#8da9c4"],
  ["#13315c", "#0b2545", "#8da9c4"],
  ["#134074", "#13315c", "#cfe0ee"],
  ["#0b2545", "#13315c", "#8da9c4"],
  ["#13315c", "#134074", "#0b2545"],
];

function wrapPosterTitle(title, maxChars, maxLines) {
  const words = String(title).split(/\s+/).filter(Boolean);
  const lines = [];
  let line = "";
  for (const word of words) {
    const candidate = line ? `${line} ${word}` : word;
    if (candidate.length <= maxChars || !line) line = candidate;
    else {
      lines.push(line);
      line = word;
    }
  }
  if (line) lines.push(line);
  if (lines.length > maxLines) {
    lines.length = maxLines;
    lines[maxLines - 1] = `${lines[maxLines - 1].slice(0, Math.max(1, maxChars - 1))}…`;
  }
  return lines;
}

function generatedPoster(item, landscape = false) {
  const seed = hashString(`${item.title}|${item.id ?? ""}`);
  const [c1, c2, accent] = POSTER_SCHEMES[seed % POSTER_SCHEMES.length];
  const pick = (n) => ((seed >>> (n * 3)) % 1000) / 1000;
  const uid = `gp${item.id ?? seed % 99991}`;
  const title = String(item.title || "");
  const year = item.year ? String(item.year) : "";
  const kind = String(item.media_type || "");
  const genres = (item.genres || []).slice(0, 2).join(" · ");

  const fontSize = landscape
    ? (title.length > 22 ? 30 : 36)
    : (title.length > 26 ? 26 : title.length > 15 ? 34 : 42);
  const maxChars = Math.floor(332 / (fontSize * 0.56));
  const lines = wrapPosterTitle(title, maxChars, landscape ? 2 : 3);
  const lineHeight = fontSize * 1.12;
  const startY = landscape ? (lines.length > 1 ? 250 : 274) : 352;

  const ringCx = 100 + pick(1) * 200;
  const ringCy = landscape ? 300 : 185;
  const ringR = 105 + pick(2) * 65;
  const discCx = 60 + pick(3) * 280;
  const discCy = landscape ? 320 : 455;
  const discR = 110 + pick(4) * 70;
  const beamY = landscape ? 215 : 300;
  const beamSlope = 40 + pick(5) * 50;

  const sprockets = landscape
    ? ""
    : `<g fill="${accent}" fill-opacity="0.26">${Array.from(
        { length: 11 },
        (_, i) => `<rect x="16" y="${46 + i * 48}" width="10" height="22" rx="3"/>`,
      ).join("")}</g>`;

  const textLines = lines
    .map(
      (line, i) =>
        `<text x="34" y="${Math.round(startY + i * lineHeight)}" font-family="Plus Jakarta Sans, Segoe UI, sans-serif" font-weight="800" font-size="${fontSize}" fill="#eef4ed" letter-spacing="-0.6">${escapeHtml(line)}</text>`,
    )
    .join("");

  const metaY = Math.round(startY + (lines.length - 1) * lineHeight + fontSize * 0.62 + 22);
  const meta = [year, kind].filter(Boolean).join(" · ");

  return `<svg viewBox="0 0 400 600" preserveAspectRatio="xMidYMid slice" role="img" aria-label="${escapeHtml(title)}">
    <defs>
      <linearGradient id="${uid}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="${c1}"/><stop offset="1" stop-color="${c2}"/>
      </linearGradient>
      <radialGradient id="${uid}h" cx="74%" cy="16%" r="78%">
        <stop offset="0" stop-color="${accent}" stop-opacity="0.46"/>
        <stop offset="1" stop-color="${accent}" stop-opacity="0"/>
      </radialGradient>
    </defs>
    <rect width="400" height="600" fill="url(#${uid})"/>
    <rect width="400" height="600" fill="url(#${uid}h)"/>
    <circle cx="${Math.round(ringCx)}" cy="${Math.round(ringCy)}" r="${Math.round(ringR)}" fill="none" stroke="${accent}" stroke-opacity="0.38" stroke-width="2"/>
    <circle cx="${Math.round(discCx)}" cy="${Math.round(discCy)}" r="${Math.round(discR)}" fill="${accent}" fill-opacity="0.13"/>
    <polygon points="0,${Math.round(beamY)},400,${Math.round(beamY - beamSlope)},400,${Math.round(beamY - beamSlope + 44)},0,${Math.round(beamY + 44)}" fill="${accent}" fill-opacity="0.11"/>
    ${sprockets}
    <text x="34" y="52" font-family="Plus Jakarta Sans, Segoe UI, sans-serif" font-weight="800" font-size="12" letter-spacing="4" fill="${accent}" fill-opacity="0.9">LUMINA</text>
    ${textLines}
    ${meta ? `<text x="34" y="${metaY}" font-family="Inter, Segoe UI, sans-serif" font-weight="700" font-size="15" letter-spacing="1.5" fill="${accent}">${escapeHtml(meta.toUpperCase())}</text>` : ""}
    ${genres ? `<text x="34" y="${metaY + 22}" font-family="Inter, Segoe UI, sans-serif" font-weight="500" font-size="13" fill="#eef4ed" fill-opacity="0.72">${escapeHtml(genres)}</text>` : ""}
  </svg>`;
}

function geoFallback(item, landscape = false) {
  return `<div class="geo-fallback" aria-hidden="true">${generatedPoster(item, landscape)}</div>`;
}

function posterHTML(item) {
  const img = item.poster_url
    ? `<img class="poster-img" src="${escapeHtml(item.poster_url)}" alt="" loading="lazy" onerror="this.classList.add('img-failed')">`
    : "";
  return `${geoFallback(item)}${img}`;
}

function backdropHTML(item) {
  const src = item.iconic_backdrop_url || item.poster_url;
  const img = src
    ? `<img class="backdrop-img" src="${escapeHtml(src)}" alt="" loading="lazy" onerror="this.classList.add('img-failed')">`
    : "";
  return `${geoFallback(item, true)}${img}`;
}

function cardHTML(item) {
  const platform = (item.platforms && item.platforms[0]) || "Streaming";
  const match = item.match_percent ?? "—";
  return `
  <article class="card-scene" tabindex="0" role="button" aria-label="${escapeHtml(item.title)} — press to flip and see trailer options"
           data-media-id="${escapeHtml(item.id)}" data-glow="${escapeHtml(glowColor(item))}">
    <div class="card-tilt">
      <div class="card-inner">
        <div class="card-face card-front">
          <div class="poster-wrap">
            ${posterHTML(item)}
            <span class="badge-platform">${escapeHtml(platform)}</span>
            <span class="badge-match">✦ ${escapeHtml(match)}%</span>
          </div>
          <div class="front-meta">
            <h3 class="front-title">${escapeHtml(item.title)}</h3>
            <p class="front-sub">${escapeHtml(item.year ?? "")} · ${escapeHtml(item.media_type)}
              <span class="front-rating"><span class="star" aria-hidden="true">${stars()}</span> ${escapeHtml(item.rating)}</span></p>
          </div>
        </div>
        <div class="card-face card-back">
          <div class="back-media">${backdropHTML(item)}</div>
          <div class="back-actions">
            <button type="button" class="back-btn trailer-btn" data-trailer-url="${escapeHtml(item.trailer_url || "")}"
                    data-trailer-title="${escapeHtml(item.title)}">▶ Watch Trailer</button>
            <button type="button" class="back-btn similar-btn" data-similar-id="${escapeHtml(item.id)}">More Like This</button>
          </div>
          <p class="back-synopsis">${escapeHtml(item.about || item.synopsis)}</p>
          <p class="ai-badge"><strong>AI Insight</strong> — ${escapeHtml(item.ai_insight || "Ranked by your taste vector.")}</p>
        </div>
      </div>
    </div>
  </article>`;
}

function carouselHTML(shelf) {
  const items = shelf.items || [];
  if (!items.length) return "";
  return `
  <section class="shelf" aria-label="${escapeHtml(shelf.title)}">
    <div class="shelf-head">
      <div>
        <h2>${escapeHtml(shelf.title)}</h2>
        <p class="shelf-subtitle">${escapeHtml(shelf.subtitle || "")}</p>
      </div>
      <span class="shelf-count">${items.length} picks</span>
    </div>
    <div class="shelf-row" role="list">${items.map(cardHTML).join("")}</div>
  </section>`;
}

function cacheItems(items) {
  items.forEach((item) => {
    if (item && item.id != null) state.catalog.set(Number(item.id), item);
  });
}

function skeletonHTML() {
  const row = Array.from({ length: 6 }, () => `<div class="sk-card"></div>`).join("");
  const skeletonShelf = `
    <section class="shelf" aria-hidden="true">
      <div class="sk-line" style="width:220px;height:20px"></div>
      <div class="sk-line short"></div>
      <div class="sk-row">${row}</div>
    </section>`;
  return `<div class="sk-hero"></div>${skeletonShelf.repeat(2)}`;
}

function stateCard({ icon, title, text, actionLabel }) {
  return `<div class="state-card">
      <span class="state-icon" aria-hidden="true">${icon}</span>
      <h3>${escapeHtml(title)}</h3>
      <p>${escapeHtml(text)}</p>
      ${actionLabel ? `<button type="button" class="btn btn-primary" data-state-action>${escapeHtml(actionLabel)}</button>` : ""}
    </div>`;
}

function showNoMatches(query) {
  els.shelves.innerHTML = stateCard({
    icon: "?",
    title: `No matches for “${query}”`,
    text: "Try a vibe like “mind-bending” or “pure motivation”, or a title such as “Inception”.",
    actionLabel: "Reset Filters",
  });
  els.shelves.scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ---------------- Hero spotlight ---------------- */
function setSpotlight(item) {
  if (!item) return;
  state.spotlight = item;
  const glow = hexToRgba(glowColor(item), 0.5);
  const scrim = document.querySelector(".hero-scrim");
  if (glow) scrim.style.setProperty("--hero-glow", glow);

  const bg = item.iconic_backdrop_url || item.poster_url;
  els.heroBg.style.backgroundImage = bg ? `url("${bg.replaceAll('"', "%22")}")` : "none";

  els.heroTitle.textContent = item.title;
  els.heroEyebrow.textContent = "✦ Top AI pick for your current vibe";

  const platform = (item.platforms || [])[0] || "Streaming";
  els.heroMeta.innerHTML = [
    `<span class="chip">${escapeHtml(item.year ?? "")}</span>`,
    `<span class="chip">${escapeHtml(item.media_type)}</span>`,
    `<span class="chip">${escapeHtml(platform)}</span>`,
    `<span class="chip chip-rating"><span class="star" aria-hidden="true">★</span> ${escapeHtml(item.rating)}</span>`,
    `<span class="chip chip-match">✦ ${escapeHtml(item.match_percent ?? "—")}% match</span>`,
  ].join("");

  els.heroSynopsis.textContent = item.about || item.synopsis || "";
  els.heroInsight.textContent = item.ai_insight ? `AI Insight — ${item.ai_insight}` : "";
  els.heroInsight.hidden = !item.ai_insight;

  const posterImg = item.poster_url
    ? `<img src="${escapeHtml(item.poster_url)}" alt="" onerror="this.classList.add('img-failed')">`
    : "";
  els.heroPoster.innerHTML = `${geoFallback(item)}${posterImg}`;

  setAmbient(glowColor(item));
}

/* ---------------- Data loading ---------------- */
async function loadMoods() {
  try {
    const data = await getJSON("/api/moods");
    state.moods = data.moods || [];
  } catch {
    state.moods = [];
  }
}

function syncTabs() {
  els.tabs.querySelectorAll(".tab").forEach((tab) => {
    tab.setAttribute("aria-pressed", String((tab.dataset.mood || "") === state.mood));
  });
}

function syncPlatform() {
  els.platformSeg.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.setAttribute("aria-pressed", String((btn.dataset.platform || "") === state.platform));
  });
}

async function loadShelves() {
  els.shelves.innerHTML = skeletonHTML();
  els.heroTitle.textContent = "Finding your next watch…";
  try {
    const params = new URLSearchParams({ seed: String(freshSeed()) });
    // Always rotate the "AI Picked For Your Current Vibe" lead: tell the server
    // which title led last time so the next refresh shows a different one.
    if (state.lastVibeLeadId != null) params.set("avoid", String(state.lastVibeLeadId));
    const data = await getJSON(`/api/shelves?${params.toString()}`);
    const shelves = (data.shelves || []).filter((s) => (s.items || []).length);
    shelves.forEach((s) => cacheItems(s.items));
    els.shelves.innerHTML = shelves.map(carouselHTML).join("");
    const spotlightShelf = shelves.find((s) => s.key === "ai_vibe") || shelves[0];
    if (spotlightShelf) {
      const lead = spotlightShelf.items[0];
      if (lead && lead.id != null) {
        state.lastVibeLeadId = Number(lead.id);
        try {
          localStorage.setItem("lumina.vibeLeadId", String(lead.id));
        } catch {
          /* storage unavailable: rotation still works within the session */
        }
      }
      setSpotlight(lead);
    }
    notifyProfileDirty();
  } catch (err) {
    els.shelves.innerHTML = stateCard({
      icon: "!",
      title: "Couldn't load your shelves",
      text: "Is the backend running? Try again in a moment.",
      actionLabel: "Retry",
    });
    els.heroTitle.textContent = "LuminaStream";
  }
}

async function loadDiscover() {
  if (!state.mood && !state.platform) return loadShelves();

  const params = new URLSearchParams();
  if (state.mood) params.set("mood", state.mood);
  if (state.platform) {
    params.set("platform", state.platform);
    params.set("strict", "1"); // exact platform matching -> honest empty state
  }
  params.set("seed", String(freshSeed()));

  els.shelves.innerHTML = skeletonHTML();
  try {
    const data = await getJSON(`/api/discover?${params.toString()}`);
    const results = data.results || [];
    cacheItems(results);

    if (!results.length) {
      els.shelves.innerHTML = stateCard({
        icon: "?",
        title: "No matches for this combo",
        text: "That mood + platform pairing has no titles right now. Try another combo.",
        actionLabel: "Reset Filters",
      });
      return;
    }

    const labelParts = [];
    if (state.mood) labelParts.push(state.mood.replaceAll("-", " "));
    if (state.platform) labelParts.push(`on ${state.platform}`);
    els.shelves.innerHTML = carouselHTML({
      title: `Discover: ${labelParts.join(" · ")}`,
      subtitle: `${results.length} title${results.length === 1 ? "" : "s"}`,
      items: results,
    });
    setSpotlight(results[0]);
  } catch {
    els.shelves.innerHTML = stateCard({
      icon: "!",
      title: "Discovery hit a snag",
      text: "The AI curator couldn't reach the catalog. Please retry.",
      actionLabel: "Retry",
    });
  }
}

function refresh() {
  if (state.mood || state.platform) return loadDiscover();
  return loadShelves();
}

/* ---------------- Carousel scrolling ---------------- */
els.shelves.addEventListener("click", (event) => {
  const stateAction = event.target.closest("[data-state-action]");
  if (stateAction) {
    resetFilters();
    return;
  }

  const trailerBtn = event.target.closest(".trailer-btn");
  if (trailerBtn) {
    event.stopPropagation();
    const card = trailerBtn.closest(".card-scene");
    const mediaId = Number(card?.dataset.mediaId) || null;
    sendSignal("trailer_click", { mediaId });
    if (mediaId) signalToast("AI noted your trailer pick — shelves will adapt.");
    openTrailer(trailerBtn.dataset.trailerUrl, trailerBtn.dataset.trailerTitle || "Trailer");
    return;
  }

  const similarBtn = event.target.closest(".similar-btn");
  if (similarBtn) {
    event.stopPropagation();
    openDrawer(Number(similarBtn.dataset.similarId));
    return;
  }

  const card = event.target.closest(".card-scene");
  if (card) toggleFlip(card);
});

els.shelves.addEventListener("keydown", (event) => {
  const card = event.target.closest?.(".card-scene");
  if (!card) return;
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    toggleFlip(card);
  }
});

/* ---------------- 3D tilt + hover signals ---------------- */
els.shelves.addEventListener("pointermove", (event) => {
  if (event.pointerType === "touch") return;
  const card = event.target.closest(".card-scene");
  if (!card) return;
  const tilt = card.querySelector(".card-tilt");
  const rect = card.getBoundingClientRect();
  const dx = (event.clientX - rect.left) / rect.width - 0.5;
  const dy = (event.clientY - rect.top) / rect.height - 0.5;
  tilt.style.setProperty("--ry", `${(dx * 10).toFixed(2)}deg`);
  tilt.style.setProperty("--rx", `${(-dy * 10).toFixed(2)}deg`);
});

els.shelves.addEventListener("pointerleave", () => setAmbient(""), { passive: true });

els.shelves.addEventListener("pointerover", (event) => {
  const card = event.target.closest(".card-scene");
  if (!card) return;
  setAmbient(card.dataset.glow);
  startHoverTimers(card);
});

els.shelves.addEventListener("pointerout", (event) => {
  const card = event.target.closest(".card-scene");
  if (!card || card.contains(event.relatedTarget)) return;
  stopHoverTimers(card);
  const tilt = card.querySelector(".card-tilt");
  tilt.style.setProperty("--ry", "0deg");
  tilt.style.setProperty("--rx", "0deg");
});

els.shelves.addEventListener("focusin", (event) => {
  const card = event.target.closest(".card-scene");
  if (card) setAmbient(card.dataset.glow);
});

function startHoverTimers(card) {
  const mediaId = Number(card.dataset.mediaId);
  if (!mediaId || hoverTimers.has(mediaId)) return;
  const hover = setTimeout(() => sendSignal("hover", { mediaId }), 800);
  const flip = setTimeout(() => sendSignal("flip", { mediaId }), 1600);
  hoverTimers.set(mediaId, { hover, flip });
}

function stopHoverTimers(card) {
  const timers = hoverTimers.get(Number(card.dataset.mediaId));
  if (!timers) return;
  clearTimeout(timers.hover);
  clearTimeout(timers.flip);
  hoverTimers.delete(Number(card.dataset.mediaId));
}

function toggleFlip(card) {
  card.classList.toggle("flipped");
  if (card.classList.contains("flipped")) {
    sendSignal("flip", { mediaId: Number(card.dataset.mediaId) });
    if (Math.random() < 0.34) signalToast("Logging what catches your eye…");
  }
}

function signalToast(message) {
  toast(message);
}

/* ---------------- Trailer modal ---------------- */
function youtubeId(url) {
  const match = /(?:youtube\.com\/(?:watch\?v=|embed\/|shorts\/)|youtu\.be\/)([\w-]{11})/.exec(url || "");
  return match ? match[1] : null;
}

function openTrailer(url, title) {
  if (!url) {
    toast("No trailer link available for this title yet.", "!");
    return;
  }
  const id = youtubeId(url);
  els.modalTitle.textContent = `${title} — Trailer`;
  els.modalFallback.href = url;
  els.modalFrame.title = `${title} trailer`;

  if (id) {
    els.modalFrame.hidden = false;
    els.modalFallbackPanel.hidden = true;
    els.modalFrame.src = `https://www.youtube.com/embed/${id}?autoplay=1&rel=0`;
  } else {
    // Seed data uses YouTube search links when no verified video ID exists,
    // and search results can't be embedded — show the clean fallback panel.
    els.modalFrame.removeAttribute("src");
    els.modalFrame.hidden = true;
    els.panelLink.href = url;
    els.modalFallbackPanel.hidden = false;
  }
  els.modal.hidden = false;
  els.modalClose.focus();
}

function closeTrailer() {
  els.modalFrame.removeAttribute("src");
  els.modal.hidden = true;
}

els.modalClose.addEventListener("click", closeTrailer);
els.modal.querySelector("[data-close-modal]").addEventListener("click", closeTrailer);
els.modalFallback.addEventListener("click", () => {
  if (state.spotlight) sendSignal("trailer_click", { mediaId: state.spotlight.id });
});

/* ---------------- Similarity drawer ---------------- */
let drawerOpener = null;

async function openDrawer(mediaId) {
  if (!mediaId) return;
  drawerOpener = document.activeElement;
  els.drawerScrim.hidden = false;
  requestAnimationFrame(() => els.drawerScrim.classList.add("show"));
  els.drawer.classList.add("open");
  els.drawer.setAttribute("aria-hidden", "false");
  els.drawerTitle.textContent = "Loading…";
  els.drawerMeta.textContent = "";
  els.drawerBody.innerHTML = `<div class="sk-line" style="height:120px;border-radius:12px"></div>
    <div class="sk-line"></div><div class="sk-line short"></div>`;

  try {
    const item = await getJSON(`/api/media/${mediaId}`);
    renderDrawer(item);
    els.drawerClose.focus();
  } catch {
    els.drawerTitle.textContent = "Couldn't load this title";
    els.drawerMeta.textContent = "";
    els.drawerBody.innerHTML = `<p class="drawer-synopsis">Please retry — the catalog request failed.</p>`;
  }
}

function renderDrawer(item) {
  els.drawerTitle.textContent = item.title;
  const platform = (item.platforms || [])[0] || "Streaming";
  els.drawerMeta.textContent = `${item.year ?? ""} · ${item.media_type} · ${platform}`;

  const bg = item.iconic_backdrop_url || item.poster_url;
  const heroImg = bg
    ? `<img src="${escapeHtml(bg)}" alt="" onerror="this.classList.add('img-failed')">`
    : "";

  const chips = [
    `<span class="chip chip-match">✦ ${escapeHtml(item.match_percent ?? "—")}% match</span>`,
    `<span class="chip chip-rating"><span class="star" aria-hidden="true">★</span> ${escapeHtml(item.rating)}</span>`,
    ...(item.genres || []).map((g) => `<span class="chip">${escapeHtml(g)}</span>`),
    ...(item.platforms || []).map((p) => `<span class="chip">${escapeHtml(p)}</span>`),
  ].join("");

  const similar = (item.similar || []).map((s) => {
    const thumb = s.poster_url
      ? `<img src="${escapeHtml(s.poster_url)}" alt="" loading="lazy" onerror="this.classList.add('img-failed')">`
      : "";
    return `<button type="button" class="similar-item" data-similar-open="${escapeHtml(s.id)}">
        <span class="similar-thumb">${geoFallback(s)}${thumb}</span>
        <span class="similar-info">
          <strong>${escapeHtml(s.title)}</strong>
          <span>${escapeHtml(s.year ?? "")} · ${escapeHtml(s.media_type)}</span>
        </span>
        <span class="similar-match">${escapeHtml(s.match_percent ?? "—")}%</span>
      </button>`;
  }).join("");

  const about = item.about || item.synopsis || "";
  els.drawerBody.innerHTML = `
    <div class="drawer-hero">${geoFallback(item, true)}${heroImg}</div>
    <div class="drawer-chips">${chips}</div>
    <h4 class="drawer-section-title">About</h4>
    <p class="drawer-about">${escapeHtml(about)}</p>
    ${item.ai_insight ? `<p class="drawer-insight"><strong>AI Insight</strong>${escapeHtml(item.ai_insight)}</p>` : ""}
    <div class="drawer-actions">
      <button type="button" class="btn btn-primary" id="drawer-trailer">▶ Watch Trailer</button>
    </div>
    <h4 class="drawer-section-title">More Like This · cosine similarity</h4>
    <div class="similar-list">${similar || `<p class="drawer-synopsis">No similar titles found.</p>`}</div>`;

  const trailerBtn = document.getElementById("drawer-trailer");
  if (trailerBtn) {
    trailerBtn.addEventListener("click", () => {
      sendSignal("trailer_click", { mediaId: item.id });
      openTrailer(item.trailer_url, item.title);
    });
  }
  els.drawerBody.querySelectorAll("[data-similar-open]").forEach((btn) => {
    btn.addEventListener("click", () => openDrawer(Number(btn.dataset.similarOpen)));
  });
}

function closeDrawer() {
  els.drawer.classList.remove("open");
  els.drawer.setAttribute("aria-hidden", "true");
  els.drawerScrim.classList.remove("show");
  setTimeout(() => { els.drawerScrim.hidden = true; }, 300);
  if (drawerOpener && typeof drawerOpener.focus === "function") drawerOpener.focus();
}

els.drawerClose.addEventListener("click", closeDrawer);
els.drawerScrim.addEventListener("click", closeDrawer);

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (!els.modal.hidden) closeTrailer();
  else if (els.drawer.classList.contains("open")) closeDrawer();
  else if (!els.brainPopover.hidden) toggleBrain(false);
});

/* ---------------- AI Brain popover ---------------- */
function toggleBrain(force) {
  const open = typeof force === "boolean" ? force : els.brainPopover.hidden;
  els.brainPopover.hidden = !open;
  els.brainBtn.setAttribute("aria-expanded", String(open));
  if (open) loadProfile();
}

els.brainBtn.addEventListener("click", (event) => {
  event.stopPropagation();
  toggleBrain();
});

document.addEventListener("click", (event) => {
  if (els.brainPopover.hidden) return;
  if (els.brainPopover.contains(event.target) || els.brainBtn.contains(event.target)) return;
  toggleBrain(false);
});

function metersHTML(rows, emptyText) {
  if (!rows || !rows.length) return `<p class="pop-sub">${escapeHtml(emptyText)}</p>`;
  return rows.map((row) => `
    <div class="meter-row">
      <span class="meter-label">${escapeHtml(String(row.name).replaceAll("-", " "))}</span>
      <span class="meter-val">${escapeHtml(row.score)}</span>
      <span class="meter"><span style="width:${Math.max(4, Math.min(100, Number(row.percent) || 0))}%"></span></span>
    </div>`).join("");
}

async function loadProfile() {
  try {
    const data = await getJSON("/api/profile");
    els.brainCount.textContent = `${data.signal_count} signal${data.signal_count === 1 ? "" : "s"} · ${data.active_catalog} titles`;
    els.brainSummary.textContent = data.signal_count
      ? `Learned weight ${data.learned_weight} from passive interactions.`
      : "No signals yet — hover, flip, and open trailers to teach the AI.";
    els.brainGenres.innerHTML = metersHTML(data.top_genres, "No genre signals yet.");
    els.brainMoods.innerHTML = metersHTML(data.top_moods, "No mood signals yet.");
  } catch {
    els.brainSummary.textContent = "Couldn't load your AI profile right now.";
  }
}

function notifyProfileDirty() {
  if (!els.brainPopover.hidden) loadProfile();
}

els.resetMemory.addEventListener("click", async () => {
  try {
    await fetch("/api/signals", { method: "DELETE" });
    signalled.clear();
    lastToastAt = 0;
    toast("AI memory reset — learning from a clean slate.", "↺");
    loadProfile();
    refresh();
  } catch {
    toast("Couldn't reset AI memory. Please retry.", "!");
  }
});

/* ---------------- Combobox / autosuggest ---------------- */
function comboItems(query) {
  const q = query.trim().toLowerCase();
  const moods = state.moods
    .filter((m) => !q || `${m.label} ${m.key}`.toLowerCase().includes(q))
    .slice(0, 6)
    .map((m) => ({ kind: "mood", value: m.key, label: m.label, meta: "mood" }));
  const titles = [...state.catalog.values()]
    .filter((item) => q && String(item.title).toLowerCase().includes(q))
    .sort((a, b) => Number(b.match_percent || 0) - Number(a.match_percent || 0))
    .slice(0, 6)
    .map((item) => ({ kind: "title", value: String(item.id), label: item.title, meta: `${item.match_percent ?? "—"}%` }));
  return [...moods, ...titles];
}

function renderCombo(query) {
  const items = comboItems(query);
  state.comboOptions = items;
  state.comboActive = -1;
  els.vibeInput.setAttribute("aria-expanded", "true");

  if (!items.length) {
    els.comboList.innerHTML = `<p class="combo-group-label">No suggestions — try “motivation” or “romantic”</p>`;
    els.comboList.hidden = false;
    return;
  }

  const groups = { mood: "Moods", title: "Titles" };
  let html = "";
  for (const kind of ["mood", "title"]) {
    const group = items.filter((i) => i.kind === kind);
    if (!group.length) continue;
    html += `<p class="combo-group-label">${groups[kind]}</p>`;
    group.forEach((item) => {
      const index = items.indexOf(item);
      html += `<button type="button" class="combo-option" role="option" id="combo-opt-${index}"
        aria-selected="false" data-index="${index}" data-kind="${item.kind}" data-value="${escapeHtml(item.value)}">
        <span>${escapeHtml(item.label)}</span><span class="opt-meta">${escapeHtml(item.meta)}</span>
      </button>`;
    });
  }
  els.comboList.innerHTML = html;
  els.comboList.hidden = false;
}

function closeCombo() {
  els.comboList.hidden = true;
  els.vibeInput.setAttribute("aria-expanded", "false");
  els.vibeInput.removeAttribute("aria-activedescendant");
  state.comboActive = -1;
}

function highlightCombo(index) {
  const options = [...els.comboList.querySelectorAll(".combo-option")];
  options.forEach((opt) => opt.setAttribute("aria-selected", "false"));
  const target = options[index];
  if (!target) {
    els.vibeInput.removeAttribute("aria-activedescendant");
    return;
  }
  target.setAttribute("aria-selected", "true");
  els.vibeInput.setAttribute("aria-activedescendant", target.id);
  target.scrollIntoView({ block: "nearest" });
}

function chooseCombo(item) {
  if (!item) return;
  closeCombo();
  if (item.kind === "mood") {
    els.vibeInput.value = "";
    applyMood(item.value);
  } else {
    els.vibeInput.value = "";
    openDrawer(Number(item.value));
  }
}

els.vibeInput.addEventListener("focus", () => renderCombo(els.vibeInput.value));
els.vibeInput.addEventListener("input", () => renderCombo(els.vibeInput.value));

els.vibeInput.addEventListener("keydown", (event) => {
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    if (els.comboList.hidden) renderCombo(els.vibeInput.value);
    const count = state.comboOptions.length;
    if (!count) return;
    const step = event.key === "ArrowDown" ? 1 : -1;
    state.comboActive = (state.comboActive + step + count) % count;
    highlightCombo(state.comboActive);
  } else if (event.key === "Enter") {
    const pick = state.comboOptions[state.comboActive] || state.comboOptions[0];
    if (pick) {
      event.preventDefault();
      chooseCombo(pick);
    } else {
      const query = els.vibeInput.value.trim();
      if (query) {
        event.preventDefault();
        closeCombo();
        showNoMatches(query);
      }
    }
  } else if (event.key === "Escape") {
    closeCombo();
    els.vibeInput.blur();
  }
});

els.comboList.addEventListener("mousedown", (event) => {
  event.preventDefault(); // keep input focus while clicking suggestions
  const option = event.target.closest(".combo-option");
  if (!option) return;
  chooseCombo(state.comboOptions[Number(option.dataset.index)]);
});

document.addEventListener("click", (event) => {
  if (els.comboList.hidden) return;
  if (els.comboList.contains(event.target) || event.target === els.vibeInput || event.target.closest(".combo-field")) return;
  closeCombo();
});

/* ---------------- Mood tabs & platform segmented ---------------- */
function applyMood(moodKey, { log = true } = {}) {
  state.mood = moodKey || "";
  syncTabs();
  if (state.mood && log) {
    sendSignal("mood_select", { mood: state.mood });
    toast(`AI adapted to “${state.mood.replaceAll("-", " ")}”.`, "✦");
  }
  refresh();
}

els.tabs.addEventListener("click", (event) => {
  const tab = event.target.closest(".tab");
  if (!tab) return;
  applyMood(tab.dataset.mood || "");
  document.getElementById("shelves").scrollIntoView({ behavior: "smooth", block: "start" });
});

function applyPlatform(platform) {
  state.platform = platform || "";
  syncPlatform();
  refresh();
}

els.platformSeg.addEventListener("click", (event) => {
  const btn = event.target.closest(".seg-btn");
  if (!btn) return;
  applyPlatform(btn.dataset.platform || "");
});

function resetFilters() {
  state.mood = "";
  state.platform = "";
  state.comboActive = -1;
  els.vibeInput.value = "";
  closeCombo();
  syncTabs();
  syncPlatform();
  loadShelves();
}

/* ---------------- Hero actions ---------------- */
els.heroTrailer.addEventListener("click", () => {
  const item = state.spotlight;
  if (!item) return;
  sendSignal("trailer_click", { mediaId: item.id });
  toast("AI noted your trailer pick — shelves will adapt.", "✦");
  openTrailer(item.trailer_url, item.title);
});

els.heroSimilar.addEventListener("click", () => {
  if (state.spotlight) openDrawer(state.spotlight.id);
});

els.surpriseBtn.addEventListener("click", async () => {
  els.surpriseBtn.disabled = true;
  try {
    const data = await getJSON("/api/discover?limit=100");
    const results = data.results || [];
    if (!results.length) {
      toast("Nothing to surprise you with yet.", "!");
      return;
    }
    const pick = results[Math.floor(Math.random() * results.length)];
    toast(`Surprise pick: ${pick.title}`, "✦");
    await openDrawer(pick.id);
  } catch {
    toast("Couldn't reach the AI curator. Please retry.", "!");
  } finally {
    els.surpriseBtn.disabled = false;
  }
});

/* ---------------- Shuffle shelves ---------------- */
document.getElementById("shuffle-btn")?.addEventListener("click", () => {
  lastToastAt = 0;
  refresh();
  toast("Shuffled — fresh rotation in every shelf.", "↻");
  els.shelves.scrollIntoView({ behavior: "smooth", block: "start" });
});

/* ---------------- Gemini catalog expansion ---------------- */
async function loadHealth() {
  try {
    const res = await fetch("/api/health");
    if (!res.ok) return;
    const data = await res.json();
    if (els.expandBtn && els.growNote) {
      els.expandBtn.hidden = !data.gemini_enabled;
      els.growNote.textContent = data.gemini_enabled
        ? "Let Gemini suggest new titles that aren't in the catalog yet."
        : "Add GEMINI_API_KEY to .env to let Gemini grow the catalog.";
    }
  } catch {
    /* health is best-effort */
  }
}

els.expandBtn?.addEventListener("click", async () => {
  const btn = els.expandBtn;
  if (!btn || btn.disabled) return;
  const label = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Asking Gemini…";
  els.growNote.textContent = "Gemini is curating new titles…";
  try {
    const res = await fetch("/api/catalog/expand?count=12", { method: "POST" });
    const data = await res.json();
    lastToastAt = 0;
    if (data.status === "ok" && data.added?.length) {
      const names = data.added;
      toast(`Catalog grew by ${names.length} title${names.length === 1 ? "" : "s"} — fresh picks incoming.`, "✦");
      els.growNote.textContent = `Added: ${names.slice(0, 4).join(", ")}${names.length > 4 ? "…" : ""}`;
      await loadShelves();
      loadProfile();
    } else {
      els.growNote.textContent = data.reason || "Gemini couldn't expand the catalog right now.";
      toast(data.reason || "Catalog expansion unavailable.", "!");
    }
  } catch {
    els.growNote.textContent = "Couldn't reach the catalog expansion service.";
    toast("Couldn't reach the catalog expansion service.", "!");
  } finally {
    btn.disabled = false;
    btn.textContent = label;
  }
});

/* ---------------- Boot ---------------- */
async function boot() {
  loadHealth();
  await loadMoods();
  syncTabs();
  syncPlatform();
  loadShelves();
}

boot();
