document.addEventListener("submit", function (event) {
  const form = event.target;
  if (!(form instanceof HTMLFormElement)) return;

  const message = form.dataset.confirm;
  if (message && !window.confirm(message)) {
    event.preventDefault();
    return;
  }

  const submitter = event.submitter;
  if (submitter instanceof HTMLButtonElement && submitter.type === "submit") {
    window.setTimeout(function () {
      submitter.disabled = true;
      submitter.dataset.originalText = submitter.textContent;
      submitter.textContent = "Please wait…";
    }, 0);
  }
});
