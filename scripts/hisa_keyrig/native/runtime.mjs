// Runtime binding & compact binary emitter using the MIT Stretchy Studio layout.
import {SECTION_LAYOUT, ELEM, COUNT_IDX as C, MOC_VERSION, DEFAULT_OFFSET, ALIGN} from './stretchy/layout.mjs'
import {readRig,forms,nativeDir} from './rig.mjs'
import {writeFileSync,mkdirSync,copyFileSync} from 'node:fs'
import {resolve,dirname} from 'node:path'
import assert from 'node:assert/strict'

function starts(items,prop){
  let n=0
  return items.map(item=>{const offset=n;n+=prop(item);return offset})
}
function compile({width:w,height:h,meshes:ms,parameters:ps}) {
  const n=ms.length, ppu=Math.max(w,h), count=Array(23).fill(0), data={}
  const seq=(n,f=i=>i)=>Array.from({length:n},(_,i)=>f(i))
  const uniform=v=>Array(n).fill(v)
  const allBindings=ms.flatMap(m=>m.axes).sort((a,b)=>a.index-b.index)
  const maskIds=ms.flatMap(m=>m.maskIds.map(id=>ms.findIndex(a=>a.id===id)))
  if(!maskIds.length) maskIds.push(-1)
  const totalForms=ms.reduce((n,m)=>n+m.count,0)
  const xy=new Float32Array(ms.reduce((n,m)=>n+m.vertices.length*m.count,0))
  const xyStart=[],opacities=[],drawOrders=[]
  let offset=0
  for(const m of ms) for(const f of forms(m)){
    xyStart.push(offset)
    opacities.push(f.opacity)
    drawOrders.push(m.drawOrder)
    for(let j=0;j<f.xy.length;j+=2){
      xy[offset++]=(f.xy[j]-w/2)/ppu
      xy[offset++]=(f.xy[j+1]-h/2)/ppu
    }
  }
  const field=(name,props)=>{for(const [key,a] of Object.entries(props)) data[name+'.'+key]=a}
  field('part',{ids:['PartRoot'],keyform_binding_band_indices:[n],keyform_begin_indices:[0],
    keyform_counts:[1],visibles:[1],enables:[1],parent_part_indices:[-1]})
  field('part_keyform',{draw_orders:[500]})
  field('art_mesh',{ids:ms.map(m=>m.id),keyform_binding_band_indices:seq(n),
    keyform_begin_indices:starts(ms,m=>m.count),keyform_counts:ms.map(m=>m.count),
    visibles:uniform(1),enables:uniform(1),parent_part_indices:uniform(0),parent_deformer_indices:uniform(-1),
    texture_indices:uniform(0),drawable_flags:uniform(4),position_index_counts:ms.map(m=>m.vertices.length/2),
    uv_begin_indices:starts(ms,m=>m.uvs.length),position_index_begin_indices:starts(ms,m=>m.indices.length),
    vertex_counts:ms.map(m=>m.indices.length),mask_begin_indices:starts(ms,m=>m.maskIds.length).map((v,i)=>ms[i].maskIds.length?v:0),
    mask_counts:ms.map(m=>m.maskIds.length)})
  const pc=ps.map((p,i)=>allBindings.filter(a=>a.index===i).length)
  field('parameter',{ids:ps.map(p=>p.id),max_values:ps.map(p=>p.max),min_values:ps.map(p=>p.min),
    default_values:ps.map(p=>p.default),repeats:ps.map(()=>0),decimal_places:ps.map(()=>3),
    keyform_binding_begin_indices:starts(pc,n=>n).map((v,i)=>pc[i]?v:0),keyform_binding_counts:pc})
  field('art_mesh_keyform',{opacities,draw_orders:drawOrders,keyform_position_begin_indices:xyStart})
  field('keyform_position',{xys:xy})
  field('keyform_binding_index',{indices:ms.flatMap(m=>m.axes.map(a=>allBindings.indexOf(a)))})
  field('keyform_binding_band',{begin_indices:[...starts(ms,m=>m.axes.length).map((v,i)=>ms[i].axes.length?v:0),0],
    counts:[...ms.map(m=>m.axes.length),0]})
  field('keyform_binding',{keys_begin_indices:starts(allBindings,a=>a.keys.length),keys_counts:allBindings.map(a=>a.keys.length)})
  field('keys',{values:allBindings.flatMap(a=>a.keys)})
  field('uv',{xys:ms.flatMap(m=>m.uvs)})
  field('position_index',{indices:ms.flatMap(m=>m.indices)})
  field('drawable_mask',{art_mesh_indices:maskIds})
  field('draw_order_group',{object_begin_indices:[0],object_counts:[n],object_total_counts:[n],
    min_draw_orders:[1000],max_draw_orders:[200]})
  field('draw_order_group_object',{types:uniform(0),indices:seq(n),group_indices:uniform(-1)})

  count[C.PARTS]=count[C.PART_KEYFORMS]=count[C.DRAW_ORDER_GROUPS]=1
  count[C.ART_MESHES]=count[C.DRAW_ORDER_GROUP_OBJECTS]=n
  count[C.PARAMETERS]=ps.length
  count[C.ART_MESH_KEYFORMS]=totalForms
  count[C.KEYFORM_POSITIONS]=xy.length
  count[C.KEYFORM_BINDING_INDICES]=count[C.KEYFORM_BINDINGS]=allBindings.length
  count[C.KEYFORM_BINDING_BANDS]=n+1
  count[C.KEYS]=data['keys.values'].length
  count[C.UVS]=data['uv.xys'].length
  count[C.POSITION_INDICES]=data['position_index.indices'].length
  count[C.DRAWABLE_MASKS]=maskIds.length
  const align=x=>Math.ceil(x/ALIGN)*ALIGN
  const offsets=[DEFAULT_OFFSET,DEFAULT_OFFSET+128]
  let pos=DEFAULT_OFFSET+192
  for(const [,type,countIdx,alignment] of SECTION_LAYOUT){
    if(alignment)pos=align(pos)
    offsets.push(pos)
    pos+=count[countIdx]*type.size
  }
  while(offsets.length<160) offsets.push(align(pos))
  const out=Buffer.alloc(align(pos)+64)
  out.write('MOC3')
  out[4]=MOC_VERSION.V4_00
  offsets.forEach((v,i)=>out.writeUInt32LE(v,64+i*4))
  count.forEach((v,i)=>out.writeUInt32LE(v,offsets[0]+i*4))
  ;[ppu,w/2,h/2,w,h].forEach((v,i)=>out.writeFloatLE(v,offsets[1]+i*4))
  for(const [i,[name,type,index]] of SECTION_LAYOUT.entries()){
    if(type===ELEM.RUNTIME||!count[index]) continue
    const values=data[name]
    assert.equal(values?.length,count[index],name)
    let off=offsets[i+2]
    for(const v of values){
      if(type===ELEM.STR64)out.write(v,off,63)
      else if(type===ELEM.U8)out.writeUInt8(v,off)
      else if(type===ELEM.I16)out.writeInt16LE(v,off)
      else if(type===ELEM.F32)out.writeFloatLE(v,off)
      else out.writeInt32LE(v,off)
      off+=type.size
    }
  }
  return out
}
const rig=readRig(process.argv[2])
const dest=process.argv[3]||resolve(nativeDir,'Hisa_KeyArt/Hisa_KeyArt.moc3')
mkdirSync(dirname(dest),{recursive:true})
const moc=compile(rig)
writeFileSync(dest,moc)
if(rig.texture)copyFileSync(resolve(rig.dir,rig.texture),resolve(dirname(dest),'texture.png'))
console.log(dest, moc.length,'bytes,',rig.meshes.length,'meshes,',rig.parameters.length,'parameters')
