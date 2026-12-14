// The planet, its orbit and the stickers that travel on it, drawn to match the Scholar Planet logo.
import { h } from "./dom.js";

function svg(markup) {
  const holder = document.createElement("template");
  holder.innerHTML = markup.trim(); // only ever called with the constants in this file
  return holder.content.firstElementChild;
}

const STICKERS = {
  notes: {
    back: `<rect x="15" y="9" width="34" height="46" rx="5"/>`,
    art: `<rect x="15" y="9" width="34" height="46" rx="5" fill="#1CBDC0"/><path d="M37 9h7a5 5 0 0 1 5 5v7z" fill="#0A7C80"/>
      <path d="M23 28h18M23 36h18M23 44h11" stroke="#fff" stroke-width="4" stroke-linecap="round"/>`,
  },
  keynotes: {
    back: `<rect x="8" y="11" width="48" height="33" rx="5"/><path class="thin" d="M32 44v5M22 56l10-9 10 9"/>`,
    art: `<path d="M32 44v5M22 56l10-9 10 9" stroke="#8F2B23" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
      <rect x="8" y="11" width="48" height="33" rx="5" fill="#E4574C"/>
      <path d="M20 36v-7M32 36V20M44 36V25" stroke="#fff" stroke-width="6" stroke-linecap="round"/>`,
  },
  mcqs: {
    back: `<path d="M21 23c0-7 5-12 12-12s12 4 12 11c0 9-12 9-12 18" class="bold"/><circle cx="33" cy="53" r="5"/>`,
    art: `<path d="M21 23c0-7 5-12 12-12s12 4 12 11c0 9-12 9-12 18" stroke="#2B9348" stroke-width="10" fill="none" stroke-linecap="round"/>
      <circle cx="33" cy="53" r="5.5" fill="#2B9348"/>`,
  },
  video: {
    back: `<rect x="7" y="13" width="50" height="38" rx="9"/>`,
    art: `<rect x="7" y="13" width="50" height="38" rx="9" fill="#7223D2"/><path d="M27 23.500l15 8.500-15 8.500z" fill="#fff" stroke="#fff" stroke-width="3" stroke-linejoin="round"/>`,
  },
  podcast: {
    back: `<rect x="23" y="6" width="18" height="30" rx="9"/><path d="M14 27a18 18 0 0 0 36 0M32 45v10M22 56h20" class="thin"/>`,
    art: `<path d="M14 27a18 18 0 0 0 36 0M32 45v10M22 56h20" fill="none" stroke="#0B4F9E" stroke-width="5" stroke-linecap="round"/>
      <rect x="23" y="6" width="18" height="30" rx="9" fill="#1479C9"/><path d="M29 15h6M29 22h6" stroke="#fff" stroke-width="3" stroke-linecap="round"/>`,
  },
};

export function sticker(kind) {
  const { back, art } = STICKERS[kind];
  return svg(`<svg class="sticker" viewBox="0 0 64 64" aria-hidden="true"><g class="sticker-edge">${back}</g><g>${art}</g></svg>`);
}

const LINES = {
  upload: `<path d="M10 13V3.500M6 7l4-4 4 4M3.500 12.500v3a1.500 1.500 0 0 0 1.500 1.500h10a1.500 1.500 0 0 0 1.500-1.500v-3"/>`,
  download: `<path d="M10 3.500V13M6 9.500l4 4 4-4M3.500 16.500h13"/>`,
  trash: `<path d="M3.500 5.500h13M8 5.500V3.500h4v2M5.500 5.500l.7 11h7.600l.7-11M8.500 8.500v5M11.500 8.500v5"/>`,
  back: `<path d="M12 4.500L6.500 10l5.500 5.500"/>`,
  next: `<path d="M8 4.500l5.500 5.500L8 15.500"/>`,
  close: `<path d="M5 5l10 10M15 5L5 15"/>`,
  play: `<path d="M6.500 4v12l10-6z" fill="currentColor"/>`,
  pause: `<path d="M7 4.500v11M13 4.500v11" stroke-width="3.500"/>`,
  expand: `<path d="M12 3.500h4.500V8M8 16.500H3.500V12M16 4l-5 5M4 16l5-5"/>`,
  check: `<path d="M4 10.500l4 4 8-9" stroke-width="2.500"/>`,
  cross: `<path d="M5.500 5.500l9 9M14.500 5.500l-9 9" stroke-width="2.500"/>`,
  minus: `<path d="M5 10h10"/>`,
  plus: `<path d="M5 10h10M10 5v10"/>`,
  send: `<path d="M10 16V4.500M5 9l5-5 5 5"/>`,
};

export function icon(name) {
  return svg(`<svg class="icon" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.700" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${LINES[name]}</svg>`);
}

/** The logo's orbit is white, so on white pages use the planet alone. */
export function wordmark(image = "mark") {
  return h("span", { class: "wordmark" }, h("img", { src: `/img/${image}.png`, alt: "", width: 44, height: 44 }), "Scholar Planet");
}

// ---------------------------------------------------------------- the orbit

const W = 900, H = 520, CX = 452, CY = 246, RX = 352, RY = 150, TILT = (-19 * Math.PI) / 180;

/** Where each sticker sits, in degrees. */
export const ANGLES = { notes: 199, keynotes: 246, mcqs: 322, video: 24, podcast: 105 };

/** A point on the orbit. Angles run clockwise on screen; 0 to 180 passes in front of the planet. */
function point(degrees) {
  const a = (degrees * Math.PI) / 180, x = RX * Math.cos(a), y = RY * Math.sin(a);
  return [CX + x * Math.cos(TILT) - y * Math.sin(TILT), CY + x * Math.sin(TILT) + y * Math.cos(TILT)];
}

const at = (degrees) => point(degrees).map((v) => v.toFixed(1)).join(" ");
const arc = (from, to) => `M${at(from)}A${RX} ${RY} -19 0 0 ${at(to)}`;
const FRONT = arc(180, 0), BACK = arc(360, 180);

function track(className, parts) {
  return svg(`<svg class="${className}" viewBox="0 0 ${W} ${H}" aria-hidden="true">${parts
    .map(([d, part]) => `<path class="track" d="${d}"/><path class="trail ${part}" d="${d}" pathLength="100"/>`).join("")}</svg>`);
}

/** Planet, orbit and whatever rides on it. `riders` is [{angle, node}]. */
export function orbit(riders) {
  const moon = h("span", { class: "moon", hidden: true });
  const node = h("div", { class: "orbit" },
    track("orbit-back", [[BACK, "second"]]),
    h("img", { class: "planet", src: "/img/planet.png", alt: "", width: 432, height: 432,
      style: { left: `${(CX / W) * 100}%`, top: `${(CY / H) * 100}%` } }),
    track("orbit-front", [[FRONT, "first"]]), moon,
    riders.map(({ angle, node: rider }) => {
      const [x, y] = point(angle);
      rider.style.setProperty("left", `${(x / W) * 100}%`);
      rider.style.setProperty("top", `${(y / H) * 100}%`);
      return rider;
    }));
  return {
    node,
    /** Progress fills the orbit: the near half first, then round the back. */
    progress(pct) {
      const on = pct !== null;
      moon.hidden = !on;
      const near = on ? Math.min(100, pct * 2) : 0, far = on ? Math.max(0, pct * 2 - 100) : 0;
      node.querySelector(".first").style.setProperty("stroke-dasharray", `${near} 200`);
      node.querySelector(".second").style.setProperty("stroke-dasharray", `${far} 200`);
      if (!on) return;
      const path = node.querySelector(pct <= 50 ? ".first" : ".second");
      const { x, y } = path.getPointAtLength((path.getTotalLength() * (pct <= 50 ? near : far)) / 100);
      moon.style.setProperty("left", `${(x / W) * 100}%`);
      moon.style.setProperty("top", `${(y / H) * 100}%`);
      moon.classList.toggle("far", pct > 50);
    },
  };
}
