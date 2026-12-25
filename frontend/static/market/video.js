'use strict';

/* ============================================================
   Variant Swatches
   Syncs color/demo swatch buttons with the variant <select>
   and updates the main gallery image when a variant changes.
   ============================================================ */

const swatches = [...document.querySelectorAll('button[data-demo-color]')];
const chooser = document.querySelector('.order-form select[name="variant"]');
const galleryImage = document.querySelector('[data-gallery-main]');

if (swatches.length && chooser && galleryImage) {
  /**
   * Find the select option that matches a given swatch button
   * by demo color. Returns undefined if no enabled match exists.
   */
  const findChoice = (button) =>
    [...chooser.options].find(
      (option) =>
        option.dataset.demoColor === button.dataset.demoColor && !option.disabled
    );

  /**
   * Reflect the currently selected variant onto all swatches:
   * - Mark the matching swatch as pressed (aria-pressed="true")
   * - Update the main gallery image + its link to the swatch image
   */
  const updateSwatches = () => {
    const color = chooser.selectedOptions[0]?.dataset.demoColor;

    for (const button of swatches) {
      const selected = color === button.dataset.demoColor;
      button.setAttribute('aria-pressed', String(selected));

      if (selected) {
        galleryImage.src = button.dataset.image;
        galleryImage.closest('a').href = button.dataset.image;
      }
    }
  };

  /* ---------- Wire Each Swatch Button ---------- */
  for (const button of swatches) {
    const choice = findChoice(button);

    // Disable swatches whose matching variant is unavailable
    button.disabled = !choice;

    button.addEventListener('click', () => {
      chooser.value = choice.value;
      chooser.dispatchEvent(new Event('change'));
    });
  }

  /* ---------- React to Variant Changes ---------- */
  chooser.addEventListener('change', updateSwatches);

  // Initial sync on page load
  updateSwatches();
}