// Runs before the first paint, so a saved theme never flashes. It is a file because the
// content security policy allows no inline script.
(function () {
  var saved = null;
  try {
    saved = localStorage.getItem('arch-theme');
  } catch (e) {
    console.warn('No stored theme:', e.message);
  }
  document.documentElement.dataset.theme = saved === 'light' || saved === 'dark' ? saved : 'auto';
})();
