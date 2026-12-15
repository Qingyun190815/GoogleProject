import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname,resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

export const nativeDir = resolve(dirname(fileURLToPath(import.meta.url)), '../../../output/Hisa_KeyRig/native')
export function readRig(path = resolve(nativeDir,'model.json')) {
  const model = JSON.parse(readFileSync(path,'utf8').replace(/^\ufeff/,''))
  assert(model.width > 0 && model.height > 0)
  const parameters = Object.entries(model.parameters).map(([id,p])=>{
    assert(p.min <= p.default && p.default <= p.max && p.min < p.max, id)
    return {...p,id,keys:[...new Set([p.min,p.default,p.max])]}
  })
  const names = new Set()
  for(const {id} of [...parameters,...model.meshes]){
    assert(/^[a-zA-Z_][a-zA-Z0-9_]{0,62}$/.test(id) && !names.has(id),id)
    names.add(id)
  }
  for(const [drawIndex,m] of model.meshes.entries()){
    const n = m.vertices.length
    assert(n>=6 && !(n%2) && n<=65534 && n === m.uvs.length && m.uvs.every(Number.isFinite),m.id)
    assert(m.vertices.every(Number.isFinite),m.id)
    assert(m.indices.length && !(m.indices.length%3) && m.indices.every(i=>Number.isInteger(i)&&i>=0&&i<n/2),m.id)
    m.opacity ??= 1
    m.drawOrder = 450+drawIndex
    m.params ??= {}
    m.maskIds = m.masks ?? (m.mask?[m.mask]:[])
    for(const id of m.maskIds) assert(model.meshes.some(s=>s.id===id),id)
    m.axes = Object.entries(m.params).map(([id,keys])=>{
      const index = parameters.findIndex(p=>p.id===id)
      assert(index>=0,id)
      for(const field of ['min','max']) if(keys[field]) assert(keys[field].length===n && keys[field].every(Number.isFinite),m.id+' '+id)
      return {...parameters[index],index,targets:keys}
    })
    m.count = m.axes.reduce((n,a)=>n*a.keys.length,1)
    assert(m.count<=4096, 'Keyform grid too large for '+m.id)
  }
  return {...model, parameters, dir:dirname(path)}
}

// Cartesian grid of art mesh keyforms, axis zero varying fastest.
export function *forms(m) {
  for(let k=0;k<m.count;k++){
    let key=k,opacity=m.opacity
    const coords=[], xy=m.vertices.slice()
    for(const a of m.axes){
      const c=key%a.keys.length
      key=Math.floor(key/a.keys.length)
      coords.push(c)
      if(a.keys[c]===a.default) continue
      const side=a.keys[c]===a.min?'min':'max', pos=a.targets[side]
      if(pos) for(let j=0;j<xy.length;j++) xy[j]+=pos[j]-m.vertices[j]
      opacity+=(a.targets[side+'Opacity']??m.opacity)-m.opacity
    }
    yield {xy,opacity:Math.max(0,Math.min(1,opacity)),coords}
  }
}
