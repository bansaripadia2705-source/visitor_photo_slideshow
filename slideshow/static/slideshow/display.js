(function () {
  "use strict";
  var body = document.body;
  var nextUrl = body.dataset.nextUrl, statusUrl = body.dataset.statusUrl;
  var cards = [document.getElementById("card-a"), document.getElementById("card-b")];
  var idle = document.getElementById("idle");
  var front = 0, timer = null, currentKind = null, shownAt = 0;

  function get(url) {
    return fetch(url, { credentials: "same-origin", cache: "no-store" });
  }

  function show(d) {
    return new Promise(function (resolve) {
      var back = cards[1 - front], old = cards[front], pre = new Image();
      pre.onload = function () {
        back.querySelector("img").src = pre.src;
        back.querySelector("figcaption").textContent = d.caption; // textContent: names are never parsed as HTML
        back.style.setProperty("--tilt", (Math.random() * 4 - 2).toFixed(1) + "deg");
        back.classList.add("on");
        old.classList.remove("on");
        front = 1 - front;
        idle.style.display = "none";
        currentKind = d.kind; shownAt = Date.now();
        resolve(true);
      };
      pre.onerror = function () { resolve(false); }; // photo was deleted meanwhile: skip it
      pre.src = d.url;
    });
  }

  function showIdle() {
    cards.forEach(function (c) { c.classList.remove("on"); });
    idle.style.display = "flex";
    currentKind = null;
  }

  function next() {
    clearTimeout(timer);
    get(nextUrl).then(function (r) {
      if (r.status === 403) { document.body.textContent = "Display not authorised. Re-open with ?key=..."; throw 0; }
      return r.json();
    }).then(function (d) {
      if (d.empty) { showIdle(); timer = setTimeout(next, d.retry_after * 1000); return; }
      return show(d).then(function (ok) {
        timer = setTimeout(next, ok ? d.duration * 1000 : 200);
      });
    }).catch(function (e) { if (e !== 0) timer = setTimeout(next, 5000); });
  }

  // "As soon as an upload completes": if only a filler (gallery) slide is on screen
  // and something new is waiting, cut to it instead of waiting out the timer.
  setInterval(function () {
    if (currentKind !== "gallery" || Date.now() - shownAt < 2000) return;
    get(statusUrl).then(function (r) { return r.json(); }).then(function (s) {
      if (s.pending > 0) next();
    }).catch(function () {});
  }, 2000);

  next();
})();
