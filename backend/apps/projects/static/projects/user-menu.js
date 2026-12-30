(function () {
  "use strict";
  function close(menu) {
    var panel = menu.querySelector("[data-user-menu-panel]");
    var toggle = menu.querySelector("[data-user-menu-toggle]");
    if (!panel || !toggle) return;
    panel.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
  }
  function open(menu) {
    var panel = menu.querySelector("[data-user-menu-panel]");
    var toggle = menu.querySelector("[data-user-menu-toggle]");
    if (!panel || !toggle) return;
    panel.hidden = false;
    toggle.setAttribute("aria-expanded", "true");
  }
  function bind() {
    document.querySelectorAll("[data-user-menu]").forEach(function (menu) {
      var toggle = menu.querySelector("[data-user-menu-toggle]");
      if (!toggle) return;
      toggle.addEventListener('click', function (event) {
        event.stopPropagation();
        var panel = menu.querySelector("[data-user-menu-panel]");
        if (panel && panel.hidden) open(menu); else close(menu);
      });
      menu.addEventListener('click', function (event) { event.stopPropagation(); });
    });
    document.addEventListener('click', function () {
      document.querySelectorAll("[data-user-menu]").forEach(close);
    });
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') document.querySelectorAll('[data-user-menu]').forEach(close);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bind);
  else bind();
}());
