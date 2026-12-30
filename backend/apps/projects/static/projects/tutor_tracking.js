(() => {
  const csrfToken = (form) => form.querySelector("[name=csrfmiddlewaretoken]")?.value || "";
  const messageBox = document.querySelector("[data-tutor-inline-message]");

  const showMessage = (message, ok) => {
    if (!messageBox) return;
    messageBox.hidden = false;
    messageBox.textContent = message;
    messageBox.classList.toggle("is-success", ok);
    messageBox.classList.toggle("is-error", !ok);
  };

  document.addEventListener("submit", async (event) => {
    const form = event.target.closest("form[data-tutor-inline-save]");
    if (!form) return;
    event.preventDefault();
    const meeting = form.closest("details");
    if (meeting) meeting.open = true;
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
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.message || "Enregistrement impossible.");
      showMessage(data.message, true);
    } catch (error) {
      showMessage(error.message || "Enregistrement impossible.", false);
      form.submit();
    }
  });
})();
