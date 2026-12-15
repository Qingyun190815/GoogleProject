// Render both neck builds in isolated documents, then inspect the transparent
// avatar before compositing. Run from any directory with node neck_check.mjs.
import {browser} from './bake.mjs'
import path from 'node:path'
import fs from 'node:fs'
import {fileURLToPath,pathToFileURL} from 'node:url'
import assert from 'node:assert/strict'

const here=path.dirname(fileURLToPath(import.meta.url))
const out=path.resolve(here,'../../output/Hisa_KeyRig')
const review=path.join(out,'review','portrait')
const before=path.join(review,'before-neck-redraw')
const changed=new Set(['art','mesh','portrait','render'])
const dest=path.join(review,'Neck_Redraw.png')
const b=await browser()
try{
  let sheet
  for(const row of [0,1]){
    const page=await b.newPage()
    await page.goto(pathToFileURL(path.join(out,'studio/art/front.png')).href)
    await page.evaluate(()=>{document.head.innerHTML='<base href="../">';document.body.innerHTML=''})
    for(const lib of ['face','arms','legs','art','mesh','locks','tails','portrait','render']){
      const dir=!row&&changed.has(lib)?before:here
      await page.addScriptTag({path:path.join(dir,lib+'.js')})
    }
    sheet=await page.evaluate(async first=>{
      const canvas=(w,h)=>{
        const c=document.createElement('canvas');c.width=w;c.height=h
        return c
      }
      const w=560,h=460,left=138,top=76,gap=12,pad=22
      const tile=canvas(w,h),actor=await openPerformer(tile)
      const view={x:400,center:296,height:200}
      const base={...HisaMesh.neutral,hair:{},open:0,smile:0,light:0}
      const poses=[
        ['正视',{}],
        ['抬头微笑',{yaw:-.05,pitch:-.38,roll:-.07,form:1}],
        ['转头与歪头',{yaw:.73,pitch:-.12,roll:.62,shoulder:-.21,gazeX:-.15}]
      ]
      const sheet=canvas(left+3*w+2*gap+pad,top+2*h+gap+pad)
      const g=sheet.getContext('2d')
      g.textAlign='center';g.textBaseline='middle'
      function label(text,x,y,size,color){
        g.font='600 '+size+'px "Microsoft YaHei",sans-serif'
        g.fillStyle=color;g.fillText(text,x,y)
      }
      if(first){
        const head=new Image()
        head.src=first;await head.decode()
        g.drawImage(head,0,0)
      }else{
        g.fillStyle='#211d29';g.fillRect(0,0,sheet.width,sheet.height)
        label('竹井久',left/2,top/2,23,'#e9b1a4')
        poses.forEach(([text],i)=>label(text,left+i*(w+gap)+w/2,top/2,27,'#f8eae4'))
      }
      const y=top+(first?h+gap:0)
      label(first?'调整后':'调整前',left/2,y+h/2,26,first?'#ffbdab':'#d2c9d6')
      poses.forEach(([,pose],i)=>{
        const x=left+i*(w+gap)
        actor.draw({...base,...pose},view)
        g.fillStyle='#42384b';g.fillRect(x,y,w,h)
        g.drawImage(tile,x,y)
      })

      // Follow the projected torso centre instead of a fixed screen column.
      // This strip runs from just above the chin through the inner collar.
      // Sample all pixels in the strip, without the review background.
      window.checkNeck=()=>{
        const pixels=tile.getContext('2d'),z=h/view.height,radius=Math.floor(11*z)
        let cases=0,checked=0,minimum=255,holes=0
        const failures=[]
        function test(params){
          const pose={...base,...params}
          actor.draw(pose,view)
          const skin=HisaMesh.skin(pose,actor.fit)
          const project=y=>{
            const [u,v]=skin.vertex({space:'torso'},566,y)
            return [w/2+(u-view.x)*z,h/2+(v-view.center)*z]
          }
          const [x0,y0]=project(538),[x1,y1]=project(768)
          const left=Math.floor(Math.min(x0,x1))-radius,right=Math.ceil(Math.max(x0,x1))+radius
          const top=Math.ceil(y0),bottom=Math.floor(y1),width=right-left+1
          if(!(left>=0&&right<w&&top>=0&&bottom<h&&bottom>top))throw Error('Neck probe outside the camera')
          const {data}=pixels.getImageData(left,top,width,bottom-top+1)
          let bad=0,firstGap
          for(let y=top;y<=bottom;y++){
            const center=Math.round(x0+(x1-x0)*(y-y0)/(y1-y0))
            for(let x=center-radius;x<=center+radius;x++){
              const a=data[((y-top)*width+x-left)*4+3]
              minimum=Math.min(minimum,a)
              if(a<250){
                firstGap??={x,y,alpha:a}
                bad++
              }
              checked++
            }
          }
          if(bad&&failures.length<4)failures.push({...params,bad,firstGap})
          holes+=bad;cases++
        }
        poses.forEach(([,p])=>test(p))
        const axis=[-1,0,1]
        for(const yaw of axis)for(const pitch of axis)for(const roll of axis)
          for(const shoulder of axis)for(const side of [-1,1]){
            test({yaw,pitch,roll,shoulder,body:side,weight:-side,breath:side,open:(side+1)/2})
          }
        return {cases,checked,minimumAlpha:minimum,pixelsBelow250:holes,failures}
      }
      return sheet.toDataURL('image/png')
    },sheet)
    if(row){
      fs.writeFileSync(dest,Buffer.from(sheet.split(',')[1],'base64'))
      console.log(dest)
      const report=await page.evaluate(()=>window.checkNeck())
      console.dir(report,{depth:null})
      assert.equal(report.pixelsBelow250,0,'The neck centre has translucent pixels')
    }
    await page.close()
  }
}finally{await b.close()}
