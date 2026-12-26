// Finding a fault on a phone nobody can plug in, by links:
//   ?stats=1         frames a second, the slowest frame of the last second, the GPU and the canvas, in a corner
//   ?try=<name>[,<name>]  one thing drawn another way (needs the game's -MonumentsCVars, MonumentsVisitor.cpp)
{
  const TRIES = {
    skincache: 'r.SkinCache.Mode:1',              // as before 2026-12-26: figures skinned by compute
    // phones read r.Mobile.AntiAliasing: r.AntiAliasingMethod, which these set until 2026-12-26, does nothing there
    noaa: 'r.Mobile.AntiAliasing:0',              // no temporal smoothing (nor its frame to frame jitter)
    fxaa: 'r.Mobile.AntiAliasing:1',
    shift: 'r.TemporalAASamples:8+r.TemporalAA.Upsampling:1',   // the shift from frame to frame again, as before 2026-12-26
    msaa: 'r.Mobile.AntiAliasing:3',              // steady figures, but the far crowd sparkles while walking
    noshadow: 'r.ShadowQuality:0',
    noao: 'r.Mobile.AmbientOcclusionQuality:0',
    noocclusion: 'r.AllowOcclusionQueries:0',     // nothing hidden by last frame's test
    full: 'r.ScreenPercentage:100',
  };
  const wanted = (query.get('try') || '').split(',').map((n) => n.trim());
  const cvars = wanted.filter((n) => Object.hasOwn(TRIES, n)).map((n) => TRIES[n]);
  const extra = [];
  if (cvars.length) extra.push('-MonumentsCVars=' + cvars.join('+'));
  if (wanted.includes('lod1')) extra.push('-ColosseumFigureLOD=1');   // the figures' finest mesh at any distance
  if (wanted.includes('lod3')) extra.push('-ColosseumFigureLOD=3');
  if (extra.length) window.ueExtraArgs = [].concat(window.ueExtraArgs || [], extra);

  if (query.get('stats') === '1' && window.GPUCanvasContext) {
    const box = document.createElement('div');
    box.id = 'phone-stats';
    box.style.cssText = 'position:fixed;left:calc(8px + env(safe-area-inset-left));top:calc(60px + env(safe-area-inset-top));z-index:4;pointer-events:none;'
      + 'padding:6px 9px;border-radius:8px;background:#000b;color:#fff;font:600 13px/1.35 ui-monospace,monospace;white-space:pre';
    document.body.appendChild(box);
    const get = GPUCanvasContext.prototype.getCurrentTexture, times = [];
    // the engine may ask for the canvas more than once a frame: one count an animation frame
    let drawn = false, gpu = '';
    GPUCanvasContext.prototype.getCurrentTexture = function () { drawn = true; return get.call(this); };
    const frame = (now) => { if (drawn) { times.push(now); drawn = false; } requestAnimationFrame(frame); };
    requestAnimationFrame(frame);
    navigator.gpu && navigator.gpu.requestAdapter().then((a) => { const i = (a && a.info) || {}; gpu = [i.vendor, i.architecture, i.description].filter(Boolean).join(' '); });
    setInterval(() => {
      const now = performance.now();
      while (times.length && times[0] < now - 1000) times.shift();
      const worst = times.slice(1).reduce((m, t, i) => Math.max(m, t - times[i]), 0), c = $('canvas');
      box.textContent = times.length + ' fps, slowest ' + Math.round(worst) + ' ms\n' + gpu + '\n' + c.width + ' x ' + c.height + (cvars.length || extra.length ? '\ntry: ' + wanted.join(', ') : '');
    }, 500);
  }
}
