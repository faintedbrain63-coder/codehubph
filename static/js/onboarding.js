/* First-login project tutorial: step navigation, auto-open and remembering completion. */
(function () {
  "use strict";

  function init() {
    const modal = document.getElementById("onboarding");
    if (!modal || !window.bootstrap || !window.bootstrap.Modal) return;
    const form = modal.querySelector("[data-onboarding-form]");
    const steps = Array.from(modal.querySelectorAll("[data-onboarding-step]"));
    const back = modal.querySelector("[data-onboarding-back]");
    const next = modal.querySelector("[data-onboarding-next]");
    const last = modal.querySelector("[data-onboarding-last]");
    const progress = modal.querySelector("[data-onboarding-progress]");
    const error = modal.querySelector("[data-onboarding-error]");
    const dialog = window.bootstrap.Modal.getOrCreateInstance(modal);
    const canSave = typeof fetch === "function" && typeof AbortController === "function";
    let current = 0;
    let saved = !modal.hasAttribute("data-onboarding-autostart");
    let saving = null;
    let finishing = false;

    function show(index, focus) {
      current = Math.max(0, Math.min(index, steps.length - 1));
      steps.forEach(function (step, i) { step.hidden = i !== current; });
      back.hidden = current === 0;
      next.hidden = current === steps.length - 1;
      last.hidden = current !== steps.length - 1;
      progress.textContent = "Step " + (current + 1) + " of " + steps.length;
      if (focus) {
        const heading = steps[current].querySelector("h3");
        if (heading) heading.focus();
      }
    }

    function remember() {
      if (saved || !canSave) return Promise.resolve(saved);
      if (saving) return saving;

      const controller = new AbortController();
      const timeout = setTimeout(function () { controller.abort(); }, 10000);
      saving = fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        credentials: "same-origin",
        headers: { "X-Requested-With": "fetch" },
        keepalive: true,
        signal: controller.signal
      }).then(function (response) {
        saved = response.status === 204;
        return saved;
      }, function () {
        return false;
      }).finally(function () {
        clearTimeout(timeout);
        saving = null;
      });
      return saving;
    }

    next.addEventListener("click", function () { show(current + 1, true); });
    back.addEventListener("click", function () { show(current - 1, true); });
    form.addEventListener("submit", async function (event) {
      if (!canSave && !saved) return;
      event.preventDefault();
      if (finishing) return;
      if (saved) {
        dialog.hide();
        return;
      }

      finishing = true;
      if (error) error.hidden = true;
      const loadingButton = event.submitter === last && window.FB ? last : null;
      if (loadingButton) window.FB.setLoading(loadingButton, true);
      const completed = await remember();
      if (loadingButton) window.FB.setLoading(loadingButton, false);
      finishing = false;

      if (completed) dialog.hide();
      else if (error) error.hidden = false;
    });
    modal.addEventListener("hidden.bs.modal", function () { remember(); show(0, false); });
    modal.addEventListener("show.bs.modal", function () {
      if (error) error.hidden = true;
      show(0, false);
    });

    if (!saved) dialog.show();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
