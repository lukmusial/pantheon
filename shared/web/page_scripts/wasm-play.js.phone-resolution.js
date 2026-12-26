// The Colosseum on an Android phone or tablet, and the Pantheon: the 3D scene drawn on the whole canvas (2 pixels per CSS
// pixel), where the page would draw it at half of that (ue-max-dpr 1): four times the pixels, a sharper picture that
// shimmers less. The Colosseum at 75 % of it (the game's own is 50 %); its temporal smoothing no longer shifts the picture
// there (WasmDeviceProfiles.ini [Wasm_Android]), so its sharpness comes from the pixels. A phone is limited by its draw
// calls, not by its pixels: a Samsung S25 had frames to spare (2026-12-26).
// ?sharp=0: half the canvas, for a phone that is slow; ?sharp=1: the whole canvas on any touch screen
{
  const android = /Android/.test(navigator.userAgent) || query.get('profile') === 'android';
  if (android && /colosseum/i.test(document.title)) window.ueExtraArgs = [].concat(window.ueExtraArgs || [], '-ColosseumPercent=75');   // a list: a string counts as one argument
  if (query.get('sharp') === '1' || (android && query.get('sharp') !== '0')) {
    const dpr = document.querySelector('meta[name="ue-max-dpr"]');
    if (dpr) dpr.content = '2';
  }
}
