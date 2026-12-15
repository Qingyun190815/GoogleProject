// Build the editable project from original, local, unpremultiplied PNG layers.
// The runtime atlas UVs are unwrapped per layer for the editor's model-image mode.
import assert from 'node:assert/strict'
import {readFileSync, writeFileSync, mkdirSync, existsSync} from 'node:fs'
import {resolve, dirname} from 'node:path'
import {readRig,nativeDir} from './rig.mjs'
import {generateCmo3} from './stretchy/cmo.mjs'

function group(id) {
  if(/^(Loafer|Leg)/.test(id))return 'Legs'
  if(/^(L_|SleeveL)/.test(id))return 'ArmL'
  if(/^(R_|SleeveR)/.test(id))return 'ArmR'
  if(/^(Bob|Bangs|Tail|Band)/.test(id))return 'Hair'
  if(/^(Iris|White|Closed|Brow|Lash)/.test(id))return 'Eyes'
  if(/^(Skin|Blush|Mouth|Neck)/.test(id))return 'Face'
  if(/^(Skirt)/.test(id))return 'Skirt'
  return 'Uniform'
}
function dimension(buf) {
  assert.equal(buf.toString('ascii',1,4),'PNG')
  return [buf.readUInt32BE(16),buf.readUInt32BE(20)]
}
const model=readRig(process.argv[2])
model.atlas=readFileSync(resolve(model.dir,model.texture))
const atlas=dimension(model.atlas)
const physics=resolve(model.dir,'Hisa_KeyArt/Hisa_KeyArt.physics3.json')
if(existsSync(physics)) model.physics=JSON.parse(readFileSync(physics,'utf8').replace(/^\ufeff/,''))
model.modelName='Hisa_KeyArt'
for(const m of model.meshes) {
  m.name=m.id
  m.parentGroupId=group(m.id)
  m.pngData=readFileSync(resolve(model.dir,m.png))
  assert.deepEqual(dimension(m.pngData),m.rect.slice(2),m.id)
  // Preserve the vertex-to-texture position independently of the rest pose.
  // The shirt's neutral mesh has a non-linear vertical stretch.
  m.localUvs=m.uvs.map((v,i)=>(v*atlas[i%2]-m.rect[i%2])/m.rect[2+i%2])
  m.texturePositions=m.localUvs.map((v,i)=>m.bounds[i%2]+v*m.bounds[2+i%2])
}
model.groups=[...new Set(model.meshes.map(m=>m.parentGroupId))].map(id=>({id,name:id}))
const {cmo3,xmlStr}=await generateCmo3(model)
assert(!/xs.ref="undefined"|\bNaN\b|Infinity/.test(xmlStr))
const path=process.argv[3]||resolve(nativeDir,'../project/Hisa_KeyArt.cmo3')
mkdirSync(dirname(path),{recursive:true})
writeFileSync(path,cmo3)
console.log(path,cmo3.length,'bytes,',model.meshes.length,'meshes,',model.meshes.reduce((n,m)=>n+m.count,0),'keyforms')
