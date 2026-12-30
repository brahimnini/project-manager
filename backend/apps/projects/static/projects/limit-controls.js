(function () {
  "use strict";
  function sync(toggle) {
    var target = document.getElementById(toggle.getAttribute("data-limit-target"));
    if (!target) return;
    target.disabled = !toggle.checked;
    target.setAttribute("aria-disabled", toggle.checked ? "false" : "true");
    var group = toggle.closest("[data-limit-control]");
    if (group) group.classList.toggle("is-enabled", toggle.checked);
  }
  function bind() {
    document.querySelectorAll("input.limit-toggle").forEach(function (toggle) {
      sync(toggle);
      toggle.addEventListener("change", function () { sync(toggle); });
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bind);
  else bind();
}());
