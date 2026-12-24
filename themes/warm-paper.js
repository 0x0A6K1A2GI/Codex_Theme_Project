// Companion script for themes/warm-paper.css (Plan B — Claude Desktop header).
// Does NOT move or mutate any React-owned DOM nodes. It only:
//   1. Tags the application-menu row with data-cp-topbar="true" for O(1) CSS.
//   2. Mounts a single Claude-style hamburger button (#cp-menu-toggle) inside
//      [data-app-shell-frame] to toggle the floating File/Edit/View/Help pill.
//   3. Closes the pill cleanly on outside click, Escape, or menu item selection.

const BTN_ID = "cp-menu-toggle";
const OPEN_ATTR = "data-cp-menu-open";
const TOPBAR_ATTR = "data-cp-topbar";
const FRAME_SEL = '[data-codex-window-type="electron"][data-codex-window-chrome="application-menu"] [data-app-shell-frame]';
const root = document.documentElement;

const isOpen = () => root.hasAttribute(OPEN_ATTR);

const setOpen = (open) => {
  if (open) root.setAttribute(OPEN_ATTR, "true");
  else root.removeAttribute(OPEN_ATTR);
  const btn = document.getElementById(BTN_ID);
  if (btn) btn.setAttribute("aria-expanded", String(Boolean(open)));
};

let topbarEl = null;
let btnEl = null;

const tagTopbar = () => {
  if (topbarEl && topbarEl.isConnected) return true;
  const mb = document.querySelector('[role="menubar"]');
  if (!mb) return false;
  const frame = document.querySelector(FRAME_SEL);
  if (!frame) return false;
  let cur = mb;
  while (cur && cur.parentElement && cur.parentElement !== frame) {
    cur = cur.parentElement;
  }
  if (cur && cur.parentElement === frame) {
    topbarEl = cur;
    if (!cur.hasAttribute(TOPBAR_ATTR)) cur.setAttribute(TOPBAR_ATTR, "true");
    return true;
  }
  return false;
};

const ensureButton = () => {
  const frame = document.querySelector(FRAME_SEL);
  if (!frame || !document.querySelector('[role="menubar"]')) return false;
  let btn = btnEl && btnEl.isConnected ? btnEl : document.getElementById(BTN_ID);
  if (btn && btn.parentElement !== frame) {
    btn.remove();
    btn = null;
  }
  if (!btn) {
    btn = document.createElement("button");
    btn.id = BTN_ID;
    btn.type = "button";
    btn.setAttribute("aria-label", "Application menu");
    btn.setAttribute("aria-haspopup", "true");
    btn.setAttribute("aria-expanded", String(isOpen()));
    btn.title = "Menu (File / Edit / View / Help)";
    btn.innerHTML =
      '<svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">' +
      '<path d="M2.5 4.25h11M2.5 8h11M2.5 11.75h11" stroke="currentColor" stroke-width="1.35" stroke-linecap="round"/>' +
      "</svg>";
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      setOpen(!isOpen());
    });
    frame.appendChild(btn);
  }
  btnEl = btn;
  return true;
};

const sync = () => {
  tagTopbar();
  ensureButton();
};

const onPointerDown = (ev) => {
  if (!isOpen()) return;
  const target = ev.target;
  if (!(target instanceof Node)) return;
  if (btnEl && btnEl.contains(target)) return;
  if (target instanceof Element) {
    if (
      target.closest('[role="menubar"]') ||
      target.closest('[role="menu"]') ||
      target.closest('[data-radix-popper-content-wrapper]')
    ) {
      return;
    }
  }
  setOpen(false);
};

const onClick = (ev) => {
  if (!isOpen()) return;
  const target = ev.target;
  if (!(target instanceof Element)) return;
  // Close the pill once the user actually picks an item inside a submenu.
  if (target.closest('[role="menu"] [role="menuitem"]')) {
    setTimeout(() => setOpen(false), 60);
  }
};

const onKeyDown = (ev) => {
  if (!isOpen()) return;
  if (ev.key === "Escape") {
    // If a native Radix dropdown is currently open, let Escape close that first.
    if (document.querySelector('[role="menu"][data-state="open"]')) return;
    setOpen(false);
  }
};

const onFocusIn = (ev) => {
  const target = ev.target;
  if (target instanceof Element && target.closest('[role="menubar"]')) {
    if (!isOpen()) setOpen(true);
  }
};

let rafId = 0;
const scheduleSync = () => {
  if (rafId) return;
  rafId = requestAnimationFrame(() => {
    rafId = 0;
    sync();
  });
};

// O(1) fast path: skip all DOM queries while both cached nodes remain attached.
const observer = new MutationObserver(() => {
  if (!btnEl || !btnEl.isConnected || !topbarEl || !topbarEl.isConnected) {
    scheduleSync();
  }
});

if (document.body) {
  observer.observe(document.body, { childList: true, subtree: true });
} else {
  document.addEventListener("DOMContentLoaded", () => {
    sync();
    observer.observe(document.body, { childList: true, subtree: true });
  }, { once: true });
}

document.addEventListener("pointerdown", onPointerDown, true);
document.addEventListener("click", onClick, true);
document.addEventListener("keydown", onKeyDown, true);
document.addEventListener("focusin", onFocusIn, true);
sync();

window.__codexThemeCleanup = () => {
  if (rafId) cancelAnimationFrame(rafId);
  observer.disconnect();
  document.removeEventListener("pointerdown", onPointerDown, true);
  document.removeEventListener("click", onClick, true);
  document.removeEventListener("keydown", onKeyDown, true);
  document.removeEventListener("focusin", onFocusIn, true);
  const btn = document.getElementById(BTN_ID);
  if (btn) btn.remove();
  document.querySelectorAll(`[${TOPBAR_ATTR}]`).forEach((el) => el.removeAttribute(TOPBAR_ATTR));
  root.removeAttribute(OPEN_ATTR);
};
