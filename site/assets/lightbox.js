/*
 * Image viewer for Reading and Coffee (dependency-free, written for this site).
 * Double-click (or double-tap, or Enter on a focused image) on an image in the reading
 * text opens it full screen. Zoom with the mouse wheel, the + / - buttons, the + / - keys
 * or a two-finger pinch; drag to move; double-click the opened image to toggle 1x / 2.5x;
 * Esc, the close button or a click on the dark background closes it.
 */
(function () {
  "use strict";
  var SELECTOR = ".reader-markdown img";
  var MIN = 1, MAX = 6, STEP = 1.25;
  var box = null, stage = null, pic = null, label = null, closeBtn = null;
  var scale = 1, x = 0, y = 0;
  var opener = null;
  var pointers = new Map();
  var pinchStart = null;
  var moved = false;
  var downOnPic = false;
  var lastTap = { time: 0, target: null };

  function clamp(v, lo, hi) { return Math.min(hi, Math.max(lo, v)); }

  function build() {
    box = document.createElement("div");
    box.className = "lightbox";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-label", "Image viewer");
    box.hidden = true;

    stage = document.createElement("div");
    stage.className = "lightbox-stage";
    pic = document.createElement("img");
    pic.className = "lightbox-img";
    pic.draggable = false;
    stage.appendChild(pic);

    var bar = document.createElement("div");
    bar.className = "lightbox-bar";
    function button(text, name, aria) {
      var b = document.createElement("button");
      b.type = "button";
      b.textContent = text;
      b.setAttribute("aria-label", aria);
      b.dataset.lb = name;
      return b;
    }
    label = document.createElement("span");
    label.className = "lightbox-zoom";
    label.setAttribute("aria-live", "polite");
    closeBtn = button("×", "close", "Close image viewer");
    bar.appendChild(button("−", "out", "Zoom out"));
    bar.appendChild(label);
    bar.appendChild(button("+", "in", "Zoom in"));
    bar.appendChild(button("Reset", "reset", "Reset zoom"));
    bar.appendChild(closeBtn);

    box.appendChild(stage);
    box.appendChild(bar);
    document.body.appendChild(box);

    bar.addEventListener("click", function (e) {
      var name = e.target.dataset && e.target.dataset.lb;
      if (name === "in") zoomBy(STEP);
      else if (name === "out") zoomBy(1 / STEP);
      else if (name === "reset") reset();
      else if (name === "close") close();
    });
    stage.addEventListener("wheel", function (e) {
      e.preventDefault();
      zoomBy(Math.exp(-e.deltaY * 0.0015), e.clientX, e.clientY);
    }, { passive: false });
    stage.addEventListener("dblclick", function (e) {
      if (!overPic(e)) return;
      if (scale > 1.01) reset();
      else zoomTo(2.5, e.clientX, e.clientY);
    });
    stage.addEventListener("pointerdown", onDown);
    stage.addEventListener("pointermove", onMove);
    stage.addEventListener("pointerup", onUp);
    stage.addEventListener("pointercancel", onUp);
    // Re-fit after the window changes size
    window.addEventListener("resize", function () { if (!box.hidden) apply(); });
  }

  // Pointer capture can retarget events to the stage, so test the position instead.
  function overPic(e) {
    var r = pic.getBoundingClientRect();
    return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
  }

  function apply() {
    // Keep the picture reachable: no panning at 1x, otherwise stay within the stage.
    var sw = stage.clientWidth, sh = stage.clientHeight;
    var iw = pic.offsetWidth * scale, ih = pic.offsetHeight * scale;
    var maxX = Math.max(0, (iw - sw) / 2 + 48), maxY = Math.max(0, (ih - sh) / 2 + 48);
    if (scale <= 1.001) { x = 0; y = 0; }
    else { x = clamp(x, -maxX, maxX); y = clamp(y, -maxY, maxY); }
    pic.style.transform = "translate(" + x + "px," + y + "px) scale(" + scale + ")";
    label.textContent = Math.round(scale * 100) + "%";
    pic.style.cursor = scale > 1.001 ? "grab" : "zoom-in";
  }

  function zoomTo(next, cx, cy) {
    next = clamp(next, MIN, MAX);
    var rect = stage.getBoundingClientRect();
    // Point under the cursor, relative to the stage centre, stays fixed while zooming.
    var px = (cx === undefined ? rect.left + rect.width / 2 : cx) - (rect.left + rect.width / 2);
    var py = (cy === undefined ? rect.top + rect.height / 2 : cy) - (rect.top + rect.height / 2);
    var ratio = next / scale;
    x = px - (px - x) * ratio;
    y = py - (py - y) * ratio;
    scale = next;
    apply();
  }

  function zoomBy(factor, cx, cy) { zoomTo(scale * factor, cx, cy); }

  function reset() { scale = 1; x = 0; y = 0; apply(); }

  function open(img) {
    if (!box) build();
    opener = document.activeElement;
    pic.src = img.currentSrc || img.src;
    pic.alt = img.alt || "";
    scale = 1; x = 0; y = 0;
    box.hidden = false;
    document.documentElement.classList.add("lightbox-open");
    pic.onload = apply;
    apply();
    closeBtn.focus();
  }

  function close() {
    if (!box || box.hidden) return;
    box.hidden = true;
    pointers.clear();
    pinchStart = null;
    document.documentElement.classList.remove("lightbox-open");
    pic.removeAttribute("src");
    if (opener && opener.focus) opener.focus();
  }

  function onDown(e) {
    stage.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    moved = false;
    downOnPic = overPic(e);
    if (pointers.size === 2) {
      var p = Array.from(pointers.values());
      pinchStart = { dist: Math.hypot(p[0].x - p[1].x, p[0].y - p[1].y), scale: scale };
    }
  }

  function onMove(e) {
    var prev = pointers.get(e.pointerId);
    if (!prev) return;
    var cur = { x: e.clientX, y: e.clientY };
    if (pointers.size === 2 && pinchStart) {
      pointers.set(e.pointerId, cur);
      var p = Array.from(pointers.values());
      var dist = Math.hypot(p[0].x - p[1].x, p[0].y - p[1].y);
      if (pinchStart.dist > 0) {
        zoomTo(pinchStart.scale * dist / pinchStart.dist, (p[0].x + p[1].x) / 2, (p[0].y + p[1].y) / 2);
      }
      moved = true;
      return;
    }
    var dx = cur.x - prev.x, dy = cur.y - prev.y;
    pointers.set(e.pointerId, cur);
    if (Math.abs(dx) + Math.abs(dy) > 2) moved = true;
    if (scale > 1.001) { x += dx; y += dy; apply(); }
  }

  function onUp(e) {
    var wasOne = pointers.size === 1;
    pointers.delete(e.pointerId);
    if (pointers.size < 2) pinchStart = null;
    // A plain click on the dark background closes the viewer.
    if (wasOne && !moved && e.type === "pointerup" && !downOnPic) close();
  }

  // Open: double-click, double-tap, or Enter on a focused image
  document.addEventListener("dblclick", function (e) {
    var img = e.target.closest && e.target.closest(SELECTOR);
    if (img) { e.preventDefault(); open(img); }
  });
  document.addEventListener("pointerup", function (e) {
    if (e.pointerType !== "touch") return;
    var img = e.target.closest && e.target.closest(SELECTOR);
    if (!img) return;
    var now = Date.now();
    if (lastTap.target === img && now - lastTap.time < 320) { lastTap.time = 0; open(img); }
    else lastTap = { time: now, target: img };
  });
  document.addEventListener("keydown", function (e) {
    if (box && !box.hidden) {
      if (e.key === "Escape") { e.preventDefault(); close(); }
      else if (e.key === "+" || e.key === "=") zoomBy(STEP);
      else if (e.key === "-" || e.key === "_") zoomBy(1 / STEP);
      else if (e.key === "0") reset();
      else if (e.key === "Tab") {
        // Keep focus inside the viewer
        var items = box.querySelectorAll("button");
        var first = items[0], last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
      return;
    }
    if (e.key === "Enter" && e.target.matches && e.target.matches(SELECTOR)) open(e.target);
  });

  // Make the images discoverable and reachable from the keyboard
  document.querySelectorAll(SELECTOR).forEach(function (img) {
    img.tabIndex = 0;
    img.title = "Double-click to zoom";
  });
})();
