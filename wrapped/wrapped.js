// Instagram Wrapped: turns summary.json (from src/ig_wrapped_fetch.py) into 9:16 story cards.
// Plain JS, no dependencies. Everything runs locally in the browser.
"use strict";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const n = (v) => (typeof v === "number" ? v : Number(v) || 0);
const fmt = (v) => (n(v) >= 10000 ? new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(n(v)) : Math.round(n(v)).toLocaleString("en"));
const monthName = (ym) => { const [y, m] = String(ym).split("-").map(Number); return new Date(y, m - 1).toLocaleString("en", { month: "long" }); };
const hourName = (h) => (h == null ? "" : `${((+h + 11) % 12) + 1} ${+h < 12 ? "AM" : "PM"}`);
const mask = (u) => (u.length <= 2 ? u[0] + "*" : u[0] + "*".repeat(Math.min(u.length - 2, 5)) + u.slice(-1));
const plural = (v, word) => `${fmt(v)} ${word}${n(v) === 1 ? "" : "s"}`;

const clip = (s, k) => { s = String(s ?? ""); return esc(s.length > k ? s.slice(0, k - 1).trimEnd() + "…" : s); };
const formatPlural = (k) => (k === "Other" ? k : `${k}s`);
// Days covered by the summary: the whole year, or up to the day it was generated.
const daysIn = (s) => {
  const y = n(s.year), start = Date.UTC(y, 0, 1), end = Date.UTC(y + 1, 0, 1);
  const gen = s.generated_at ? Date.parse(s.generated_at) : end;
  return Math.max(1, (Math.min(gen || end, end) - start) / 864e5);
};

let cards = [], idx = 0;

const imageOf = (url) => (/^data:image\/(png|jpeg|webp|gif);base64,/.test(url || "") ? esc(url) : "");
// "every X": the biggest unit that fits, plus the next one down (e.g. "1 minute 14 seconds").
const UNITS = [["year", 31536000], ["month", 2592000], ["day", 86400], ["hour", 3600], ["minute", 60], ["second", 1]];
const howOften = (minutes) => {
  const secs = Math.max(1, Math.round(minutes * 60));
  const i = UNITS.findIndex(([, size]) => secs >= size);
  const [unit, size] = UNITS[i], whole = Math.floor(secs / size);
  const words = (v, u) => `${v.toLocaleString("en")} ${u}${v === 1 ? "" : "s"}`;
  const next = UNITS[i + 1], rest = next ? Math.floor((secs - whole * size) / next[1]) : 0;
  return words(whole, unit) + (rest ? ` ${words(rest, next[0])}` : "");
};

let avatar = "";  // data: URL of the picked profile picture, kept in memory only

function buildCards(s, opts) {
  const pic = imageOf(opts.avatar);
  const t = s.totals || {}, user = esc(s.account || "you"), year = esc(s.year);
  const foot = `<div class="foot"><span>@${user}</span><span class="mark"></span><span>${year} WRAPPED</span></div>`;
  const card = (cls, body, withFoot = true) => `<article class="card ${cls}">${body}${withFoot ? foot : ""}</article>`;
  const formats = Object.entries(s.by_format || {}).sort((a, b) => b[1].avg_interactions - a[1].avg_interactions);
  const out = [];

  // 1. Intro: the word bar and the big red year
  out.push(card("paper intro", `
    <p class="pill" style="margin-top:-2cqh">@${user}</p>
    <div class="stack">${pic ? `<img class="avatar" src="${pic}" alt="">` : ""}<span class="wordbar">Wrapped</span><div class="year">${year}</div></div>`, false));

  // 2. Posts
  const every = n(s.posts) ? daysIn(s) / n(s.posts) : 0;
  const cadence = !every ? "" : every < 1 ? ` That's <b>${(1 / every).toFixed(1)}</b> a day.` : ` That's a post every <b>${every < 1.05 ? "day" : `${every.toFixed(1)} days`}</b>.`;
  out.push(card("ink", `
    <div class="grow"></div>
    <p class="big" style="--accent:var(--lilac)">${fmt(t.items || s.posts)}</p>
    <p class="body">${t.items ? `We posted <b>${fmt(t.items)}</b> photos and videos across <b>${fmt(s.posts)}</b> posts this year.` : `We posted <b>${fmt(s.posts)}</b> times this year.`}${cadence}</p>
    ${t.views || t.reach ? `<p class="body" style="margin-top:1cqh">${t.views ? `They were viewed <b>${fmt(t.views)}</b> times` : "Together they"}${t.views && t.reach ? " and reached" : t.reach ? " reached" : ""}${t.reach ? ` <b>${fmt(t.reach)}</b> accounts` : ""}.</p>` : ""}
    <div class="grow" style="flex:1.6"></div>`));

  // 3. Engagement tiles
  const tiles = [...(t.views ? [["Views", t.views, "--paper", true]] : []), ["Likes", t.likes, "--lilac"], ["Comments", t.comments, "--lime"], ["Saves", t.saves, "--gold"], ["Shares", t.shares, "--coral"]];
  const likeEvery = n(t.likes) ? (daysIn(s) * 1440) / n(t.likes) : 0;
  out.push(card("paper", `
    <div class="grow" style="flex:.6"></div>
    <p class="title">People showed up</p>
    <div class="tiles">${tiles.map(([l, v, c, wide]) => `<div class="tile${wide ? " wide" : ""}" style="--c:var(${c})"><h3>${l}</h3><p>${fmt(v)}</p></div>`).join("")}</div>
    ${likeEvery ? `<p class="body">Someone liked one of our posts every <b>${howOften(likeEvery)}</b>.</p>` : ""}
    <div class="grow"></div>`));

  // 4. Top post, with its picture
  const top = (s.top_by_likes || [])[0];
  const topImg = top && imageOf(top.image);
  if (top) out.push(card("ink", `
    ${topImg
      ? `<div class="frame photo" style="width:74cqw"><img src="${topImg}" alt=""><span>#1</span></div>
         <p class="caption">“${clip(top.caption, 90)}”</p>`
      : `<div class="frame"><q>${clip(top.caption, 140)}</q><span>#1</span></div>`}
    <p class="title" style="margin-top:3cqh">Our top post</p>
    <p class="sub">${plural(top.likes, "like")} on a ${esc(top.format)}</p>
    <p class="body" style="margin-top:1.5cqh">Plus ${plural(top.comments, "comment")}, ${plural(top.saves, "save")} and ${plural(top.shares, "share")}.</p>
    <div class="grow"></div>`));

  // 5. Top 5 lists: most liked, most viewed, most commented on
  const swatch = ["--lilac", "--lime", "--gold", "--coral", "--lilac"];
  const topList = (title, list, key, word) => {
    const five = (list || []).slice(0, 5);
    if (five.length > 1) out.push(card("paper", `
    <div class="grow" style="flex:.4"></div>
    <p class="title">${title}</p>
    <ol class="posts">${five.map((p, i) => {
      const img = imageOf(p.image);
      return `<li><span class="n">${i + 1}</span>${img ? `<img class="thumb" src="${img}" alt="">` : `<div class="thumb" style="--c:var(${swatch[i]})">${esc(p.format[0] || "")}</div>`}
        <div><p>${clip(p.caption, 60)}</p><span>${plural(p[key], word)}</span></div></li>`;
    }).join("")}</ol>
    <div class="grow"></div>`));
  };
  topList("Our most liked posts", s.top_by_likes, "likes", "like");
  topList("Our most viewed posts", s.top_by_views, "views", "view");
  topList("Our most commented on posts", s.top_by_comments, "comments", "comment");

  // 6. Top reel, ranked by views
  const reel = (s.top_reels || [])[0];
  if (reel) {
    const reelImg = imageOf(reel.image), watched = n(reel.views) > 0;
    out.push(card("paper", `
      ${reelImg
        ? `<div class="frame photo reel" style="width:56cqw"><img src="${reelImg}" alt=""></div>`
        : `<div class="frame reel" style="width:56cqw;background:var(--ink);color:var(--paper)"><q>${clip(reel.caption, 100)}</q></div>`}
      <p class="title" style="margin-top:3cqh">Our top reel</p>
      <p class="big m" style="--accent:var(--coral)">${fmt(watched ? reel.views : reel.likes)}</p>
      <p class="sub" style="margin-top:0">${watched ? "views" : "likes"}</p>
      <p class="body" style="margin-top:1.5cqh">“${clip(reel.caption, 70)}”</p>
      <div class="grow"></div>`));
  }

  // 5. Most saved and most shared
  const saved = (s.top_by_saves || [])[0], shared = (s.top_by_shares || [])[0];
  const stat = (p, k, label, color, first) => `<p class="title"${first ? "" : ' style="margin-top:5cqh"'}>${label}</p>
    <p class="big m" style="--accent:var(${color})">${fmt(p[k])}</p>
    <p class="body" style="margin-top:1cqh">${k} for “${clip(p.caption, 60)}”</p>`;
  if (saved || shared) out.push(card("paper", `
    <div class="grow"></div>
    ${saved ? stat(saved, "saves", "Our most saved post", "--lime", true) : ""}
    ${shared ? stat(shared, "shares", "Our most shared post", "--lilac", !saved) : ""}
    <div class="grow" style="flex:1.4"></div>`));

  // 6. Best month and timing
  if (s.best_month) {
    const months = s.interactions_by_month || {}, month = monthName(s.best_month);
    const all = Array.from({ length: 12 }, (_, i) => `${s.year}-${String(i + 1).padStart(2, "0")}`);
    const max = Math.max(1, ...Object.values(months).map(n));
    out.push(card("paper", `
      <div class="grow" style="flex:.5"></div>
      <p class="title">Our biggest month</p>
      <p class="year" style="text-align:center;margin-top:3cqh;font-size:${Math.min(30, 135 / month.length).toFixed(1)}cqw">${month}</p>
      <div class="chart" aria-hidden="true">${all.map((m) => `<div class="${m === s.best_month ? "hi" : ""}" style="height:${(n(months[m]) / max) * 100}%"></div>`).join("")}</div>
      <div class="chart-labels" aria-hidden="true">${all.map((m) => `<span>${monthName(m)[0]}</span>`).join("")}</div>
      ${s.best_weekday ? `<p class="body">Our posts did best on <b>${esc(s.best_weekday)}s</b>${s.best_hour != null ? `, posted around <b>${hourName(s.best_hour)}</b>` : ""}.</p>` : ""}
      <div class="grow"></div>`));
  }

  // 7. Formats, as the ranked highlight bars
  if (formats.length) out.push(card("paper", `
    <div class="grow" style="flex:.4"></div>
    <p class="title">Our top formats</p>
    <ol class="ranks">${formats.slice(0, 5).map(([k, v], i) => `<li><span class="n">${i + 1}</span><b>${esc(formatPlural(k))}</b><small>${plural(v.posts, "post")}, ${fmt(v.avg_interactions)} taps each on average</small></li>`).join("")}</ol>
    <p class="body" style="text-align:left">Taps are likes, comments, saves and shares added up.</p>
    <div class="grow"></div>`));

  // 8. Top commenters (opt-in: other people's usernames)
  const fans = (s.top_commenters || []).slice(0, 5);
  if (opts.fans && fans.length) out.push(card("ink fans", `
    <div class="grow" style="flex:.8"></div>
    <p class="title">Our top commenters</p>
    <p class="sub">The people in our comments the most</p>
    <ol class="ranks">${fans.map((f, i) => `<li><span class="n">${i + 1}</span><b style="font-size:10cqw">@${esc(opts.mask ? mask(f.username) : f.username)}</b><small>${plural(f.comments, "comment")}</small></li>`).join("")}</ol>
    <div class="grow"></div>`));

  // 9. The share card: everything on one screen
  const topPosts = (s.top_by_likes || []).slice(0, 5);
  out.push(card("paper summary", `
    <div class="top">
      <span class="vyear">${year}</span>
      ${pic ? `<div class="frame photo"><img src="${pic}" alt=""><span style="font-size:min(10cqw, 5.6cqh)">Wrapped</span></div>` : `<div class="frame"><q style="font-size:${Math.min(10, 68 / ((s.account || "").length + 1)).toFixed(1)}cqw">@${user}</q><span style="font-size:min(10cqw, 5.6cqh)">Wrapped</span></div>`}
    </div>
    <div class="cols">
      <div><h4>Top posts</h4><ol>${topPosts.map((p, i) => `<li>${i + 1} ${clip(p.caption, 22)}</li>`).join("")}</ol></div>
      <div><h4>Top formats</h4><ol>${formats.slice(0, 5).map(([k], i) => `<li>${i + 1} ${esc(formatPlural(k))}</li>`).join("")}</ol></div>
      <div class="totals">${[...(t.views ? [["Views", t.views]] : []), ["Likes", t.likes], ["Comments", t.comments], ["Saves", t.saves], ["Shares", t.shares]]
        .map(([l, v]) => `<div><h4>${l}</h4><p class="v">${fmt(v)}</p></div>`).join("")}</div>
    </div>
    <div class="grow"></div>`));
  return out;
}

function show(i) {
  idx = Math.max(0, Math.min(cards.length - 1, i));
  $("stage").innerHTML = `<div class="bars">${cards.map((_, j) => `<i class="${j <= idx ? "on" : ""}"></i>`).join("")}</div>${cards[idx]}`;
  $("stage").querySelector(".card").setAttribute("aria-label", `Card ${idx + 1} of ${cards.length}. Tap the right side for next, left for back.`);
}

// Export mode (used by src/render_cards.py): ?export=count reports the number of cards in the
// page title; ?export=N shows card N filling the window. fans=1 and mask=0 replace the checkboxes.
const params = new URLSearchParams(location.search);
const exportMode = params.get("export");
if (exportMode != null) document.body.classList.add("export");
// size=portrait: the card is laid out as wide as its content allows inside a 4:5 canvas
// (never narrower than 9:16), its background running edge to edge. See fitPortrait().
if (exportMode != null && params.get("size") === "portrait") document.body.classList.add("portrait");

function start(summary) {
  if (!summary || typeof summary !== "object" || !summary.totals) throw new Error("That file isn't a summary.json from the fetcher.");
  const opts = exportMode != null
    ? { fans: params.get("fans") === "1", mask: params.get("mask") !== "0", avatar: window.WRAPPED_AVATAR || "" }
    : { fans: $("fans").checked, mask: $("mask").checked, avatar };
  cards = buildCards(summary, opts);
  $("start").hidden = true;
  $("player").hidden = false;
  if (exportMode === "count") document.title = `cards:${cards.length}`;
  show(exportMode && exportMode !== "count" ? Number(exportMode) : 0);
  if (document.body.classList.contains("portrait")) fitPortrait();
}

// Portrait cards are full width (index.html tightens dense blocks for 4:5). Safety net: if a card's content
// still doesn't fit, narrow it until it does rather than cut anything off.
function fitPortrait() {
  const card = $("stage").querySelector(".card");
  const min = innerHeight * 9 / 16;
  for (let w = innerWidth; w >= min; w -= innerWidth / 100) {
    card.style.width = `${w}px`;
    if (card.scrollHeight <= card.clientHeight + 1) return;
  }
  card.style.width = `${min}px`;
}

const fail = (e) => {
  $("msg").textContent = e.message;
  if (exportMode != null) document.title = `error:${e.message}`;
};

$("file").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  try { start(JSON.parse(await file.text())); } catch (err) { fail(err instanceof SyntaxError ? new Error("That file isn't valid JSON.") : err); }
});

async function loadUrl(url) {
  try {
    const r = await fetch(url);
    if (!r.ok) throw new Error();
    start(await r.json());
  } catch (err) {
    fail(location.protocol === "file:"
      ? new Error("Your browser blocks loading files from a file:// page. Use 'Open summary.json' and pick ig_output/summary.json instead.")
      : new Error(`Couldn't load ${url}. Check the path, or use 'Open summary.json'.`));
  }
}

// render_cards.py hands the data over as a local script file (fetch can't read file:// URLs).
// Only file:// pages accept it, so a hosted copy of this page can't be pointed at someone else's script.
const script = params.get("script");
const param = params.get("data");
if (script && location.protocol === "file:" && script.startsWith("file:")) {
  const el = document.createElement("script");
  el.src = script;
  el.onload = () => { try { start(window.WRAPPED_DATA); } catch (e) { fail(e); } };
  el.onerror = () => fail(new Error("Couldn't read the data file."));
  document.head.appendChild(el);
} else if (param) {
  // Served locally? ?data=../ig_output/summary.json loads your own file directly.
  loadUrl(param);
}

$("stage").addEventListener("click", (e) => {
  const r = e.currentTarget.getBoundingClientRect();
  show(idx + (e.clientX - r.left < r.width * 0.3 ? -1 : 1));
});
document.addEventListener("keydown", (e) => {
  if ($("player").hidden) return;
  if (e.key === "ArrowRight" || e.key === " ") { e.preventDefault(); show(idx + 1); }
  if (e.key === "ArrowLeft") show(idx - 1);
});
let touchX = null;
$("stage").addEventListener("touchstart", (e) => { touchX = e.touches[0].clientX; }, { passive: true });
$("stage").addEventListener("touchend", (e) => {
  const dx = e.changedTouches[0].clientX - touchX;
  if (Math.abs(dx) > 40) { e.preventDefault(); show(idx + (dx < 0 ? 1 : -1)); }
});
$("avatar").addEventListener("change", (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  if (!/^image\/(png|jpeg|webp|gif)$/.test(file.type)) { fail(new Error("Pick a PNG, JPG, WebP or GIF picture.")); return; }
  const reader = new FileReader();
  reader.onload = () => { avatar = reader.result; $("avatarNote").textContent = `${file.name} added`; $("msg").textContent = ""; };
  reader.onerror = () => fail(new Error("Couldn't read that picture."));
  reader.readAsDataURL(file);
});
$("restart").addEventListener("click", () => { $("player").hidden = true; $("start").hidden = false; $("msg").textContent = ""; });

// PNG export: draw the card through an SVG <foreignObject> onto a 1080x1920 canvas.
// shortcut: Safari blocks reading back foreignObject canvases; there we tell people to screenshot instead.
$("png").addEventListener("click", async () => {
  const W = 360, H = 640, SCALE = 3;
  const css = $("css").textContent.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const holder = document.createElement("div");
  holder.innerHTML = cards[idx];
  const card = holder.firstElementChild;
  card.style.cssText = `width:${W}px;height:${H}px;border-radius:0`;
  const xhtml = new XMLSerializer().serializeToString(card);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}"><foreignObject width="100%" height="100%"><div xmlns="http://www.w3.org/1999/xhtml"><style>${css}</style>${xhtml}</div></foreignObject></svg>`;
  try {
    const img = new Image();
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
    await img.decode();
    const canvas = document.createElement("canvas");
    canvas.width = W * SCALE; canvas.height = H * SCALE;
    const ctx = canvas.getContext("2d");
    ctx.scale(SCALE, SCALE);
    ctx.drawImage(img, 0, 0, W, H);
    const blob = await new Promise((res, rej) => canvas.toBlob((b) => (b ? res(b) : rej()), "image/png"));
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `wrapped-card-${idx + 1}.png`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  } catch {
    alert("This browser can't save the card as an image. Take a screenshot instead (the card is already 9:16), or try Chrome or Firefox.");
  }
});
