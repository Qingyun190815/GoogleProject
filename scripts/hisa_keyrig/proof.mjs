import {browser} from './bake.mjs'
import {fileURLToPath,pathToFileURL} from 'node:url'
import fs from 'node:fs'
import path from 'node:path'
import {execFileSync} from 'node:child_process'
const here=path.dirname(fileURLToPath(import.meta.url)),out=path.resolve(here,'../../output/Hisa_KeyRig')
const pathTo=(...names)=>path.join(out,...names)
const b=await browser()
try{
 const page=await b.newPage()
 page.on('console',e=>{if(e.type()==='error')console.warn(e.text())})
 await page.goto(pathToFileURL(pathTo('studio/art/body.png')).href)
 await page.evaluate(()=>{document.head.innerHTML='<base href="../">';document.body.innerHTML='';})
 for(const lib of ['face','arms','legs','art','mesh','locks','tails','portrait','render'])await page.addScriptTag({path:path.join(here,lib+'.js')})
 await page.evaluate(async()=>{
   window.c=document.createElement('canvas')
   c.width=850;c.height=1050
   window.actor=await openPerformer(c)
   window.paint=(native,view,pose,bg='#433748')=>{
     const canvas=native?window.mc:c
     if(!native)actor.draw(pose,view)
     else nativeFrame(pose,view)
     const f=document.createElement('canvas');f.width=canvas.width;f.height=canvas.height
     const g=f.getContext('2d')
     if(bg){g.fillStyle=bg;g.fillRect(0,0,f.width,f.height)}
     g.drawImage(canvas,0,0);return f.toDataURL()
   }
 })
 function save(key,v){fs.writeFileSync(pathTo('review',key+'.png'),Buffer.from(v.split(',')[1],'base64'))}
 const shots={
   Neutral:[{x:400,center:252,height:505},{}],
   Turn:[{x:400,center:253,height:516},{yaw:-.91,pitch:-.06,roll:-.78,smile:.38,form:.74,body:.16,gazeX:.36}],
   Blink:[{x:400,center:257,height:530},{yaw:.83,pitch:.79,roll:.52,blinkL:1,blinkR:1,open:.91,smile:.87,form:.92}],
   Full:[{x:400,center:939,height:1944},{}],
   Wind:[{x:400,center:928,height:1984},{yaw:1,roll:-.84,pitch:-.92,open:.9,shoulder:.55,body:-.4,weight:.7,hair:{tailTipL:26,tailTipR:17,ribbonL:26,ribbonR:23,skirt:17,hem:9,pleatR:10,pleatL:9}}],
   Close:[{x:400,center:238,height:419},{yaw:1,pitch:-.6,blinkR:1,form:-.26,gazeX:-.68}],
   Arms:[{x:397,center:534,height:1200},{wristR:.35,wristL:-.25,shoulder:.16}],
   Lean:[{x:405,center:414,height:874},{yaw:-1,pitch:1,roll:-1,body:.86,shoulder:.5,open:.48,hair:{tailTipL:22,tailTipR:23,ribbonL:24,ribbonR:25}}]
 }
 for(const key of process.argv.length>2?process.argv.slice(2):Object.keys(shots))save(key,await page.evaluate(args=>paint(false,...args),shots[key]))
 if(process.argv.length===2 && fs.existsSync(pathTo('native/Hisa_KeyArt/Hisa_KeyArt.moc3'))){
   const rig=JSON.parse(fs.readFileSync(pathTo('native/model.json')))
   const poses=JSON.parse(execFileSync('python',['-B','native_poses.py'],{cwd:here,maxBuffer:8000000,encoding:'utf8'}))
   await page.evaluate(async({rig,uri})=>{
     window.mc=document.createElement('canvas');mc.width=850;mc.height=1050
     const gpu=hisaRenderer(mc),src=new Image()
     src.src=uri;await src.decode()
     const atlas=gpu.texture(src)
     const ms={}
     for(const m of rig.meshes){
       m.world=new Float32Array(m.vertices);m.indices=new Uint16Array(m.indices)
       gpu.register(m,new Float32Array(m.uvs),atlas)
       ms[m.id]=m
     }
     window.nativeFrame=(pose,view)=>{
       gpu.begin({x:view.x*2+401,center:view.center*2,height:view.height*2})
       let off=0
       rig.meshes.forEach((m,i)=>{
         m.world.set(pose.xy.slice(off,off+m.world.length));off+=m.world.length
         if(m.mask)gpu.stencil(ms[m.mask])
         gpu.draw(m,pose.alpha[i],!!m.mask)
       })
     }
   },{rig,uri:pathToFileURL(pathTo('native/texture.png')).href})
   for(const [key,pose] of Object.entries(poses))save('Cubism_'+key,await page.evaluate(args=>paint(true,...args),[shots[key][0],pose]))
 }
}finally{await b.close()}
