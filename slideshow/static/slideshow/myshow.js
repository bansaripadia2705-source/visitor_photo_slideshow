(function () {
  "use strict";
  var body = document.body;
  var slides = Array.prototype.slice.call(document.querySelectorAll(".slide"));
  var total = slides.length;
  if (!total) return;

  var seconds = Math.max(2, parseInt(body.dataset.seconds, 10) || 4);
  var MOVE_MS = 950;                                   // keep in step with --move in the CSS
  var root = document.documentElement;
  root.style.setProperty("--sec", seconds + "s");
  root.style.setProperty("--dur", (seconds + 1.5) + "s");   // zoom keeps going while the slide leaves

  var counter = document.getElementById("counter");
  var progress = document.getElementById("progress");
  var dots = Array.prototype.slice.call(document.querySelectorAll(".dot"));
  var playBtn = document.getElementById("play");
  var fsBtn = document.getElementById("fs");
  var stage = document.getElementById("stage");
  var cur = 0, playing = total > 1, idleTimer = null;

  // ---------- loading (only the neighbours are fetched, so long galleries stay light) ----------
  function load(i) {
    var s = slides[(i + total) % total];
    if (s.dataset.loading) return s;
    s.dataset.loading = "1";
    var img = s.querySelector("img"), bg = s.querySelector(".bg"), url = s.dataset.src;
    img.onload = function () {
      bg.style.backgroundImage = "url('" + url + "')";
      s.classList.add("loaded");
      if (s === slides[cur]) body.classList.add("ready");
    };
    img.onerror = function () {                        // e.g. the photo was deleted in another tab
      s.dataset.broken = "1";
      if (s === slides[cur] && total > 1) step(1);
    };
    img.src = url;
    return s;
  }

  // ---------- progress bar drives autoplay: when it finishes, go to the next photo ----------
  function restartProgress() {
    if (!progress) return;
    progress.classList.remove("run");
    void progress.offsetWidth;                         // restart the CSS animation
    if (playing) progress.classList.add("run");
  }
  if (progress) progress.addEventListener("animationend", function () { if (playing) step(1); });

  function activateKenBurns(s, n) {
    s.classList.remove("kb");
    void s.offsetWidth;
    s.classList.toggle("alt", n % 2 === 1);            // zoom in on one photo, out on the next
    s.classList.add("kb");
  }

  function show(n, dir) {
    var inc = load(n), out = slides[cur];
    if (inc === out) return;
    // park the incoming slide on the side it enters from (no animation), then slide everything
    inc.classList.add("no-anim");
    inc.classList.toggle("left", dir < 0);
    void inc.offsetWidth;
    inc.classList.remove("no-anim");

    out.classList.remove("active");
    out.classList.toggle("left", dir > 0);             // going forward: old photo leaves to the left
    out.setAttribute("aria-hidden", "true");
    setTimeout(function () { if (!out.classList.contains("active")) out.classList.remove("kb"); }, MOVE_MS + 100);

    cur = ((n % total) + total) % total;
    inc.classList.remove("left");
    inc.classList.add("active");
    inc.removeAttribute("aria-hidden");
    activateKenBurns(inc, cur);

    if (counter) counter.textContent = (cur + 1) + " / " + total;
    dots.forEach(function (d, i) { d.classList.toggle("on", i === cur); d.setAttribute("aria-selected", i === cur ? "true" : "false"); });
    restartProgress();
    load(cur + 1); load(cur - 1);
  }

  function step(dir) {
    if (total < 2) return;
    var n = cur;
    for (var tries = 0; tries < total; tries++) {      // skip photos that failed to load
      n = (n + dir + total) % total;
      if (!slides[n].dataset.broken) return show(n, dir);
    }
  }

  function jump(n) { if (n !== cur) show(n, n > cur ? 1 : -1); }

  // ---------- play / pause ----------
  function setPlaying(on) {
    playing = on && total > 1;
    body.classList.toggle("paused", !playing);
    playBtn.setAttribute("aria-label", playing ? "Pause slide show" : "Play slide show");
    restartProgress();
    wake();
  }
  playBtn.addEventListener("click", function () { setPlaying(!playing); });
  document.getElementById("prev").addEventListener("click", function () { step(-1); wake(); });
  document.getElementById("next").addEventListener("click", function () { step(1); wake(); });
  dots.forEach(function (d, i) { d.addEventListener("click", function () { jump(i); wake(); }); });

  // don't burn through the show while the tab is hidden
  document.addEventListener("visibilitychange", function () { body.classList.toggle("hold", document.hidden); });

  // ---------- swipe ----------
  var x0 = null, y0 = 0;
  stage.addEventListener("touchstart", function (e) { x0 = e.touches[0].clientX; y0 = e.touches[0].clientY; }, { passive: true });
  stage.addEventListener("touchend", function (e) {
    if (x0 === null) return;
    var dx = e.changedTouches[0].clientX - x0, dy = e.changedTouches[0].clientY - y0;
    x0 = null;
    if (Math.abs(dx) > 45 && Math.abs(dx) > Math.abs(dy) * 1.3) step(dx < 0 ? 1 : -1);
    wake();
  }, { passive: true });

  // ---------- keyboard ----------
  document.addEventListener("keydown", function (e) {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    var k = e.key;
    if (k === "ArrowRight") { step(1); }
    else if (k === "ArrowLeft") { step(-1); }
    else if (k === " " || k === "k") { if (e.target === playBtn) return; e.preventDefault(); setPlaying(!playing); }
    else if (k === "f" || k === "F") { toggleFullscreen(); }
    else if (k === "Escape") { if (!document.fullscreenElement) location.href = body.dataset.back; }
    else return;
    wake();
  });

  // ---------- fullscreen (hidden where the browser can't do it, e.g. iPhone Safari) ----------
  function toggleFullscreen() {
    if (!root.requestFullscreen) return;
    if (document.fullscreenElement) document.exitFullscreen(); else root.requestFullscreen().catch(function () {});
  }
  if (root.requestFullscreen) { fsBtn.hidden = false; fsBtn.addEventListener("click", toggleFullscreen); }

  // ---------- hide the controls while playing so the photos get the whole screen ----------
  function wake() {
    body.classList.remove("idle");
    clearTimeout(idleTimer);
    if (playing) idleTimer = setTimeout(function () { body.classList.add("idle"); }, 3200);
  }
  ["pointermove", "pointerdown"].forEach(function (ev) { document.addEventListener(ev, wake, { passive: true }); });

  // ---------- start ----------
  load(0);
  slides[0].classList.add("active");
  slides[0].removeAttribute("aria-hidden");
  activateKenBurns(slides[0], 0);
  if (dots[0]) dots[0].classList.add("on");
  load(1); load(total - 1);
  // show the stage even if the first photo is slow, then let it fade in when ready
  setTimeout(function () { body.classList.add("ready"); }, 1500);
  setPlaying(total > 1);
  if (total < 2) body.classList.add("paused", "single");
})();
