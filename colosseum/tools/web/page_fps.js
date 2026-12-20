// An init script for the engine's web harness (webrun.py run --init-script page_fps.js): once a second a console line
//     PAGEFPS <seconds since navigation> <frames per second> <worst frame ms>
// from the page's requestAnimationFrame. A Shipping stage writes no frame log, so this is its frame rate; on a
// Development stage compare it with the engine's frame log (result.json frames_v1). Headed Chrome only (headless
// runs requestAnimationFrame at about 15 Hz).
(() => {
  let last = 0, count = 0, worst = 0, start = 0;
  const tick = (t) => {
    if (last) { count++; worst = Math.max(worst, t - last); }
    last = t;
    if (!start) start = t;
    if (t - start >= 1000) {
      console.log('PAGEFPS ' + (t / 1000).toFixed(1) + ' ' + (count * 1000 / (t - start)).toFixed(1) + ' ' + worst.toFixed(1));
      start = t; count = 0; worst = 0;
    }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
})();
