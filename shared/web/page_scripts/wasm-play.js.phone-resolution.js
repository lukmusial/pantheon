// The Colosseum on an Android phone or tablet: drawn at 75 % of the canvas instead of the game's 50 %, for steadier edges.
// Edge pixels going back and forth from frame to frame, 7 m and 30 m from the emperor's box, in Chrome with the Android
// profile at 780x360: 732 and 475 at 50 %, 228 and 72 at 75 %, 776 and 215 at 100 %. (Not what made the emperor and his
// guards flicker on a Samsung S25: 2026-12-26.) A phone is limited by its draw calls, not by its pixels.
if (/colosseum/i.test(document.title) && (/Android/.test(navigator.userAgent) || query.get('profile') === 'android')) {
  window.ueExtraArgs = [].concat(window.ueExtraArgs || [], '-ColosseumPercent=75');   // a list: a string counts as one argument
}
// On a touch screen the page has the 3D scene drawn at half the canvas again (ue-max-dpr 1 on a canvas of 2 pixels per CSS
// pixel). ?sharp=1 leaves that out: a sharper picture for four times the pixels
if (query.get('sharp') === '1') {
  const dpr = document.querySelector('meta[name="ue-max-dpr"]');
  if (dpr) dpr.content = '2';
}
