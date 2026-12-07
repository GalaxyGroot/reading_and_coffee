/*
 * Reader behaviour for Reading and Coffee (dependency-free).
 * Adapted from the site.js of the economist-zh-archive reference site
 * (theme toggle, font-size control, progress bar, table-of-contents
 * highlighting, back-to-top). No license file exists in that repository;
 * copied and adapted by the owner's decision on 2026-11-21. See NOTICE.md.
 * Banner parallax and the reveal-on-scroll animation are included again (2026-11-22).
 * The first-paint theme is set by a tiny inline script in the layout head.
 */
(function () {
  "use strict";
  var root = document.documentElement;
  var MIN = 0.9, MAX = 1.2, STEP = 0.05;
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function store(key, value) { try { localStorage.setItem(key, value); } catch (e) { /* storage blocked */ } }
  function load(key) { try { return localStorage.getItem(key); } catch (e) { return null; } }

  // Theme
  var themeToggle = document.querySelector("[data-theme-toggle]");
  function syncThemeButton() {
    if (themeToggle) themeToggle.setAttribute("aria-pressed", root.dataset.theme === "dark" ? "true" : "false");
  }
  syncThemeButton();
  if (themeToggle) {
    themeToggle.addEventListener("click", function () {
      var next = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      store("reader-theme", next);
      syncThemeButton();
    });
  }

  // Font size (only meaningful where there is a reader)
  var reader = document.querySelector("[data-reader]");
  var fontButtons = document.querySelectorAll("[data-font]");
  function clampScale(v) {
    var n = Number(v);
    if (!isFinite(n)) n = 1;
    return Math.min(MAX, Math.max(MIN, Math.round(n * 20) / 20));
  }
  function setScale(v) {
    var s = clampScale(v);
    root.style.setProperty("--reader-scale", s.toFixed(2));
    store("reader-font-scale", s.toFixed(2));
    fontButtons.forEach(function (b) {
      b.disabled = (b.dataset.font === "up" && s >= MAX - 1e-9) || (b.dataset.font === "down" && s <= MIN + 1e-9);
    });
  }
  if (reader) {
    setScale(load("reader-font-scale") || 1);
    fontButtons.forEach(function (button) {
      button.addEventListener("click", function () {
        var now = Number(root.style.getPropertyValue("--reader-scale")) || 1;
        setScale(now + (button.dataset.font === "up" ? STEP : -STEP));
      });
    });
  } else {
    fontButtons.forEach(function (b) { b.hidden = true; });
  }

  // Progress bar, back-to-top and banner parallax
  var rac = document.querySelector("[data-rac]");

  // Home RaC banner: one random image of the wallpaper pool (data-wallpapers, kept by scripts/wallpapers.py).
  // The default banner shows at once; the chosen image fades in after the page has loaded, and is
  // skipped when data saver is on or if it fails to load.
  if (rac && rac.getAttribute("data-wallpapers")) {
    (function () {
      var pool = [];
      try { pool = JSON.parse(rac.getAttribute("data-wallpapers")); } catch (e) { return; }
      if (!pool.length || (navigator.connection && navigator.connection.saveData)) return;
      var pick = pool[Math.floor(Math.random() * pool.length)];
      var show = function () {
        var img = new Image();
        img.onload = function () {
          var layer = document.createElement("div");
          layer.className = "rac-image rac-wallpaper";
          layer.setAttribute("aria-hidden", "true");
          layer.style.backgroundImage = 'url("' + img.src + '")';
          rac.insertBefore(layer, rac.querySelector(".rac-shade"));
          requestAnimationFrame(function () { requestAnimationFrame(function () { layer.classList.add("is-ready"); }); });
          var credit = rac.querySelector("[data-rac-credit]");
          if (credit && pick.t) {
            credit.textContent = pick.t + (pick.c ? " · " + pick.c : "");
            credit.hidden = false;
          }
        };
        img.src = "/assets/wallpapers/" + encodeURIComponent(pick.f);
      };
      if (document.readyState === "complete") show();
      else window.addEventListener("load", show);  // never compete with the page itself
    })();
  }
  var progress = document.querySelector("[data-progress]");
  var backToTop = document.querySelector("[data-back-to-top]");
  var ticking = false;
  function update() {
    var top = window.scrollY;
    var available = root.scrollHeight - window.innerHeight;
    var ratio = available > 0 ? Math.min(1, Math.max(0, top / available)) : 0;
    if (progress) {
      progress.style.transform = "scaleX(" + ratio + ")";
      progress.setAttribute("aria-valuenow", String(Math.round(ratio * 100)));
    }
    if (backToTop) backToTop.classList.toggle("is-visible", top > 600);
    if (rac && !reduceMotion) rac.style.setProperty("--rac-shift", Math.min(top * 0.08, 42) + "px");
    ticking = false;
  }
  window.addEventListener("scroll", function () {
    if (!ticking) { ticking = true; requestAnimationFrame(update); }
  }, { passive: true });
  window.addEventListener("resize", update);
  update();
  if (backToTop) {
    backToTop.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
    });
  }

  // Table of contents: current section highlight (links are rendered from h2/h3 at build time)
  var tocLinks = Array.prototype.slice.call(document.querySelectorAll("[data-toc] a"));
  var targets = tocLinks.map(function (a) {
    return a.hash ? document.getElementById(decodeURIComponent(a.hash.slice(1))) : null;
  });
  function highlight() {
    var idx = -1;
    for (var i = 0; i < targets.length; i++) {
      if (targets[i] && targets[i].getBoundingClientRect().top <= window.innerHeight * 0.25) idx = i;
    }
    tocLinks.forEach(function (a, i) {
      var active = i === idx;
      a.classList.toggle("is-active", active);
      if (active) a.setAttribute("aria-current", "location"); else a.removeAttribute("aria-current");
    });
  }
  if (tocLinks.length) {
    window.addEventListener("scroll", function () { requestAnimationFrame(highlight); }, { passive: true });
    highlight();
  }

  // Phones: a "Contents" button opens the contents list as a panel (closes on link, Escape or a second tap)
  var tocToggle = document.querySelector("[data-toc-toggle]");
  if (tocToggle) {
    var root = document.documentElement;
    var setToc = function (open) {
      root.classList.toggle("toc-open", open);
      tocToggle.setAttribute("aria-expanded", open ? "true" : "false");
    };
    tocToggle.addEventListener("click", function () { setToc(!root.classList.contains("toc-open")); });
    tocLinks.forEach(function (a) { a.addEventListener("click", function () { setToc(false); }); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") setToc(false); });
  }

  // Contents list: double-click the divider (or press Enter/Space on it) to collapse the list
  // to dots. Hovering or focusing a dot shows its title. The choice is remembered for all pages.
  var handle = document.querySelector("[data-aside-handle]");
  if (handle) {
    var tip = null;
    var syncAside = function () {
      handle.setAttribute("aria-expanded", root.classList.contains("aside-collapsed") ? "false" : "true");
    };
    var toggleAside = function () {
      var collapsed = root.classList.toggle("aside-collapsed");
      store("reader-aside", collapsed ? "collapsed" : "open");
      hideTip();
      syncAside();
    };
    var hideTip = function () { if (tip) tip.hidden = true; };
    var showTip = function (a) {
      if (!root.classList.contains("aside-collapsed")) return;
      if (!tip) {
        tip = document.createElement("div");
        tip.className = "aside-tip";
        tip.setAttribute("aria-hidden", "true");
        document.body.appendChild(tip);
      }
      tip.textContent = a.dataset.title || a.textContent;
      tip.hidden = false;
      var r = a.getBoundingClientRect();
      tip.style.left = (r.right + 10) + "px";
      tip.style.top = (r.top + r.height / 2) + "px";
    };
    syncAside();
    handle.addEventListener("dblclick", function (e) { e.preventDefault(); toggleAside(); });
    handle.addEventListener("click", function (e) { if (e.detail === 0) toggleAside(); }); // keyboard
    var nav = document.querySelector("[data-toc]");
    if (nav) {
      nav.addEventListener("mouseover", function (e) { var a = e.target.closest("a"); if (a) showTip(a); });
      nav.addEventListener("focusin", function (e) { var a = e.target.closest("a"); if (a) showTip(a); });
      nav.addEventListener("mouseleave", hideTip);
      nav.addEventListener("focusout", hideTip);
      nav.addEventListener("scroll", hideTip, { passive: true });
      nav.addEventListener("click", function (e) {
        // On touch screens a tap shows the title as well as jumping to the section
        if (e.target.closest("a")) setTimeout(hideTip, 1500);
      });
    }
  }

  // Reveal on scroll (CSS only hides .reveal elements when the page has the "js" class)
  var reveals = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        e.target.classList.add("is-revealed");
        io.unobserve(e.target);
      });
    }, { threshold: 0.08 });
    reveals.forEach(function (el) { io.observe(el); });
  } else {
    reveals.forEach(function (el) { el.classList.add("is-revealed"); });
  }
})();
