
/* =====================================================
   FRESHROUTE - MAIN JAVASCRIPT
   Navbar + Interactive Effects
===================================================== */


/* ---------- NAVBAR ELEMENTS ---------- */

document.addEventListener("DOMContentLoaded", () => {
  const menuToggle = document.getElementById("menuToggle");
  const navPill = document.getElementById("navPill");

  if (menuToggle && navPill) {
    menuToggle.addEventListener("click", () => {
      const isOpen = navPill.classList.toggle("open");
      menuToggle.classList.toggle("open", isOpen);
      menuToggle.setAttribute("aria-expanded", String(isOpen));
    });

    navPill.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", () => {
        navPill.classList.remove("open");
        menuToggle.classList.remove("open");
        menuToggle.setAttribute("aria-expanded", "false");
      });
    });
  }

  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const glassElements = document.querySelectorAll(".liquid-glass, .glass-row");

  glassElements.forEach((el) => {
    let rafId = null;

    el.addEventListener("pointermove", (e) => {
      if (e.pointerType !== "mouse") return;

      const rect = el.getBoundingClientRect();
      const relX = (e.clientX - rect.left) / rect.width;   // 0 to 1
      const relY = (e.clientY - rect.top) / rect.height;   // 0 to 1
      const normX = relX - 0.5;                            // -0.5 to 0.5
      const normY = relY - 0.5;                            // -0.5 to 0.5

      if (rafId) cancelAnimationFrame(rafId);
      rafId = requestAnimationFrame(() => {
        // Move glass light sheen with pointer
        el.style.setProperty("--mx", `${(relX * 100).toFixed(1)}%`);
        el.style.setProperty("--my", `${(relY * 100).toFixed(1)}%`);

        // Subtle elastic stretch & 3D tilt
        const isLargeCard = el.offsetWidth > 450;
        const tiltStrength = isLargeCard ? 2.2 : 5.5;
        const stretchX = 1 + Math.abs(normX) * 0.016;
        const stretchY = 1 + Math.abs(normY) * 0.016;

        el.style.transition = "transform 110ms ease-out";
        el.style.transform = `
          perspective(950px)
          translateY(-4px)
          rotateX(${(-normY * tiltStrength).toFixed(2)}deg)
          rotateY(${(normX * tiltStrength).toFixed(2)}deg)
          scale(${stretchX.toFixed(4)}, ${stretchY.toFixed(4)})
        `;
      });
    });

    el.addEventListener("pointerleave", () => {
      if (rafId) cancelAnimationFrame(rafId);
      // Elastic overshoot snap-back
      el.style.transition = "transform 540ms cubic-bezier(0.22, 1.42, 0.36, 1)";
      el.style.transform = "";
      el.style.removeProperty("--mx");
      el.style.removeProperty("--my");
    });

    el.addEventListener("pointerdown", () => {
      el.style.transition = "transform 100ms cubic-bezier(0.3, 0.7, 0.2, 1)";
      el.style.transform = "scale(0.975, 0.965)";
    });

    el.addEventListener("pointerup", () => {
      el.style.transition = "transform 520ms cubic-bezier(0.22, 1.42, 0.36, 1)";
      el.style.transform = "translateY(-3px) scale(1.01)";
    });
  });
});