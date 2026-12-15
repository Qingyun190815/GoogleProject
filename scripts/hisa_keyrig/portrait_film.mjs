// Deterministic live-renderer reel. --preview renders only the two PNGs.
// Run with Node, Chromium from bake.mjs, and ffmpeg on PATH for video.
import {browser} from './bake.mjs'
import {fileURLToPath,pathToFileURL} from 'node:url'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import fs from 'node:fs'
import path from 'node:path'

const here=path.dirname(fileURLToPath(import.meta.url))
const out=path.resolve(here,'../../output/Hisa_KeyRig')
const dst=path.join(out,'review','portrait')
const fps=30,frames=300,preview=process.argv.includes('--preview')
const shots={118:'Hisa_Close.png',235:'Hisa_Full.png'}
fs.mkdirSync(dst,{recursive:true})
const b=await browser()
let encoder
try{
  const page=await b.newPage()
  await page.goto(pathToFileURL(path.join(out,'studio/art/front.png')).href)
  await page.evaluate(()=>{document.head.innerHTML='<base href="../">';document.body.innerHTML=''})
  for(const lib of ['face','arms','legs','art','mesh','locks','tails','portrait','render','motion']){
    await page.addScriptTag({path:path.join(here,lib+'.js')})
  }
  const rig=await page.evaluate(async fps=>{
    const surface=()=>{
      const c=document.createElement('canvas')
      c.width=1920;c.height=1080
      return c
    }
    const actor=surface(),result=surface(),g=result.getContext('2d',{alpha:false})
    const model=await openPerformer(actor),motion=createMotion(actor,{},true)
    const room=new Image();room.src='room.png';await room.decode()
    const state={breath:true,physical:true,mood:'neutral',manual:{wind:34}}
    const ease=x=>{x=Math.max(0,Math.min(1,x));return x*x*(3-2*x)}
    const rise=(t,a,b)=>ease((t-a)/(b-a))
    const beat=(t,a,b,c,d)=>rise(t,a,b)*(1-rise(t,c,d))
    // Simulated input only. Filtering, physical response, tilt, gaze and
    // lip shape all pass through the studio's normal motion controller.
    let time=0
    window.sampleCapture=()=>{
      const t=time,{sin,cos}=Math
      const phrase=beat(t,.17,.34,1.62,1.98)+beat(t,3.42,3.6,4.92,5.29)+beat(t,6.88,7.15,8.62,9.01)
      const syllable=Math.max(0,.35+.22*sin(13.7*t)+.16*cos(8.2*t)-.14*sin(23.5*t))
      const blink=[1.12,3.04,5.66].reduce((v,u)=>v+beat(t,u,u+.074,u+.112,u+.244),0)
      const nod=beat(t,.59,.84,.89,1.22)+beat(t,6.03,6.28,6.4,6.82)
      const glance=beat(t,1.28,1.41,1.76,1.9)
      const turn=beat(t,6.89,7.51,7.88,8.45)
      return {
        yaw:.093*sin(2.26*t)+.23*glance+.39*turn,pitch:.08*sin(2.9*t)+.19*nod,
        roll:.075*sin(1.68*t)+.32*turn,gazeX:.24*glance-.07*sin(2.26*t)-.13*turn,gazeY:.035*cos(2.5*t)-.14*nod,
        browL:.14*phrase+.1*glance,browR:.13*phrase+.11*nod,
        blinkL:blink,blinkR:blink,smile:.12+.21*phrase+.29*turn,
        open:syllable*phrase,round:phrase*(.23+.22*cos(5.15*t)),form:-.1*phrase
      }
    }
    const cues={58:'wink',92:'signature',248:'nod'}
    // Step even the unrendered frames in preview mode to preserve inertia.
    function step(n){
      time=n/fps
      if(cues[n])motion.cue(cues[n])
      state.manual.wind=34+21*Math.sin(time*1.44)+27*beat(time,4.7,5.24,5.71,6.72)
      return motion.step(state,n*1000/fps)
    }
    function shadow(x,y,w,h,color){
      g.save()
      g.translate(x,y);g.scale(w,h)
      const q=g.createRadialGradient(0,0,0,0,0,1)
      q.addColorStop(0,color);q.addColorStop(1,'#230f2600')
      g.fillStyle=q;g.fillRect(-1,-1,2,2)
      g.restore()
    }
    function draw(p){
      const t=time,wide=rise(t,4.84,6.94),push=rise(t,0,2.35)
      // Interpolate the camera in log scale with constant headroom.
      const h=280/((.553+.055*push)**(1-wide)*.13243**wide)
      const view={height:h,center:24+.434*h,x:400}
      model.draw(p,view)
      const mag=1+(1-wide)*(.048+.018*push)
      g.drawImage(room,960*(1-mag),540*(1-mag),1920*mag,1080*mag)
      if(h>1710){
        g.save()
        g.translate(960,540);g.scale(1080/h,1080/h);g.translate(-view.x,-view.center)
        shadow(432,1851,316,54,'#270e27d4')
        shadow(320,1860,89,18,'#1d101eef')
        shadow(493,1860,89,18,'#1d101eef')
        g.restore()
      }
      g.drawImage(actor,0,0)
    }
    let previous=-1
    window.frame=(n,png,video)=>{
      let p
      while(previous<n)p=step(++previous)
      draw(p)
      const encoded=(type,q)=>result.toDataURL(type,q).split(',')[1]
      return {still:png?encoded('image/png'):null,video:video?encoded('image/jpeg',.98):null}
    }
    return model.stats
  },fps)
  if(rig.head!=='vector')throw Error('The live vector portrait is not loaded')
  console.log(rig)
  if(!preview){
    encoder=spawn('ffmpeg',['-hide_banner','-loglevel','error','-y','-f','image2pipe',
      '-framerate',String(fps),'-c:v','mjpeg','-i','pipe:0','-an',
      '-vf','scale=in_range=pc:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709',
      '-c:v','libx264','-threads','4','-preset','fast','-crf','15','-pix_fmt','yuv420p',
      '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-movflags','+faststart',
      path.join(dst,'Hisa_Portrait.mp4')],{stdio:['pipe','ignore','inherit'],windowsHide:true})
  }
  const finished=encoder&&once(encoder,'exit')
  for(let n=0;n<frames;n++){
    if(preview&&!shots[n])continue
    const {still,video}=await page.evaluate(args=>window.frame(...args),[n,!!shots[n],!preview])
    if(still)fs.writeFileSync(path.join(dst,shots[n]),Buffer.from(still,'base64'))
    if(video&&!encoder.stdin.write(Buffer.from(video,'base64')))await once(encoder.stdin,'drain')
    if((n+1)%60===0)console.log(n+1,'frames')
  }
  if(encoder){
    encoder.stdin.end()
    const [code]=await finished
    if(code)throw Error('ffmpeg failed with code '+code)
  }
}finally{
  if(encoder?.stdin.writable)encoder.stdin.end()
  await b.close()
}
