(function () {
  "use strict";

  // Prevent browser history stacking when toggling between / and /doctor.
  document.addEventListener("click", (e) => {
    const link = e.target.closest("a[data-replace-nav]");
    if (!link) return;
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    window.location.replace(link.href);
  });
})();
