// Native model verification reel. Feed Core-evaluated vertices to the same GPU drawer
// used for still proofs. No webcam, microphone, interpolation of screenshots or remote assets.
import {browser} from './bake.mjs'
import {fileURLToPath,pathToFileURL} from 'node:url'
import {execFileSync,spawn} from 'node:child_process'
import {once} from 'node:events'
import path from 'node:path'
import fs from 'node:fs'
const here=path.dirname(fileURLToPath(import.meta.url)),out=path.resolve(here,'../../output/Hisa_KeyRig')
const rig=JSON.parse(fs.readFileSync(path.join(out,'native/model.json')))
const raw=execFileSync('python',['-B','frames.py'],{cwd:here,maxBuffer:4e7})
const count=rig.meshes.reduce((a,m)=>a+1+m.vertices.length,0)
if(raw.length!==390*count*4)throw Error('native frame count')
const browserHandle=await browser()
let proc
try{
 const page=await browserHandle.newPage()
 await page.goto(pathToFileURL(path.join(out,'studio/art/front.png')).href)
 await page.addScriptTag({path:path.join(here,'render.js')})
 const icon=await page.evaluate(async({rig,base})=>{
    const load=async path=>{const img=new Image();img.src=base+path;await img.decode();return img}
    const canvas=document.createElement('canvas'),screen=document.createElement('canvas')
    canvas.width=screen.width=1920;canvas.height=screen.height=1080
    const g=screen.getContext('2d'),gpu=hisaRenderer(canvas)
    const room=await load('studio/room.png')
    const atlas=gpu.texture(await load('native/Hisa_KeyArt/texture.png')),ms={}
    for(const m of rig.meshes){
      m.world=new Float32Array(m.vertices);m.indices=new Uint16Array(m.indices)
      gpu.register(m,new Float32Array(m.uvs),atlas)
      ms[m.id]=m
    }
    const pose=(frame,cx,cy,span)=>{
      gpu.begin({x:cx*2+401,center:cy*2,height:2*span})
      let off=0
      rig.meshes.forEach((m,i)=>{
        if(frame){m.world.set(frame.subarray(off,off+m.world.length));off+=m.world.length}
        if(m.mask)gpu.stencil(ms[m.mask])
        gpu.draw(m,frame?frame[frame.length-rig.meshes.length+i]:m.opacity,!!m.mask)
      })
    }
    window.renderBatch=(data,start,n)=>{
      const binary=atob(data),buf=new Uint8Array(binary.length)
      for(let i=0;i<binary.length;i++)buf[i]=binary.charCodeAt(i)
      const f=new Float32Array(buf.buffer),results=[]
      for(let i=0;i<f.length/n;i++){
        const t=(i+start)/30,step=x=>{x=Math.max(0,Math.min(1,x));return x*x*(3-2*x)}
        const full=step((t-5.81)/1.03)*step((10.79-t)/1.06)
        const close=step((t-3.28)/.68)*(1-step((t-5.42)/.63))
        const h=657+1372*full-198*close
        const cy=311+637*full-99*close
        pose(f.subarray(i*n,(i+1)*n),400,cy,h)
        g.drawImage(room,0,0,1920,1080)
        if(full>0){g.save();g.globalAlpha=.6*full;g.filter='blur(17px)';g.fillStyle='#251020';g.beginPath();g.ellipse(960,(1868-cy)*1080/h+540,137,14,0,0,6.29);g.fill();g.restore()}
        g.drawImage(canvas,0,0)
        g.save()
        g.fillStyle='#311e35de';g.beginPath();g.roundRect(54,934,326,90,11);g.fill()
        g.strokeStyle='#f7cd92';g.lineWidth=1.4;g.stroke()
        g.fillStyle='#ffe5c0';g.font='600 36px "Microsoft YaHei"';g.fillText('竹井久',79,993)
        g.font='600 17px "Segoe UI"';g.fillStyle='#f6d7b2';g.fillText('HISA  TAKEI',231,987)
        g.restore()
        results.push(screen.toDataURL('image/jpeg',.962).split(',')[1])
      }
      return results
    }
    pose(null,400,207,412)
    const ic=document.createElement('canvas');ic.width=ic.height=512
    const cg=ic.getContext('2d');cg.fillStyle='#39253c';cg.fillRect(0,0,512,512)
    cg.drawImage(canvas,420,0,1080,1080,0,0,512,512)
    return ic.toDataURL().split(',')[1]
 },{rig,base:pathToFileURL(out+path.sep).href})
 if(!process.argv.includes('--keep-icon'))fs.writeFileSync(path.join(out,'native/Hisa_KeyArt/icon.png'),Buffer.from(icon,'base64'))
 proc=spawn('ffmpeg',['-loglevel','error','-y','-f','image2pipe','-framerate','30','-c:v','mjpeg','-i','-','-an','-c:v','libx264','-threads','4','-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',path.join(out,'Hisa_KeyArt.mp4')],{stdio:['pipe','ignore','inherit']})
 const completed=once(proc,'exit')
 for(let start=0;start<390;start+=6){
    const data=raw.subarray(start*count*4,(start+6)*count*4).toString('base64')
    const frames=await page.evaluate(o=>renderBatch(o.data,o.start,o.count),{data,count,start})
    for(const [j,result] of frames.entries()){
      const bytes=Buffer.from(result,'base64')
      if([52,139,241,340].includes(start+j))fs.writeFileSync(path.join(out,'review','Scene'+(start+j)+'.jpg'),bytes)
      if(!proc.stdin.write(bytes))await once(proc.stdin,'drain')
    }
    if(start%60===0)console.log('Frames',start+6)
 }
 proc.stdin.end()
 const [code]=await completed
 if(code)throw Error('encoder '+code)
}finally{if(proc?.stdin?.writable)proc.stdin.end();await browserHandle.close()}
