(() => {
  function init() {
    document.querySelectorAll('.support-chat .chat-thread').forEach(thread => {
      const rows = Array.from(thread.querySelectorAll(':scope > .chat-row'));
      if (!rows.length) return;
      let first = true;
      function fit() {
        const atBottom = thread.scrollHeight - thread.clientHeight - thread.scrollTop < 8;
        const css = getComputedStyle(thread);
        const last = rows.slice(-3);
        const height = last.reduce((sum, row) => sum + row.getBoundingClientRect().height, 0)
          + (last.length - 1) * (parseFloat(css.rowGap) || 0)
          + parseFloat(css.paddingTop) + parseFloat(css.paddingBottom);
        thread.style.maxHeight = Math.ceil(Math.min(height, Math.max(240, window.innerHeight * 0.65))) + 'px';
        if (first || atBottom) thread.scrollTop = thread.scrollHeight;
        first = false;
      }
      fit();
      if ('ResizeObserver' in window) {
        const observer = new ResizeObserver(fit);
        rows.slice(-3).forEach(row => observer.observe(row));
      }
      window.addEventListener('resize', fit);
      window.addEventListener('pageshow', fit);
      if (document.fonts) document.fonts.ready.then(fit);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
