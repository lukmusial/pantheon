// Android: moving figures flickered (the Colosseum's emperor, guards and gladiators; Samsung S25, 2026-12-26). The renderer
// draws depth first and then colours only the pixels whose depth is equal to the last bit (depthCompare 'equal', no depth
// write). A moving figure's depth comes from the velocity pass, another vertex shader than the colour pass's; where a GPU
// rounds the two differently, the figure's pixels fail the test, others each frame. Here such a pipeline takes depth equal
// or nearer (the engine's depth is reversed: greater), drawn nearer by 256 of the depth's last digits (3e-5 of the distance:
// about 1 mm at 30 m). Only for figures with a skeleton (their vertex shader reads bones): the crowd's cards and other
// cut-out materials need the exact test, which is what leaves out their empty parts (loosened, those came out black).
// ?strictdepth=1 leaves the test as the engine set it.
(() => {
  const q = new URLSearchParams(location.search);
  if (!self.GPUDevice || q.get('strictdepth') === '1') return;
  if (!/Android/.test(navigator.userAgent) && q.get('strictdepth') !== '0') return;
  const seen = self.ueDepthEqual = { pipelines: 0 };
  const skinned = new WeakSet(), makeModule = GPUDevice.prototype.createShaderModule;
  GPUDevice.prototype.createShaderModule = function (d) {
    const made = makeModule.call(this, d);
    if (/bone/i.test(d.code)) skinned.add(made);
    return made;
  };
  const loosen = (d) => {
    const z = d.depthStencil;
    if (!z || z.depthCompare !== 'equal' || z.depthWriteEnabled || !d.fragment || !skinned.has(d.vertex.module)) return d;
    seen.pipelines++;
    return { ...d, depthStencil: { ...z, depthCompare: 'greater-equal', depthBias: (z.depthBias || 0) + 256, depthBiasSlopeScale: (z.depthBiasSlopeScale || 0) + 0.05 } };
  };
  for (const name of ['createRenderPipeline', 'createRenderPipelineAsync']) {
    const make = GPUDevice.prototype[name];
    GPUDevice.prototype[name] = function (d) { return make.call(this, loosen(d)); };
  }
  console.log('PAGE DEPTH figures take a small tolerance');
})();
