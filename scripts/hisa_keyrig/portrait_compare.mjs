// Compare the saved production build with the packaged renderer, with no changes
// to the live controller. Both output at 3840 × 2160 in the same head framing.
import {browser} from './bake.mjs'
import {fileURLToPath,pathToFileURL} from 'node:url'
import path from 'node:path'
import fs from 'node:fs'
const out=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../../output/Hisa_KeyRig')
const b=await browser()
try{
  const page=await b.newPage()
  await page.goto(pathToFileURL(path.join(out,'studio/art/front.png')).href)
  await page.evaluate(()=>{
    document.head.innerHTML='<base href="../">';document.body.innerHTML=''
    const canvas=document.createElement('canvas')
    canvas.width=1624;canvas.height=746
    window.board=canvas.getContext('2d')
    board.fillStyle='#24202d';board.fillRect(0,0,1624,746)
    board.fillStyle='#fff1e4';board.font='600 28px "Microsoft YaHei"'
    board.fillText('竹井久  /  同倍率眼部特写',32,52)
    board.fillStyle='#c6bfcd';board.font='20px "Microsoft YaHei"'
    board.fillText('3840 × 2160    ·    头高 68%    ·    正视    ·    100% 原像素裁切',32,92)
  })
  for(const old of [true,false]){
    const src=path.join(out,old?'review/previous-runtime':'studio')
    const files=['face','arms','legs','art','mesh',...(old?[]:['locks','tails','portrait']),'render']
    for(const file of files)await page.addScriptTag({path:path.join(src,file+'.js')})
    await page.evaluate(async old=>{
      const x=old?32:824
      const c=document.createElement('canvas');c.width=3840;c.height=2160
      const actor=await openPerformer(c)
      actor.draw({form:.46,pupil:1,open:0},{x:400,height:280/.68,center:164+280*.095/.68})
      board.fillStyle=old?'#d4c8d3':'#ffc58a';board.font='600 23px "Microsoft YaHei"'
      board.fillText(old?'重构前    /    固定表情贴图':'重构后    /    实时矢量绘制',x,154)
      board.drawImage(c,1286,725,768,540,x,178,768,540)
    },old)
  }
  const png=await page.evaluate(()=>board.canvas.toDataURL().split(',')[1])
  fs.writeFileSync(path.join(out,'review/portrait/Before_After.png'),Buffer.from(png,'base64'))
}finally{await b.close()}
