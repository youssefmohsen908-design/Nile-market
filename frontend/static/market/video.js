'use strict';

const swatches = [...document.querySelectorAll('button[data-demo-color]')];
const chooser = document.querySelector('.order-form select[name=variant]');
const galleryImage = document.querySelector('[data-gallery-main]');

if (swatches.length && chooser && galleryImage) {
  const findChoice = button => [...chooser.options].find(
    option => option.dataset.demoColor === button.dataset.demoColor && !option.disabled
  );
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
  for (const button of swatches) {
    const choice = findChoice(button);
    button.disabled = !choice;
    button.addEventListener('click', () => {
      chooser.value = choice.value;
      chooser.dispatchEvent(new Event('change'));
    });
  }
  chooser.addEventListener('change', updateSwatches);
  updateSwatches();
}
