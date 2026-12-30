(() => {
  const countUrl = "/notifications/count/";
  const updateBadges = (count) => {
    document.querySelectorAll("[data-notification-badge]").forEach((badge) => {
      badge.textContent = count;
      badge.hidden = count === 0;
    });
    document.querySelectorAll("[data-notification-unread-count]").forEach((node) => {
      node.textContent = count;
    });
  };
  const refreshCount = async () => {
    try {
      const response = await fetch(countUrl, {
        credentials: "same-origin",
        headers: { "X-Requested-With": "XMLHttpRequest" },
        cache: "no-store",
      });
      if (response.ok) {
        const data = await response.json();
        updateBadges(Number(data.unread_count || 0));
      }
    } catch (error) {
      // The menu keeps its server-rendered value if polling is unavailable.
    }
  };
  const csrfToken = (form) => form.querySelector("[name=csrfmiddlewaretoken]")?.value || "";
  document.addEventListener("submit", async (event) => {
    const form = event.target.closest("[data-notification-read]");
    if (!form) return;
    event.preventDefault();
    try {
      const response = await fetch(form.action || window.location.href, {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "X-Requested-With": "XMLHttpRequest",
          "X-CSRFToken": csrfToken(form),
        },
        body: new FormData(form),
      });
      if (!response.ok) throw new Error("notification update failed");
      const data = await response.json();
      updateBadges(Number(data.unread_count || 0));
      const card = form.closest("[data-notification-card]");
      if (card) {
        card.classList.remove("is-unread");
        card.classList.add("is-read");
        form.replaceWith(Object.assign(document.createElement("span"), {
          className: "notification-read-label",
          textContent: "✓ Lue à l’instant",
        }));
        const icon = card.querySelector(".notification-card-icon");
        if (icon) {
          icon.classList.remove("unread");
          icon.classList.add("read");
        }
      } else {
        window.location.reload();
      }
    } catch (error) {
      form.submit();
    }
  });
  refreshCount();
  window.setInterval(refreshCount, 15000);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refreshCount();
  });
})();
