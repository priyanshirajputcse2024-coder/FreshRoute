/* ==========================================================================
   FreshRoute — Core Navigation, Icons & Shared Helpers
   ========================================================================== */

document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }

  const menuToggle = document.getElementById("menuToggle");
  const navCollapse = document.getElementById("navCollapse");

  if (menuToggle && navCollapse) {
    menuToggle.addEventListener("click", () => {
      const isOpen = navCollapse.classList.toggle("open");
      menuToggle.setAttribute("aria-expanded", String(isOpen));
    });

    navCollapse.querySelectorAll("a, button").forEach((item) => {
      item.addEventListener("click", () => {
        if (window.innerWidth < 992) {
          navCollapse.classList.remove("open");
          menuToggle.setAttribute("aria-expanded", "false");
        }
      });
    });
  }
});
