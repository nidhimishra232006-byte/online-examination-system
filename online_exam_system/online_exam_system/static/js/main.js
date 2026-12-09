// Small site-wide helpers
document.addEventListener("DOMContentLoaded", function () {
  // Ask for confirmation before submitting any form that has data-confirm="..."
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (!confirm(form.dataset.confirm)) e.preventDefault();
    });
  });
  // Animated counters on the admin dashboard
  document.querySelectorAll(".count").forEach(function (el) {
    var target = parseInt(el.dataset.to, 10) || 0, n = 0;
    var step = Math.max(1, Math.ceil(target / 30));
    var t = setInterval(function () {
      n = Math.min(target, n + step); el.textContent = n;
      if (n >= target) clearInterval(t);
    }, 30);
  });
  // Auto-hide flash messages
  setTimeout(function () {
    document.querySelectorAll(".flash-area .alert").forEach(function (a) { a.classList.remove("show"); });
  }, 5000);
});
