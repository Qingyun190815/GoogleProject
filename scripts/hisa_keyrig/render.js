// Premultiplied textured triangles, shared by the live stage and the Core QA reader.
;(()=>{
'use strict'
function renderer(canvas){
  const gl=canvas.getContext('webgl2',{alpha:true,antialias:true,depth:false,preserveDrawingBuffer:true,premultipliedAlpha:true})
  if(!gl)throw Error('请打开浏览器硬件加速以使用 WebGL 2。')
  const pr=gl.createProgram()
  const shader=(type,src)=>{
    const s=gl.createShader(type);gl.shaderSource(s,'#version 300 es\n'+src);gl.compileShader(s)
    if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s))
    gl.attachShader(pr,s)
  }
  shader(gl.VERTEX_SHADER,`layout(location=0) in vec2 xy; layout(location=1) in vec2 uv;
  out vec2 tex;uniform vec4 frame;
  void main(){gl_Position=vec4((xy-frame.xy)*frame.zw,0.,1.);tex=uv;}`)
  shader(gl.FRAGMENT_SHADER,`precision highp float;
  in vec2 tex;uniform sampler2D img;uniform float alpha;uniform sampler2D clipMask;
  uniform bool masked;uniform vec2 size;out vec4 color;
  void main(){color=texture(img,tex)*alpha;if(masked)color*=texture(clipMask,gl_FragCoord.xy/size).a;}`)
  gl.linkProgram(pr);if(!gl.getProgramParameter(pr,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(pr))
  gl.useProgram(pr)
  const loc=id=>gl.getUniformLocation(pr,id)
  const frame=loc('frame'),alpha=loc('alpha'),masked=loc('masked')
  gl.uniform1i(loc('img'),0);gl.uniform1i(loc('clipMask'),1)
  gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA)
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true)
  gl.clearColor(0,0,0,0)
  const texture=(src,w,h)=>{
    const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t)
    for(const p of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,p,gl.CLAMP_TO_EDGE)
    for(const p of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,p,gl.LINEAR)
    if(src)gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,src)
    else gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,null)
    if(src&&src.width===4096&&src.height===4096){
      gl.generateMipmap(gl.TEXTURE_2D)
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR)
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAX_LEVEL,3)
    }
    return t
  }
  const empty=texture(null,1,1)
  gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,empty)
  gl.activeTexture(gl.TEXTURE0)
  function register(n,uv,atlas){
    const vao=gl.createVertexArray();gl.bindVertexArray(vao)
    const data=(array,i)=>{
      const buf=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buf)
      gl.bufferData(gl.ARRAY_BUFFER,array,i?gl.STATIC_DRAW:gl.DYNAMIC_DRAW)
      gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,2,gl.FLOAT,false,0,0);return buf
    }
    const vbo=data(n.world,0);data(uv,1)
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,gl.createBuffer())
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,n.indices,gl.STATIC_DRAW)
    const tex=atlas||texture(n.canvas)
    if(!atlas&&!n.dynamic){
      gl.generateMipmap(gl.TEXTURE_2D)
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR)
    }
    n.gpu={tex,vbo,vao}
  }
  function begin(view){
    const {width:w,height:h}=canvas
    gl.viewport(0,0,w,h);gl.uniform4f(frame,view.x,view.center,2*h/(w*view.height),-2/view.height)
    gl.uniform2f(loc('size'),w,h);gl.clear(gl.COLOR_BUFFER_BIT)
  }
  function draw(n,op=1,m=false){
    const {tex,vbo,vao}=n.gpu
    gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,vbo);gl.bufferSubData(gl.ARRAY_BUFFER,0,n.world)
    gl.bindTexture(gl.TEXTURE_2D,tex)
    if(n.dynamic)gl.texSubImage2D(gl.TEXTURE_2D,0,0,0,gl.RGBA,gl.UNSIGNED_BYTE,n.canvas)
    gl.uniform1f(alpha,op);gl.uniform1i(masked,+m)
    gl.drawElements(gl.TRIANGLES,n.indices.length,gl.UNSIGNED_SHORT,0)
  }
  let mask,fb
  function stencil(n){
    if(!fb){
      fb=gl.createFramebuffer()
      mask=texture(null,canvas.width,canvas.height)
    }
    gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,empty);gl.activeTexture(gl.TEXTURE0)
    gl.bindFramebuffer(gl.FRAMEBUFFER,fb)
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,mask,0)
    gl.clear(gl.COLOR_BUFFER_BIT);draw(n);gl.bindFramebuffer(gl.FRAMEBUFFER,null)
    gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,mask);gl.activeTexture(gl.TEXTURE0)
  }
  return {register,begin,draw,texture,stencil}
}
async function openPerformer(canvas){
  const art={}
  await Promise.all(['body','front','turn'].map(async key=>{
    const i=art[key]=new Image()
    i.src='art/'+key+'.png';await i.decode()
  }))
  const fit=HisaMesh.fit(art),nodes=hisaArtwork(art,true)
  const body=document.createElement('canvas')
  // The onscreen surface is the actual vector rasterizer, including at UHD.
  // Only the skirt, limbs and uniform use the offscreen GL context.
  const g=canvas.getContext('2d',{alpha:true})
  const gpu=renderer(body)
  body.addEventListener('webglcontextrestored',()=>location.reload())
  body.addEventListener('webglcontextlost',e=>e.preventDefault())
  for(const n of nodes){
    HisaMesh.grid(n)
    const uv=Float32Array.from(n.uv,(v,i)=>(v-n.box[i%2])/(i%2?n.canvas.height:n.canvas.width))
    gpu.register(n,uv)
  }
  function draw(input,view){
    // Older presets and relay clients may still send upper-arm or elbow keys.
    const p={...HisaMesh.neutral,...input,armL:0,armR:0,flexL:0,flexR:0}
    const pose=HisaMesh.skin(p,fit)
    const w=canvas.width,h=canvas.height,z=h/view.height
    if(body.width!==w||body.height!==h){body.width=w;body.height=h}
    gpu.begin(view)
    for(const n of nodes){
      if(n.optional&&!p[n.optional])continue
      pose.apply(n)
      gpu.draw(n,n.optional?Math.min(1,p[n.optional]*1.6):1)
    }
    g.clearRect(0,0,w,h)
    g.drawImage(body,0,0)
    g.save()
    g.setTransform(z,0,0,z,w*.5-view.x*z,h*.5-view.center*z)
    hisaPortrait.draw(g,p,fit,pose)
    g.restore()
  }
  return {draw,fit,stats:{rig:'Hisa-Portrait',head:'vector',bodyMeshes:nodes.length,triangles:nodes.reduce((a,n)=>a+n.indices.length/3,0)}}
}
window.hisaRenderer=renderer
window.openPerformer=openPerformer
})()
