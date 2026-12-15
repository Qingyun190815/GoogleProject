import {browser} from './bake.mjs'
import {fileURLToPath} from 'node:url'
import fs from 'node:fs'
import assert from 'node:assert/strict'
import path from 'node:path'
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../../output/Hisa_KeyRig/review/portrait')
fs.mkdirSync(root,{recursive:true})
const port=Number(process.argv[2])
assert(port>0 && port!==17704,'Run with the isolated port from verify_room.py')
const b=await browser(),errors=[]
const page=await b.newPage({viewport:{width:1440,height:900}})
const obs=await b.newPage({viewport:{width:1280,height:720}})
const base='http://127.0.0.1:'+port+'/'
const removedPose=['armL','armR','flexL','flexR','wave','waveTilt','card']
try{
 for(const p of [page,obs]){
   p.on('pageerror',e=>errors.push(e.message))
   p.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])})
   await p.goto(base+(p===obs?'?obs=1&transparent=1':''),{waitUntil:'load',timeout:12000})
   await p.waitForFunction(()=>window.liveActor?.pose||window.liveActor?.error,null,{timeout:9000})
   const status=await p.evaluate(keys=>({stats:liveActor.stats,error:liveActor.error,
     removed:keys.filter(k=>k in (liveActor.pose||{}))}),removedPose)
   console.log(status)
   assert(!status.error)
   assert.equal(status.stats.head,'vector')
   assert.deepEqual(status.removed,[])
 }
 await obs.waitForFunction(()=>liveActor.linked,null,{timeout:10000})
 const controls=await page.evaluate(()=>{
   const retired=['collab','wave','draw']
   const range=k=>!!document.querySelector('#manualControls input[type=range]#range-'+k)
   return {
     retiredButtons:retired.filter(k=>document.querySelector('[data-cue="'+k+'"]')),
     retiredShortcuts:['j','c','v'].filter(k=>document.querySelector('[aria-keyshortcuts="'+k+'" i]')),
     retiredDurations:retired.map(k=>liveActor.cue(k)),
     retiredSliders:['armL','armR','flexL','flexR'].filter(range),
     wrists:['wristL','wristR'].filter(range)
   }
 })
 assert.deepEqual(controls,{retiredButtons:[],retiredShortcuts:[],retiredDurations:[0,0,0],
   retiredSliders:[],wrists:['wristL','wristR']})
 // Observe dispatch, including actions too short to catch by polling a pose.
 const cues=await page.evaluateHandle(()=>{
   const calls=[],cue=liveActor.cue
   liveActor.cue=name=>{calls.push(name);return cue(name)}
   return calls
 })
 for(const key of ['j','c','v'])await page.keyboard.press(key)
 assert.deepEqual(await cues.jsonValue(),[])
 await page.screenshot({path:path.join(root,'Studio.png')})
 await page.keyboard.press('b')
 const signature=await (await obs.waitForFunction(()=>{
   const {linked,pose:{roll,yaw}}=liveActor
   return linked&&roll<-.43&&{yaw,roll,linked}
 },null,{timeout:10000})).jsonValue()
 console.log('pose sync',signature)
 await obs.screenshot({omitBackground:true,path:path.join(root,'OBS.png')})
 await page.evaluate(()=>document.querySelector('[data-place=full]').click())
 // Wait for both framing and the previous head tilt to settle before nodding.
 await obs.waitForFunction(()=>liveActor.linked&&studioState.size<.2&&Math.abs(liveActor.pose.roll)<.2,null,{timeout:12000})
 await page.keyboard.press('x')
 const fullBodyNod=await (await obs.waitForFunction(keys=>{
   const {linked,pose,stats}=liveActor
   return linked&&studioState.size<.2&&pose.pitch>.43&&{
     size:studioState.size,pitch:pose.pitch,links:stats.chains,removed:keys.filter(k=>k in pose)
   }
 },removedPose,{timeout:10000})).jsonValue()
 assert.deepEqual(fullBodyNod.removed,[])
 assert.deepEqual(await cues.jsonValue(),['signature','nod'])
 await cues.dispose()
 await page.waitForFunction(()=>Math.abs(liveActor.pose.pitch)<.18&&liveActor.pose.blinkL<.2,null,{timeout:8000})
 await page.screenshot({path:path.join(root,'Studio_full.png')})
 await page.evaluate(()=>document.querySelector('[data-place=close]').click())
 await obs.goto(base+'?obs=1&transparent=1&uhd=1',{waitUntil:'load'})
 await obs.waitForFunction(()=>window.liveActor?.linked && studioState.size===.68,null,{timeout:12000})
 const uhd=await obs.evaluate(()=>{
   const c=document.getElementById('avatar')
   const g=c.getContext('2d')
   return {width:c.width,height:c.height,transparentCorner:g.getImageData(0,0,1,1).data[3],
     facePixel:g.getImageData(c.width/2,c.height*.41,1,1).data[3]}
 })
 console.log('UHD',uhd)
 assert.deepEqual(uhd,{width:3840,height:2160,transparentCorner:0,facePixel:255})
 await page.screenshot({path:path.join(root,'Studio_close.png')})
 assert(!errors.length)
 fs.writeFileSync(path.join(root,'Studio_test.json'),JSON.stringify({controls,signature,fullBodyNod,uhd,errors},null,2))
}finally{await b.close();if(errors.length)console.warn(errors)}
