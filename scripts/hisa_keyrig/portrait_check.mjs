// Deterministic head, body and tracking regression, using the actual room renderer.
import {browser} from './bake.mjs'
import path from 'node:path'
import {fileURLToPath,pathToFileURL} from 'node:url'
import fs from 'node:fs'
import assert from 'node:assert/strict'
const here=path.dirname(fileURLToPath(import.meta.url))
const out=path.resolve(here,'../../output/Hisa_KeyRig')
const dst=path.join(out,'review','portrait')
fs.mkdirSync(dst,{recursive:true})
const b=await browser()
try{
  const page=await b.newPage()
  page.on('pageerror',e=>console.error(e.message))
  await page.goto(pathToFileURL(path.join(out,'studio/art/front.png')).href)
  await page.evaluate(()=>{document.head.innerHTML='<base href="../">';document.body.innerHTML=''})
  for(const lib of ['face','arms','legs','art','mesh','locks','tails','portrait','render','motion']){
    await page.addScriptTag({path:path.join(process.argv.includes('--published')?path.join(out,'studio'):here,lib+'.js')})
  }
  const report=await page.evaluate(async()=>{
    function canvas(w,h){const c=document.createElement('canvas');c.width=w;c.height=h;return c}
    const c=canvas(1920,1080),m=await openPerformer(c),room=new Image()
    room.src='room.png';await room.decode()
    const defaults={...HisaMesh.neutral,hair:{},light:0,smile:0,sad:0,shy:0,frown:0,sleepy:0,surprise:0,slopeL:0,slopeR:0,round:0,asym:0,teeth:.6,tongue:.45}
    const portrait=(q={},size=.68,h=1080)=>{
      if(c.height!==h){c.height=h;c.width=h*16/9}
      m.draw({...defaults,...q},{x:400,center:164+280/size*(size<.2?.373:.095),height:280/size})
      return c
    }
    const tile=(w,h)=>canvas(w,h).getContext('2d')
    const bg=(g,w,h)=>{g.fillStyle='#382f41';g.fillRect(0,0,w,h)}
    const main=tile(1080,1080)
    bg(main,1080,1080);main.drawImage(portrait(),-420,0)
    const all=tile(1440,1470)
    const states=[]
    for(const pitch of [-.92,0,.92])for(const yaw of [-.96,0,.96])states.push({yaw,pitch,body:yaw*.45,light:-yaw*.45-pitch*.3})
    for(const [i,q] of states.entries()){
      const x=i%3*480,y=Math.floor(i/3)*490
      all.fillStyle=i%2?'#392e42':'#533842';all.fillRect(x,y,480,490)
      all.drawImage(portrait(q,.61),431,0,1058,1080,x,y,480,490)
    }
    const smile={smile:.81,open:.57,browR:.24,form:.86,yaw:-.21,roll:-.63,light:.43}
    const talk=tile(1920,1080)
    talk.drawImage(room,0,0,1920,1080);talk.drawImage(portrait(smile,.465),0,0)
    const moods=tile(1440,980)
    const poses=[{...smile,roll:-.82},{blinkL:1,smile:.8,browR:.42,roll:.27},{open:.75,round:.87,form:-.37,browL:.66,browR:.66,surprise:1},
      {blinkR:1,blinkL:1,smile:1,open:.83,form:1},{yaw:.63,sad:.92,gazeY:.4,form:-.75,browL:-.47,browR:-.47},{yaw:-.67,pitch:.35,roll:-.44,frown:1,form:-1,browL:-.51,browR:-.43}]
    bg(moods,1440,980)
    poses.forEach((q,i)=>moods.drawImage(portrait(q,.57),431,0,1058,1080,i%3*480,Math.floor(i/3)*490,480,490))
    const eye=tile(960,612)
    eye.drawImage(portrait({},.68,2160),1920-705,697,960,612,0,0,960,612)
    const full=tile(1080,1080);bg(full,1080,1080)
    full.drawImage(portrait({},.13243),-650,0)
    full.drawImage(portrait({smile:1,open:.6,roll:.27,shoulder:.3,body:.45,hair:{tailTipL:18,tailTipR:21,skirt:16}},.13243),-146,0)
    const motion=createMotion(c,{},true)
    // Check older camera/relay clients and settings saved by a previous room.
    const legacy={armR:1,armL:1,flexR:1,flexL:1,wave:1,waveTilt:1,card:1}
    const sample=createMotion(c,{},true)
    const quiet={breath:false,physical:true,mood:'neutral',manual:legacy}
    window.sampleCapture=()=>legacy
    for(const remote of [null,legacy]){
      const p=sample.step(quiet,remote?32:16,remote)
      if(Object.keys(legacy).some(key=>key in p))throw Error('An old pose channel reached the room')
      for(const side of [-1,1]){
        const joint=hisaArm.pose(p,side)
        if(joint.upper||joint.lower)throw Error('Arm movement from a stale input')
      }
    }
    sample.dispose()
    const state={breath:false,physical:true,mood:'neutral',manual:{wind:100}}
    window.sampleCapture=()=>({browL:1,browR:1,blinkL:0,blinkR:0,roll:0,pitch:0,yaw:0})
    let drift=0,sep=0,maxTail=0,p
    const neutral=hisaPortrait.rig(defaults,m.fit)
    for(let n=0;n<600;n++){
      p=motion.step(state,n*1000/60)
      const r=hisaPortrait.rig(p,m.fit)
      for(const key of ['eyeL','browL','browR','eyeR','chin','nose','cheekL','cheekR']){
        const [a,b]=r.at(key,455,310),[u,v]=neutral.at(key,455,310)
        drift=Math.max(drift,Math.hypot(a-u,b-v))
      }
      sep+=Math.abs(p.hair.fringeL-p.hair.fringeR)
      maxTail=Math.max(maxTail,Math.abs(p.hair.tailTipR))
    }
    window.art={main,all,talk,moods,eye,full}
    return {stats:m.stats,windFaceDrift:drift,meanFringeDifference:sep/600,maxTail,brow:p.browL,slope:p.slopeL}
  })
  console.log(report)
  assert.equal(report.windFaceDrift,0);assert(report.meanFringeDifference>.05&&report.maxTail>1)
  assert(report.brow>.9&&report.slope<-.35)
  for(const k of ['main','all','talk','moods','eye','full']){
    const s=await page.evaluate(k=>art[k].canvas.toDataURL('image/png').split(',')[1],k)
    fs.writeFileSync(path.join(dst,k+'.png'),Buffer.from(s,'base64'))
  }
  fs.writeFileSync(path.join(dst,'checks.json'),JSON.stringify(report,null,2))
}finally{await b.close()}
