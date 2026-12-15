// Offline portrait review. Use one camera, one actor and identical poses.
// Only the portrait module changes between rows.
import {browser} from './bake.mjs'
import path from 'node:path'
import fs from 'node:fs'
import {fileURLToPath,pathToFileURL} from 'node:url'

const here=path.dirname(fileURLToPath(import.meta.url))
const out=path.resolve(here,'../../output/Hisa_KeyRig')
const review=path.join(out,'review','portrait')
const neck=process.argv.includes('--neck')
// The original jaw and length studies used a neck in the body mesh. Keep
// those modules together. neck_check.mjs compares the new vector neck.
const archive=path.join(review,'before-neck-redraw')
const snapshots=[path.join(review,neck?'previous-neck.js':'previous-jaw.js'),path.join(archive,'portrait.js')]
const dest=path.join(review,neck?'Neck_Compare.png':'Jaw_Compare.png')
const b=await browser()
try{
  const page=await b.newPage()
  await page.goto(pathToFileURL(path.join(out,'studio/art/front.png')).href)
  await page.evaluate(()=>{document.head.innerHTML='<base href="../">';document.body.innerHTML=''})
  for(const lib of ['face','arms','legs','art','mesh','locks','tails','render']){
    const dir=['art','mesh','render'].includes(lib)?archive:here
    await page.addScriptTag({path:path.join(dir,lib+'.js')})
  }
  await page.evaluate(async neck=>{
    const surface=(w,h)=>{
      const c=document.createElement('canvas')
      c.width=w;c.height=h
      return c
    }
    const w=552,h=456,left=138,top=78,gap=12,pad=22
    const tile=surface(w,h),actor=await openPerformer(tile)
    const sheet=surface(left+3*w+gap*2+pad,top+2*h+gap+pad)
    const g=sheet.getContext('2d')
    g.fillStyle='#211d29';g.fillRect(0,0,sheet.width,sheet.height)
    g.textAlign='center';g.textBaseline='middle'
    function label(text,x,y,size,color){
      g.font='600 '+size+'px "Microsoft YaHei",sans-serif'
      g.fillStyle=color;g.fillText(text,x,y)
    }
    const defaults={...HisaMesh.neutral,hair:{},open:0,smile:0,light:0}
    const poses=neck?[
      ['正视',{}],
      ['微微抬头',{pitch:-.38}],
      ['侧首低头',{yaw:.58,pitch:.65,roll:.38,smile:.4,form:.67}]
    ]:[
      ['正视',{}],
      ['闭眼微笑',{blinkL:1,blinkR:1,smile:1,form:.93,browL:.08,browR:.08,slopeL:-.04,slopeR:-.04}],
      ['轻微侧首',{yaw:-.58,pitch:-.08,roll:-.28,gazeX:.15,light:.23}]
    ]
    label('竹井久',left/2,top/2,23,'#e9b1a4')
    poses.forEach(([name],i)=>label(name,left+(w+gap)*i+w/2,top/2,27,'#f8eae4'))
    const camera=neck?{x:400,center:299,height:255}:{x:400,center:244,height:194}
    window.renderRow=row=>{
      const y=top+row*(h+gap)
      label(row?'调整后':'调整前',left/2,y+h/2,26,row?'#ffbdab':'#d2c9d6')
      poses.forEach(([,pose],i)=>{
        const x=left+(w+gap)*i
        actor.draw({...defaults,...pose},camera)
        g.fillStyle='#42384b';g.fillRect(x,y,w,h)
        g.drawImage(tile,x,y)
      })
    }
    window.exportSheet=()=>sheet.toDataURL('image/png').split(',')[1]
  },neck)
  for(const [index,source] of snapshots.entries()){
    await page.addScriptTag({path:source})
    await page.evaluate(i=>window.renderRow(i),index)
  }
  fs.writeFileSync(dest,Buffer.from(await page.evaluate(()=>window.exportSheet()),'base64'))
  console.log(dest)
}finally{await b.close()}
