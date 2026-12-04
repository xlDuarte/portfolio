// Shrink a MetaPerson GLB for the 3D lab: drop the facial blendshapes (never animated there), resize each texture to
// what the figure can show on screen, re-encode as WebP, quantize the vertex data, prune what is left unused.
// usage: node optimize.mjs <in.glb> <out.glb>
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { dedup, prune, quantize, textureCompress } from '@gltf-transform/functions';
import sharp from 'sharp';

const [, , src, dst] = process.argv;
if (!src || !dst) { console.error('usage: node optimize.mjs <in.glb> <out.glb>'); process.exit(2); }

const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const doc = await io.read(src);
const root = doc.getRoot();

// 1. no facial animation in the scene: remove every morph target and its weights
let targets = 0;
for (const mesh of root.listMeshes()) {
  for (const prim of mesh.listPrimitives()) for (const t of prim.listTargets()) { prim.removeTarget(t); t.dispose(); targets++; }
  mesh.setWeights([]);
  if (mesh.getExtras()?.targetNames) mesh.setExtras({});
}

// 2. per-material texture budget (longest side, px): the face and skin get the most, small parts the least
const budget = (mat, slot) => {
  const n = mat.getName();
  const base = /Head/.test(n) ? 1024 : /Body|outfit/.test(n) ? 1024 : /Eyeball|Teeth/.test(n) ? 256 : 256;
  return slot === 'normal' ? Math.max(256, base / 2) : base;
};
const plan = new Map();   // texture → max size wanted by any material that uses it
for (const mat of root.listMaterials()) {
  for (const [slot, tex] of [['base', mat.getBaseColorTexture()], ['normal', mat.getNormalTexture()], ['mr', mat.getMetallicRoughnessTexture()]]) {
    if (!tex) continue;
    plan.set(tex, Math.max(plan.get(tex) ?? 0, budget(mat, slot)));
  }
}
for (const [tex, size] of plan) {
  const img = tex.getImage(); if (!img) continue;
  const meta = await sharp(Buffer.from(img)).metadata();
  if (Math.max(meta.width, meta.height) <= size) continue;
  const out = await sharp(Buffer.from(img)).resize(size, size, { fit: 'inside', kernel: 'lanczos3' }).toBuffer();
  tex.setImage(new Uint8Array(out));
}

await doc.transform(
  prune(),
  dedup(),
  textureCompress({ encoder: sharp, targetFormat: 'webp', quality: 84 }),
  quantize({ quantizePosition: 14, quantizeNormal: 10, quantizeTexcoord: 12 }),
  prune(),
);
await io.write(dst, doc);
console.log(`removed ${targets} morph targets`);
for (const t of root.listTextures()) {
  const m = await sharp(Buffer.from(t.getImage())).metadata();
  console.log(`  ${t.getMimeType()} ${m.width}×${m.height} ${(t.getImage().byteLength / 1024).toFixed(0)} KB`);
}
