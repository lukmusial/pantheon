// Safari's WebGPU checks an indirect draw into one scratch record per argument buffer, so draws that share a buffer can
// read each other's arguments: seen as draws that stall the GPU until Safari stops it (27.2, 2026-12-25). Unreal
// keeps all of a frame's arguments in one buffer. Here every indirect draw gets an argument buffer of its own: a render
// pass goes into a command encoder of its own, with the copies of its draws' arguments in another one submitted before it.
(() => {
  if (!self.GPUDevice || self.ueIndirectShim) return;
  // WebKit only: Safari and every iOS browser (Chrome's CriOS there names no Chrome/)
  if (!/AppleWebKit/.test(navigator.userAgent) || /Chrome\/|Chromium\//.test(navigator.userAgent)) return;
  const S = self.ueIndirectShim = { draws: 0, passes: 0 };
  const D = GPUDevice.prototype, E = GPUCommandEncoder.prototype, R = GPURenderPassEncoder.prototype, Q = GPUQueue.prototype;
  const createEncoder = D.createCommandEncoder, createBuffer = D.createBuffer, finish = E.finish, copy = E.copyBufferToBuffer;
  const beginRender = E.beginRenderPass, submit = Q.submit;
  const state = new WeakMap(), pass = new WeakMap(), parts = new WeakMap(), pool = [];
  let used = 0;
  D.createCommandEncoder = function (d) {
    const e = createEncoder.call(this, d);
    state.set(e, { device: this, current: e, done: [] });
    return e;
  };
  for (const name of ['beginComputePass', 'clearBuffer', 'copyBufferToBuffer', 'copyBufferToTexture', 'copyTextureToBuffer', 'copyTextureToTexture', 'resolveQuerySet', 'writeTimestamp']) {
    const f = E[name];
    if (f) E[name] = function (...a) { const s = state.get(this); return f.apply(s ? s.current : this, a); };
  }
  // a debug group may not span the encoders
  for (const name of ['pushDebugGroup', 'popDebugGroup', 'insertDebugMarker']) E[name] = function () {};
  E.beginRenderPass = function (d) {
    const s = state.get(this);
    if (!s) return beginRender.call(this, d);
    if (!d.depthStencilAttachment) return beginRender.call(s.current, d);
    s.done.push(s.current);
    s.current = createEncoder.call(s.device);
    const p = beginRender.call(s.current, d);
    pass.set(p, { s, at: s.done.length, copies: null });
    S.passes++;
    return p;
  };
  const own = (p, buffer, offset, size) => {
    const i = pass.get(p);
    if (!i) return null;
    if (!i.copies) { i.copies = createEncoder.call(i.s.device); i.s.done.push(i.copies); }
    let b = pool[used];
    if (!b) b = pool[used] = createBuffer.call(i.s.device, { size: 32, usage: GPUBufferUsage.INDIRECT | GPUBufferUsage.COPY_DST });
    used++; S.draws++;
    copy.call(i.copies, buffer, offset, b, 0, size);
    return b;
  };
  for (const [name, size] of [['drawIndexedIndirect', 20], ['drawIndirect', 16]]) {
    const f = R[name];
    R[name] = function (buffer, offset) { const b = own(this, buffer, offset, size); return b ? f.call(this, b, 0) : f.call(this, buffer, offset); };
  }
  E.finish = function (d) {
    const s = state.get(this);
    if (!s) return finish.call(this, d);
    const list = s.done.map((e) => finish.call(e)), last = finish.call(s.current, d);
    if (list.length) parts.set(last, list);
    state.delete(this);
    return last;
  };
  Q.submit = function (buffers) {
    const all = [];
    for (const b of buffers) { const p = parts.get(b); if (p) all.push(...p); all.push(b); }
    submit.call(this, all);
    used = 0;
  };
})();
