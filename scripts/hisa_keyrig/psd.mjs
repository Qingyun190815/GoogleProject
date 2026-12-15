// Run after bake.mjs. Regenerate solely from the armature and native textures:
// node scripts/hisa_keyrig/psd.mjs
import {execFileSync} from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import {fileURLToPath,pathToFileURL} from 'node:url'
import {browser} from './bake.mjs'

const here=path.dirname(fileURLToPath(import.meta.url))
const output=path.resolve(here,'../../output/Hisa_KeyRig')
const native=path.join(output,'native')
const project=path.join(output,'project'),review=path.join(output,'review')
for (const dir of [project,review]) fs.mkdirSync(dir,{recursive:true})
const model=JSON.parse(fs.readFileSync(path.join(native,'model.json'),'utf8'))
const meshes=model.meshes.map(m=>({
  id:m.id,mask:m.mask,opacity:m.opacity,indices:m.indices,uvs:m.uvs,rect:m.rect,
  // At rest the open mouth has zero opacity and is compressed to one third
  // of its height. Store it at its open key so an artist can toggle it on.
  vertices:m.id==='MouthOpen' ? m.params.ParamMouthOpenY.max : m.vertices,
  url:pathToFileURL(path.join(native,m.png)).href
}))

// Render every triangle in its own layer, using the actual bind vertices.
// A bounds-only blit would flatten the change of slope at the shirt hem.
async function render({width,height,meshes}) {
  function surface(w,h){
    const c=document.createElement('canvas')
    c.width=w;c.height=h
    return c
  }
  const atlas=document.querySelector('img')
  await atlas.decode()
  const merged=surface(width,height),composite=merged.getContext('2d')
  const canvas=surface(1,1)
  const gl=canvas.getContext('webgl2',{alpha:true,antialias:false,premultipliedAlpha:true})
  if(!gl)throw Error('WebGL 2 unavailable')
  const program=gl.createProgram()
  function shader(type,text) {
    const shader=gl.createShader(type)
    gl.shaderSource(shader,text)
    gl.compileShader(shader)
    if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader))
    gl.attachShader(program,shader)
  }
  shader(gl.VERTEX_SHADER,`#version 300 es
    layout(location=0) in vec2 position;
    layout(location=1) in vec2 uv;
    uniform vec4 box;
    uniform vec4 rect;
    uniform vec2 atlasSize;
    out vec2 localUV;
    void main(){
      vec2 screen=(position-box.xy)/box.zw;
      gl_Position=vec4(screen*vec2(2.,-2.)+vec2(-1.,1.),0.,1.);
      localUV=(uv*atlasSize-rect.xy)/rect.zw;
    }`)
  shader(gl.FRAGMENT_SHADER,`#version 300 es
    precision highp float;
    in vec2 localUV;
    uniform sampler2D part;
    out vec4 color;
    void main(){color=texture(part,localUV);}`)
  gl.linkProgram(program)
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program))
  gl.useProgram(program)
  gl.uniform2f(gl.getUniformLocation(program,'atlasSize'),atlas.naturalWidth,atlas.naturalHeight)
  const bounds=gl.getUniformLocation(program,'box'),rect=gl.getUniformLocation(program,'rect')
  const attributes=[0,1].map(i=>{
    const b=gl.createBuffer()
    gl.bindBuffer(gl.ARRAY_BUFFER,b)
    gl.enableVertexAttribArray(i)
    gl.vertexAttribPointer(i,2,gl.FLOAT,false,0,0)
    return b
  })
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,gl.createBuffer())
  gl.bindTexture(gl.TEXTURE_2D,gl.createTexture())
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR)
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR)
  for (const dim of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])
    gl.texParameteri(gl.TEXTURE_2D,dim,gl.CLAMP_TO_EDGE)
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true)
  const layers=[],masks=new Map(),maskNames=new Set(meshes.map(m=>m.mask).filter(Boolean))
  for(const m of meshes){
    const image=new Image()
    image.src=m.url
    await image.decode()
    if(image.width!==m.rect[2]||image.height!==m.rect[3])throw Error('Stale part '+m.id)
    const xs=m.vertices.filter((_,i)=>!(i%2)),ys=m.vertices.filter((_,i)=>i%2)
    const x=Math.floor(Math.min(...xs)),y=Math.floor(Math.min(...ys))
    const w=Math.ceil(Math.max(...xs))-x,h=Math.ceil(Math.max(...ys))-y
    canvas.width=w;canvas.height=h
    gl.viewport(0,0,w,h)
    gl.uniform4f(bounds,x,y,w,h)
    gl.uniform4fv(rect,m.rect)
    for(const [i,values] of [m.vertices,m.uvs].entries()){
      gl.bindBuffer(gl.ARRAY_BUFFER,attributes[i])
      gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(values),gl.STREAM_DRAW)
    }
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(m.indices),gl.STREAM_DRAW)
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,image)
    gl.clear(gl.COLOR_BUFFER_BIT)
    gl.drawElements(gl.TRIANGLES,m.indices.length,gl.UNSIGNED_SHORT,0)
    if(gl.getError()!==gl.NO_ERROR)throw Error('Projection failed for '+m.id)
    const c=surface(w,h),g=c.getContext('2d')
    g.drawImage(canvas,0,0)
    if(m.mask){
      const mask=masks.get(m.mask)
      if(!mask)throw Error('Missing mask '+m.mask)
      g.globalCompositeOperation='destination-in'
      g.drawImage(mask.canvas,mask.x-x,mask.y-y)
    }
    if(maskNames.has(m.id))masks.set(m.id,{canvas:c,x,y})
    const opacity=Math.round(255*m.opacity)
    if(opacity>0){
      composite.globalAlpha=opacity/255
      composite.drawImage(c,x,y)
    }
    layers.push({id:m.id,x,y,opacity,data:c.toDataURL().split(',')[1]})
  }
  const preview=surface(width/2,height/2)
  preview.getContext('2d').drawImage(merged,0,0,preview.width,preview.height)
  return {layers,preview:preview.toDataURL().split(',')[1]}
}
const chromium=await browser()
let result
try {
  const page=await chromium.newPage()
  await page.goto(pathToFileURL(path.join(native,model.texture)).href)
  result=await page.evaluate(render,{width:model.width,height:model.height,meshes})
} finally { await chromium.close() }

const psd=path.join(project,'Hisa_KeyArt.psd')
const report=execFileSync('python',[path.join(here,'serialize_psd.py'),psd],{
  input:JSON.stringify({width:model.width,height:model.height,layers:result.layers}),
  encoding:'utf8'
})
fs.writeFileSync(path.join(review,'PSD_check.json'),report)
fs.writeFileSync(path.join(review,'PSD_neutral.png'),Buffer.from(result.preview,'base64'))
console.log(psd,report)
