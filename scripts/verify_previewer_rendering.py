"""Browser regression for the actual previewer's flexible renderer.

Needs the optional development dependency: pip install playwright
Uses the Playwright Chromium browser, serves the previewer in-process,
and freezes animation time. No microphone or external service is used.
"""
from __future__ import annotations
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/playwright"

PROBE = r"""() => {
  const pattern = document.createElement('canvas');
  pattern.width = 144; pattern.height = 288;
  const p = pattern.getContext('2d');
  for (let y=0;y<288;y++) {
    p.fillStyle = `rgb(${30+y%180},${60+y%110},110)`;
    p.fillRect(0,y,144,1);
  }
  p.fillStyle='#161b25';
  for (let x=9;x<144;x+=18) p.fillRect(x,0,2,288);
  const part = {id:'__regression',img:pattern,x:70,y:40,w:144,h:288};
  layerMap.__regression = part;
  ctx.setTransform(1,0,0,1,0,0);
  ctx.globalAlpha = 1;
  ctx.globalCompositeOperation = 'source-over';
  ctx.clearRect(0,0,canvas.width,canvas.height);
  ctx.drawImage(pattern,part.x,part.y,part.w,part.h);
  const expected=ctx.getImageData(60,30,164,308).data;
  ctx.clearRect(0,0,canvas.width,canvas.height);
  drawFlexibleStrip('__regression',{rigidTop:.28});
  const actual=ctx.getImageData(60,30,164,308).data;
  let sum=0,max=0,changed=0;
  for(let i=0;i<expected.length;i++) {
    const d=Math.abs(expected[i]-actual[i]);sum+=d;max=Math.max(max,d);if(d>2)changed++;
  }
  const identity={meanError:sum/expected.length,maxError:max,changedChannels:changed};
  ctx.clearRect(0,0,canvas.width,canvas.height);
  const solid=document.createElement('canvas');solid.width=144;solid.height=288;
  const sc=solid.getContext('2d');sc.fillStyle='#a94e59';sc.fillRect(0,0,144,288);
  layerMap.__regression.img=solid;
  const o={rigidTop:.28,sway1:70,sway2:-25,tipDy:60};
  drawFlexibleStrip('__regression',o);
  const rgba=ctx.getImageData(0,0,canvas.width,canvas.height).data;
  function point(y) {
    const t=(y-part.y)/part.h,u=Math.max(0,(t-o.rigidTop)/(1-o.rigidTop));
    const u1=Math.pow(u,1.65),u2=Math.pow(u,2.55);
    const dx=u1*o.sway1+(u2-.35*u1)*o.sway2;
    return {x:part.x+dx,y:y-Math.abs(dx)*.12+u1*o.tipDy};
  }
  let holes=0,samples=0;
  const yMin=Math.ceil(point(part.y).y)+4,yMax=Math.floor(point(part.y+part.h).y)-4;
  for(let dy=yMin;dy<yMax;dy++) {
    let lo=part.y,hi=part.y+part.h;
    for(let j=0;j<24;j++){const mid=(lo+hi)/2;if(point(mid).y<dy+.5)lo=mid;else hi=mid;}
    const edge=point((lo+hi)/2).x;
    for(let dx=Math.ceil(edge+20);dx<Math.floor(edge+part.w-20);dx++) {
      samples++;if(rgba[(dy*canvas.width+dx)*4+3]<250)holes++;
    }
  }
  delete layerMap.__regression;
  return {identity,coverage:{holes,samples},backend:typeof warpRenderer!=='undefined'?warpRenderer.backend:'legacy-strips'};
}"""

POSE_PROBE = r"""([name,a,zoom]) => {
  Object.assign(opts,{mouseTrack:false,autoBlink:false,zoom,panX:0,panY:zoom>2?640:160});
  Object.assign(params,{angleX:a[0],angleY:a[1],angleZ:a[2],bodyX:a[3],bodyZ:a[4],eyeOpen:name==='zoom-mouth'?0:name==='half-blink'?.25:1,eyeX:0,eyeY:0,mouthOpen:name==='zoom-mouth'?.8:0,shy:name==='neutral'?0:1,targetShy:name==='neutral'?0:1});
  for(const spring of Object.values(springs))Object.assign(spring,{p1:name==='neutral'?0:18,p2:name==='neutral'?0:-6,v1:0,v2:0});
  stageWrap.className=name==='opposite'||name==='zoom-mouth'?'bg-dark':'bg-pink';
  const matrices={},hair=[], originalLayer=drawLayer,originalWarp=warpRenderer.draw;
  let neck,tuft,backfill;
  drawLayer=function(id,o){
    if(['Face_Base','Brow_R','Brow_L','Nose_Point','Sailor_Collar'].includes(id))matrices[id]=ctx.getTransform();
    if(id==='Hair_Fringe_Blink_Backfill')backfill={alpha:o.alpha,loaded:!!layerMap[id],matrix:ctx.getTransform()};
    return originalLayer(id,o);
  };
  warpRenderer.draw=function(c,l,f){
    if(l.id==='Neck_Skin')neck={field:f,matrix:c.getTransform(),layer:l};
    if(l.id.startsWith('Hair_')&&l.id!=='Hair_Tuft_R')hair.push({field:f,matrix:c.getTransform()});
    if(l.id==='Hair_Tuft_R')tuft={field:f,layer:l};
    return originalWarp(c,l,f);
  };
  try{lastTime=0;window.__regressionFrame(0);}
  finally{drawLayer=originalLayer;warpRenderer.draw=originalWarp;}
  const distance=(p,q)=>Math.hypot(p.x-q.x,p.y-q.y);
  const matrixError=(a,b)=>Math.max(...['a','b','c','d','e','f'].map(k=>Math.abs(a[k]-b[k])));
  const head=matrices.Face_Base;
  const headMatrixError=Math.max(...['Brow_R','Brow_L','Nose_Point'].map(id=>matrixError(head,matrices[id])),...hair.map(h=>matrixError(head,h.matrix)));
  const anchorError=(x,y,m)=>distance(neck.matrix.transformPoint(neck.field.map(x,y)),m.transformPoint({x,y}));
  const neckAnchors={headError:anchorError(768,510,head),collarError:anchorError(768,656,matrices.Sailor_Collar)};
  // Sample the actual opaque neck texture, not an unrelated synthetic field.
  const n=neck.layer, scratch=document.createElement('canvas');scratch.width=n.img.naturalWidth;scratch.height=n.img.naturalHeight;
  const sc=scratch.getContext('2d');sc.drawImage(n.img,0,0);const rgba=sc.getImageData(0,0,scratch.width,scratch.height).data;
  let minDeterminant=Infinity,folded=0,samples=0;
  for(let py=2;py<scratch.height-2;py+=4)for(let px=2;px<scratch.width-2;px+=4){
    if(rgba[(py*scratch.width+px)*4+3]<128)continue;
    const x=n.x+(px+.5)/2,y=n.y+(py+.5)/2;
    const p=neck.field.map(x,y),u=neck.field.map(x+.25,y),v=neck.field.map(x,y+.25);
    const det=((u.x-p.x)*(v.y-p.y)-(u.y-p.y)*(v.x-p.x))/.0625;
    samples++;minDeterminant=Math.min(minDeterminant,det);if(det<=0)folded++;
  }
  const rootX=tuft.layer.x+tuft.layer.w,rootY=tuft.layer.y+tuft.layer.h/2;
  const tuftRootError=distance(tuft.field.map(rootX,rootY),hair[0].field.map(rootX,rootY));
  const sameHairField=hair.length===6&&hair.every(h=>h.field===hair[0].field);
  const textureMismatches=manifest.layers.filter(l=>{
    const p=layerMap[l.id];return !p||p.img.naturalWidth!==l.orig_w||p.img.naturalHeight!==l.orig_h||l.w*2!==l.orig_w||l.h*2!==l.orig_h;
  }).map(l=>l.id);
  const eyeDensity=['R','L'].every(side=>{
    const l=layerMap[`Eye_${side}_Sclera`],s=side==='R'?eyeClipR:eyeClipL;
    return s.width===Math.ceil(l.w+80)*manifest.texturePixelRatio&&s.height===Math.ceil(l.h+80)*manifest.texturePixelRatio;
  });
  const backfillValid=backfill&&backfill.loaded&&matrixError(head,backfill.matrix)<.01&&(name==='zoom-mouth'?backfill.alpha===1:name==='half-blink'?backfill.alpha>0&&backfill.alpha<1:backfill.alpha===0);
  return {name,zoom,headMatrixError,sameHairField,tuftRootError,neckAnchors,neckMesh:{minDeterminant,folded,samples},textureCount:manifest.layers.length,textureMismatches,eyeDensity,backfillValid,backfillAlpha:backfill&&backfill.alpha};
}"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label",default="current")
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self,*args):
            pass
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=str(ROOT/"v4_rig_previewer")))
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    errors=[]
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,args=["--enable-unsafe-swiftshader"])
            page=browser.new_page(viewport={"width":1113,"height":851},device_scale_factor=2)
            page.on("pageerror",lambda error:errors.append(str(error)))
            page.add_init_script("window.requestAnimationFrame=cb=>{window.__regressionFrame=cb;return 1;}")
            page.goto(f"http://127.0.0.1:{server.server_port}")
            page.wait_for_function("window.__regressionFrame && document.querySelector('#loading.hidden')",polling=50)
            result=page.evaluate(PROBE)
            result["poses"]=[]
            for name,angles,zoom in (("neutral",[0,0,0,0,0],1.35),("detail",[-24,12,-12,-5,-3],1.35),("opposite",[24,-15,15,5,3],1.35),("extreme-right",[30,-30,30,10,10],1.35),("extreme-left",[-30,30,-30,-10,-10],1.35),("half-blink",[-15,10,-8,-4,-2],2.4),("zoom-mouth",[0,0,0,0,0],2.4)):
                result["poses"].append(page.evaluate(POSE_PROBE,[name,angles,zoom]))
                page.locator("#stage-wrap").screenshot(path=str(OUT/f"{args.label}-{name}.png"))
            result["page_errors"]=errors
            result["passed"]=(result["identity"]["maxError"]<=1 and result["coverage"]["holes"]==0 and not errors and all(
                p["headMatrixError"]<.01 and p["sameHairField"] and p["tuftRootError"]<.01
                and max(p["neckAnchors"].values())<.01 and p["neckMesh"]["samples"]>0 and p["neckMesh"]["folded"]==0
                and p["textureCount"]==58 and not p["textureMismatches"] and p["eyeDensity"] and p["backfillValid"] for p in result["poses"]))
            (OUT/f"{args.label}-rendering.json").write_text(json.dumps(result,indent=2),encoding="utf8")
            print(json.dumps(result))
            browser.close()
    finally:
        server.shutdown();server.server_close()
    raise SystemExit(0 if result["passed"] else 1)


if __name__=="__main__":
    main()
