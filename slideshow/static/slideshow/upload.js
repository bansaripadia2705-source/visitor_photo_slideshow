// Progressive enhancement only: the form works without this script.
// Shows thumbnails of the chosen files and stops double-submits while uploading.
(function () {
  "use strict";
  var input = document.getElementById("id_photos");
  var list = document.getElementById("previews");
  var count = document.getElementById("count");
  var form = document.getElementById("upload-form");
  var submit = document.getElementById("submit");
  var drop = document.getElementById("drop");
  if (!input || !form) return;
  var urls = [];

  function render() {
    urls.forEach(URL.revokeObjectURL);
    urls = [];
    list.textContent = "";
    var files = Array.prototype.slice.call(input.files);
    files.slice(0, 9).forEach(function (f) {
      var li = document.createElement("li"), img = document.createElement("img");
      var u = URL.createObjectURL(f); urls.push(u);
      img.src = u; img.alt = ""; li.appendChild(img); list.appendChild(li);
    });
    count.textContent = files.length ? files.length + (files.length === 1 ? " photo selected" : " photos selected") : "";
  }

  input.addEventListener("change", render);
  ["dragenter", "dragover"].forEach(function (e) { drop.addEventListener(e, function () { drop.classList.add("drag"); }); });
  ["dragleave", "drop"].forEach(function (e) { drop.addEventListener(e, function () { drop.classList.remove("drag"); }); });
  form.addEventListener("submit", function () {
    submit.disabled = true; submit.textContent = "Uploading…";
  });
  window.addEventListener("pageshow", function () { submit.disabled = false; submit.textContent = "Show on screen"; });
})();
