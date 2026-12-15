import {createRequire} from 'node:module'
import {fileURLToPath,pathToFileURL} from 'node:url'
import {execFileSync} from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
const req=createRequire(import.meta.url)
const here=path.dirname(fileURLToPath(import.meta.url))
const out=path.resolve(here,'../../output/Hisa_KeyRig')
const web=path.join(out,'studio')
const dest=path.join(out,'native')
const parts=path.join(dest,'parts')
export async function browser(){
  process.env.PLAYWRIGHT_BROWSERS_PATH ||= path.join(process.env.USERPROFILE,'AppData/Local/ms-playwright')
  let pw
  try{pw=req('playwright')}catch{
    const p=execFileSync('python',['-c','import pathlib,playwright;print(pathlib.Path(playwright.__file__).parent/"driver/package")'],{encoding:'utf8'}).trim()
    pw=req(p)
  }
  return pw.chromium.launch({headless:true,args:['--enable-unsafe-swiftshader','--allow-file-access-from-files']})
}
async function bake(){
  fs.mkdirSync(parts,{recursive:true})
  const b=await browser()
  try{
    const page=await b.newPage()
    await page.goto(pathToFileURL(path.join(web,'art/front.png')).href)
    for(const lib of ['face','arms','legs','art','mesh','bind'])await page.addScriptTag({path:path.join(here,lib+'.js')})
    const model=await page.evaluate(async()=>{
      const art={}
      for (const id of ['front','turn','body']){
        const img=art[id]=new Image()
        img.src=id+'.png';await img.decode()
      }
      window.baked=bakeHisa(art)
      return baked.model
    })
    const png=(p,data)=>fs.writeFileSync(p,Buffer.from(data.split(',')[1],'base64'))
    png(path.join(dest,'texture.png'),await page.evaluate(()=>baked.atlas.toDataURL()))
    for(const [i,m] of model.meshes.entries()){
      const pngUrl=await page.evaluate(i=>baked.nodes[i].canvas.toDataURL(),i)
      png(path.join(dest,m.png),pngUrl)
    }
    const target=path.join(dest,'model.json')
    fs.writeFileSync(target,JSON.stringify(model))
    console.log(target,model.meshes.length,'meshes',Object.keys(model.parameters).length,'axes')
  }finally{await b.close()}
}
if(process.argv[1]===fileURLToPath(import.meta.url))await bake()
