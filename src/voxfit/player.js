"use strict";
const main = document.querySelector("main");
const audio = document.querySelector("audio");
const play = document.querySelector("#play");
const loop = document.querySelector("#loop");
const output = document.querySelector("output");
const alertBox = document.querySelector("[role=alert]");
const duration = Number(main.dataset.duration);
const wave = JSON.parse(main.dataset.wave);
const zh = document.documentElement.lang === "zh";
const plots = [...document.querySelectorAll(".plot")];
let start = 0, end = duration, active, timer, frame;

function time(t, digits = 1) {
  const rounded = Number(t.toFixed(digits));
  return Math.floor(rounded / 60) + ":" + (rounded % 60).toFixed(digits).padStart(3 + digits, "0");
}
function percent(t) { return (100 * t / duration) + "%"; }

function display() {
  output.textContent = time(audio.currentTime) + "  /  " + time(start) + " – " + time(end);
  play.textContent = audio.paused ? (zh ? "播放" : "Play") : (zh ? "暂停" : "Pause");
  for (const plot of plots) {
    const cursor = plot.querySelector("em");
    cursor.style.left = percent(audio.currentTime);
    const range = plot.querySelector("i");
    range.hidden = start === 0 && end === duration;
    range.style.left = percent(start);
    range.style.width = percent(end - start);
  }
}
function failed() {
  alertBox.textContent = zh ? "无法播放，请检查音频文件和浏览器支持。" : "Playback failed. Check file and browser support.";
}
function resume() {
  alertBox.textContent = "";
  audio.play().catch(error => { if (error.name !== "AbortError") failed(); });
}
function toggle() {
  if (!audio.paused) return audio.pause();
  if (audio.ended || audio.currentTime >= end || audio.currentTime < start) audio.currentTime = start;
  resume();
}
function select(a, b, button) {
  start = Math.max(0, a);
  end = Math.min(duration, b);
  active?.removeAttribute("aria-current");
  active = button;
  active?.setAttribute("aria-current", "true");
  audio.currentTime = start;
  display();
  resume();
}
function tick() {
  clearTimeout(timer);
  cancelAnimationFrame(frame);
  if (!audio.seeking && (audio.ended || audio.currentTime >= end)) {
    if (loop.checked && (!audio.paused || audio.ended)) {
      audio.currentTime = start;
      if (audio.paused) resume();
    } else {
      audio.pause();
      if (audio.currentTime > end) audio.currentTime = end;
    }
  }
  display();
  if (!audio.paused) {
    frame = requestAnimationFrame(tick);
    // Background tabs may suspend animation frames.
    timer = setTimeout(tick, Math.max(30, (end - audio.currentTime) * 1000));
  }
}
audio.onplaying = audio.ontimeupdate = audio.onended = tick;
audio.onpause = display;
audio.onerror = failed;
if (audio.error) failed();
play.onclick = toggle;
document.addEventListener("keydown", e => {
  if (e.code !== "Space" || e.altKey || e.ctrlKey || e.metaKey) return;
  e.preventDefault();
  if (!e.repeat) toggle();
});

function draw(canvas, markers) {
  const w = canvas.width = Math.max(1, Math.round(canvas.clientWidth * devicePixelRatio));
  const h = canvas.height = Math.round(canvas.clientHeight * devicePixelRatio);
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#7595ac";
  wave.forEach(([lo, hi], i) => {
    ctx.fillRect(i * w / wave.length, h * (.5 - hi / 70000),
                 Math.max(1, w / wave.length), Math.max(1, h * (hi - lo) / 70000));
  });
  for (const [color, events] of markers) {
    ctx.fillStyle = color;
    events.forEach(([a, b]) => ctx.fillRect(a * w / duration, 0, Math.max(2 * devicePixelRatio, (b-a)*w/duration), h));
  }
}

for (const plot of plots) {
  const section = plot.parentElement;
  const events = JSON.parse(section.dataset.list);
  // Only secondary plosives have an explicit null label. Other categories omit it.
  const subtle = events.filter(row => row[3] === null);
  const playable = events.filter(row => row[3] !== null);
  const grouped = section.id === "plosive";
  const markers = grouped ? [
    [getComputedStyle(section.querySelector(".subtle")).color, subtle],
    [getComputedStyle(section.querySelector(".priority")).color, playable]
  ] : [[section.dataset.color, events]];
  const canvas = plot.querySelector("canvas");
  const tooltip = plot.querySelector("b");
  const rows = section.querySelector(".rows");
  const limit = Number(rows.dataset.limit);
  const buttons = new Map();
  const more = document.createElement("button");
  const axis = section.querySelector(".axis");
  for (let i = 0; i <= 4; i++) {
    const label = document.createElement("span");
    label.textContent = time(duration * i / 4);
    axis.append(label);
  }
  function choose(event) {
    const [a, b] = event;
    select(a - .5, b + .5, buttons.get(event));
  }
  function fill(n) {
    for (let i = buttons.size; i < n; i++) {
      const event = playable[i];
      const [a, b, channel, strength] = event;
      const row = document.createElement("button");
      row.textContent = (i + 1) + " · " + time(a, 3) + " – " + time(b, 3) + " · " + channel;
      if (strength) row.textContent += " · " + strength;
      if (grouped) row.textContent = (zh ? "循环试听 " : "Loop ") + row.textContent;
      row.onclick = () => {
        if (grouped) loop.checked = true;
        choose(event);
      };
      rows.append(row);
      buttons.set(event, row);
    }
  }
  fill(Math.min(limit, playable.length));
  if (playable.length > limit) {
    more.textContent = zh ? "展开全部" : "Show all";
    more.onclick = () => {
      if (buttons.size === limit) {
        fill(playable.length);
        more.textContent = zh ? "收起" : "Show fewer";
      } else {
        for (const event of playable.slice(limit)) {
          buttons.get(event).remove();
          buttons.delete(event);
        }
        more.textContent = zh ? "展开全部" : "Show all";
      }
    };
    section.append(more);
  }
  if (subtle.length) {
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    const times = document.createElement("div");
    times.className = "rows";
    function update() {
      summary.textContent = zh
        ? "另有 " + subtle.length + " 处高通后可能不明显（点击" + (details.open ? "收起" : "展开") + "）"
        : subtle.length + " others may be subtle after high-pass filtering (" + (details.open ? "collapse" : "expand") + ")";
      if (details.open && !times.childElementCount) {
        for (const [a, b] of subtle) {
          const line = document.createElement("span");
          line.textContent = time(a, 3) + " – " + time(b, 3);
          times.append(line);
        }
      }
    }
    details.append(summary, times);
    details.ontoggle = update;
    update();
    section.append(details);
  }
  new ResizeObserver(() => draw(canvas, markers)).observe(canvas);
  function position(e) {
    const rect = canvas.getBoundingClientRect();
    return duration * Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
  }
  let anchor;
  canvas.onpointerdown = e => {
    if (!e.isPrimary || e.button !== 0) return;
    audio.pause();
    cancelAnimationFrame(frame);
    clearTimeout(timer);
    anchor = position(e);
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointermove = e => {
    const t = position(e);
    tooltip.hidden = false;
    tooltip.textContent = time(t);
    tooltip.style.left = "clamp(34px," + percent(t) + ",100% - 34px)";
    if (anchor !== undefined) {
      const range = plot.querySelector("i");
      range.hidden = false;
      range.style.left = percent(Math.min(anchor, t));
      range.style.width = percent(Math.abs(anchor - t));
    }
  };
  canvas.onpointerleave = () => { tooltip.hidden = true; };
  canvas.onpointercancel = () => { anchor = undefined; display(); };
  canvas.onpointerup = e => {
    if (anchor === undefined || !e.isPrimary) return;
    const t = position(e), a = anchor;
    anchor = undefined;
    if (Math.abs(a - t) * canvas.clientWidth / duration > 3) {
      select(Math.min(a, t), Math.max(a, t));
      return;
    }
    let nearest, distance = 8 * duration / canvas.clientWidth;
    events.forEach(([lo, hi], i) => {
      const d = Math.max(0, lo - t, t - hi);
      if (d < distance) { nearest = i; distance = d; }
    });
    if (nearest !== undefined) choose(events[nearest]);
    else select(Math.min(t, duration - .1), duration);
  };
}
display();
