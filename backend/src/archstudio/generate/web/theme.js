// Runs before the first paint, so a chosen theme never flashes.
(function () {
  var saved = null;
  try {
    saved = localStorage.getItem('arch-theme');
  } catch (e) {
    console.warn('No stored theme:', e.message);
  }
  document.documentElement.dataset.theme = saved === 'light' || saved === 'dark' ? saved : 'auto';
})();
