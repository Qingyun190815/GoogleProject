// 竹井久 · 夕照 — portrait coordinates are the 1122 × 1402 front drawing.
// All head paths are rasterised only by the final output canvas.
;(()=>{
'use strict'
const {abs,min,max,cos,sin}=Math
// Lower the complete portrait and its cast shadow in body coordinates.
// Leave the collar, head scale and the local jaw curve unchanged.
const neckInset=7.5
const sat=v=>min(1,max(0,v))
const ease=(v,a,b)=>{const t=sat((v-a)/(b-a));return t*t*(3-2*t)}
// LK and RK refer to the left and right sides of the illustration.
// Each row contains the left, right, raised and lowered key offsets and the
// mixed horizontal/vertical correction. Neutral is the original control point.
// The cheek silhouette, jaw tip and facial features are not a shared skin.
const keys={
  templeL: [-26, 1, 14, 0, -3,-23,  4,29, -4, 4],
  templeR: [-14, 0, 26, 1,  3,-23, -4,29, -4,-4],
  cheekL:  [-30,-3,  7, 3,  2,-29, -1,19, -4, 7],
  cheekR:  [ -7, 3, 30,-3, -2,-29,  1,19, -4,-7],
  jawL:    [-32, 0, 20, 7,  6,-33, -3,14, -5, 3],
  jawR:    [-20, 7, 32, 0, -6,-33,  3,14, -5,-3],
  chin:    [-56,-6, 56,-6,  0,-34,  0,19, -6, 0],
  earL:    [-10,-2, 12, 2,  0,  6,  0,-6,  1, 0],
  earR:    [-12, 2, 10,-2,  0,  6,  0,-6,  1, 0],
  eyeL:    [-48,-2, 65, 2,  2,-46,  1,42, -6, 9],
  eyeR:    [-65, 2, 48,-2, -2,-46, -1,42, -6,-9],
  browL:   [-48,-1, 62, 2,  3,-43,  2,45, -5,10],
  browR:   [-62, 2, 48,-1, -3,-43, -2,45, -5,-10],
  nose:    [-89,-5, 89,-5,  0,-52,  0,39, -8, 0],
  mouth:   [-72,-7, 72,-7,  0,-44,  0,25, -7, 0],
  blushL:  [-40,-3, 56, 2,  1,-42,  0,32, -4, 8],
  blushR:  [-56, 2, 40,-3, -1,-42,  0,32, -4,-8]
}
function rig(p,fit){
  const X=p.yaw,Y=p.pitch,H=p.hair||{}
  const angle=-fit.roll*1.47*p.roll+.041*p.shoulder+.009*p.weight
  const delta={}
  for(const name in keys){
    const v=keys[name]
    // Quadratic interpolation passes through the three keys on each axis.
    const t=i=>(v[2+i]-v[i])*X*.5+(v[2+i]+v[i])*X*X*.5+
      (v[6+i]-v[4+i])*Y*.5+(v[6+i]+v[4+i])*Y*Y*.5+v[8+i]*X*Y
    delta[name]=[t(0),t(1)]
  }
  function at(name,x,y){
    const [dx,dy]=delta[name], tip=name==='chin',jaw=name.startsWith('jaw')
    const s=name.endsWith('L')?-1:1
    const smile=p.smile||0
    return [x+dx+(jaw?-s*p.open*1.6:name.startsWith('cheek')?s*smile*2:0),
      y+dy+(tip?9:jaw?4:0)*p.open-(name.startsWith('cheek')?4*smile:0)]
  }
  // Parallax for the crown, undercut and free locks. Keep all roots and the
  // fastening points registered while allowing independent movement at the ends.
  function lock(type,x,y){
    const s=x<566?-1:1,k=s<0?'R':'L',dx=x-566
    const down=ease(y,40,380), over=ease(y,374,611), base=ease(y,451,613)
    const out=ease(abs(dx),135,293)
    const end=(H['back'+k]||0)*.41
    const cover=(1-ease(y,306,475))*(1-out)
    const front=type!=='back'
    const depth=front? (21+down*23)*(1-out*.82)+cover*10 : 2-out*5
    let a=x+X*(depth*(1-over)+12*over)-X*X*dx*.027
    if(type==='curl'||type==='silk')a+=X*(1-out)*down*(1-over)*(s*X<0?22:9)
    let b=y+Y*(front?(12+down*18)*(1-.83*out)*(1-over):4)*(1-base)-Y*base*3
    b+=X*dx*.012+Y*X*(-dx*.033)*(1-out)*down
    const side=H['side'+k]||0,fringe=H['fringe'+k]||0
    const f=ease(y,83,328)
    let move=side*.6*down
    if(type==='back')move=side*down*.35
    if(type==='bang')move=(H.center||0)*ease(y,95,255)
    if(type==='fringe')move=fringe*f
    if(type==='silk')move=(side*1.35+fringe*.45)*f
    if(type==='curl')move=(.88*side+.28*fringe)*f
    if(type==='loop')move=side*1.22*down
    const offset=move*(1-base)+base*end
    return [a+offset,b-.17*abs(offset)*(1-base)]
  }
  function tail(s,x,y){
    const k=s<0?'R':'L', cx=s<0?416:716,cy=614,t=sat((y-cy)/309)
    const root=lock('back',cx,cy),v=x-cx,u=y-cy
    const a=-angle*t*.88, bend=(H['back'+k]||0)*t*(1-t)*1.4+(H['tailTip'+k]||0)*t*t
    return [root[0]+v*cos(a)-u*sin(a)+bend-8*X*t,
      root[1]+u*cos(a)+v*sin(a)-abs(bend)*.23]
  }
  return {at,angle,tail,lock}
}
// The hair painter uses the same curve interpreter, but its own projections.
const cache=new Map()
function curve(d,project){
  let parts=cache.get(d)
  if(!parts){
    parts=d.match(/[MLCQZ]|-?(?:\d*\.)?\d+/g).map(a=>a.length===1&&a>='A'?a:Number(a))
    cache.set(d,parts)
  }
  const path=new Path2D()
  let n=0
  function pt(){return project(parts[n++],parts[n++])}
  while(n<parts.length){
    const a=parts[n++]
    if(a==='M')path.moveTo(...pt())
    else if(a==='L')path.lineTo(...pt())
    else if(a==='C')path.bezierCurveTo(...pt(),...pt(),...pt())
    else if(a==='Q')path.quadraticCurveTo(...pt(),...pt())
    else if(a==='Z')path.closePath()
    else throw new Error('Invalid curve at '+n+' in '+d)
  }
  return path
}
function outline({at}){
  const path=new Path2D()
  const [cx,cy]=at('chin',566,591)
  // Continue both tangents in the posed coordinates. Each side of the chin
  // contracts with its own jaw so the shorter side stays round on a turn.
  const extend=([x,y],[u,v],scale)=>[x+(x-u)*scale,y+(y-v)*scale]
  function side(jaw,cheek){
    const span=.31*(jaw[0]-cx)
    const end=[cx+span,cy-10.5],control=[cx+.22*span,cy+3.5]
    return {jaw,cheek,end,control,outer:extend(jaw,cheek,.54),inner:extend(end,control,.94)}
  }
  const R=side(at('jawR',686,527),at('cheekR',728,485))
  const L=side(at('jawL',452,530),at('cheekL',422,494))
  const start=at('templeL',389,352)
  path.moveTo(...start)
  path.bezierCurveTo(...at('templeL',374,134),...at('templeR',673,27),...at('templeR',735,335))
  path.bezierCurveTo(...at('templeR',755,387),...R.cheek,...R.jaw)
  path.bezierCurveTo(...R.outer,...R.inner,...R.end)
  path.bezierCurveTo(...R.control,...L.control,...L.end)
  path.bezierCurveTo(...L.inner,...L.outer,...L.jaw)
  path.bezierCurveTo(...L.cheek,...at('templeL',384,397),...start)
  path.closePath()
  return {path,cx,cy}
}
function face(g,p,r,locks,path){
  const {at}=r,X=p.yaw,Y=p.pitch
  function spot(x,y,rx,ry,c){
    g.save();g.translate(x,y);g.scale(rx,ry)
    const m=g.createRadialGradient(0,0,0,0,0,1)
    m.addColorStop(0,c);m.addColorStop(1,c.slice(0,7)+'00')
    g.fillStyle=m;g.fillRect(-1,-1,2,2);g.restore()
  }
  function paint(d,c){g.fillStyle=c;g.fill(new Path2D(d))}
  const outside=new Path2D(path)
  outside.rect(230,0,670,690)
  function ear(s){
    g.save()
    g.clip(outside,'evenodd')
    g.translate(...at(s<0?'earL':'earR',s<0?421:746,s<0?452:438));g.scale(s*(1-.22*s*X),1)
    const ear=new Path2D('M-30 -26 C-8 -47 25 -48 26 -18 Q26 32 -30 52Z')
    g.fillStyle='#fac1a9';g.fill(ear);g.strokeStyle='#6e3432';g.lineWidth=1.7;g.stroke(ear)
    paint('M4 -12 Q17 -42 21 -22 Q24 -9 11 7 Q12 -8 4 -12','#cf7868')
    paint('M4 1 Q21 -3 7 20 L-3 27Z','#ea9a86')
    g.restore()
  }
  g.save();g.clip(path)
  const light=g.createLinearGradient(362+38*X,368,759+38*X,344)
  ;['#fff4d1','#ffdac7','#ffd7c5','#ffd2c1','#edaa9a'].forEach((c,i)=>light.addColorStop(i/4,c))
  g.fillStyle=light;g.fillRect(280,65,600,630)
  spot(547+X*56,519+Y*30,186,128,'#ff85792d')
  spot(557+X*33,346+Y*27,183,170,'#fff2d652')
  spot(705+X*50,410,158,267,'#fa98802c')
  g.save();g.translate(6,-3);g.strokeStyle='#fffcd3ee';g.lineWidth=5;g.stroke(path);g.restore()
  locks.shadow(path)
  function place(name,x,y,fn){
    g.save()
    const s=name.endsWith('L')?-1:name.endsWith('R')?1:0
    g.translate(...at(name,x,y))
    const sx=s?1-s*X*.135-X*X*.083:1-.16*X*X
    g.transform(sx,-s*.082*Y-.02*X,-X*(y-402)*.00065,1-Y*.035-.06*Y*Y,0,0)
    g.translate(-x,-y);fn();g.restore()
  }
  for(const s of [-1,1]){
    const l=s<0,k=l?'L':'R',x=l?460:666
    place('blush'+k,x,461,()=>{
      g.save()
      g.globalAlpha=sat(.61+.32*(p.smile||0)+.38*(p.shy||0))
      spot(x,465,76,56,'#ff756b6b')
      spot(x,462,52,34,'#ff8e9a61')
      g.strokeStyle='#f9868078';g.lineWidth=1.05
      for(let i=-2;i<=2;i++){
        const u=x+10*i,v=458+abs(i*2)
        g.beginPath();g.moveTo(u+3,v-6);g.lineTo(u-4,v+10-abs(i)*2);g.stroke()
      }
      g.restore()
    })
    place('eye'+k,l?465:656,l?394:393,()=>hisaExpression(g,p,'eye'+k))
  }
  place('nose',565,473,()=>{
    spot(564,479,31,20,'#ff91803d')
    g.save();g.translate(564,476);g.scale(1+.05*X,1-Y*.16)
    paint('M-3 -19 Q-18 -6 -5 2 Q4 7 -3 -19','#fff5d7')
    paint('M-1 -2 Q-8 5 2 10 L2 3Z','#ec917b')
    paint('M.5 -3 Q-2 4 1.5 10 Q2 3 .5 -3','#843633')
    g.restore()
  })
  place('mouth',567,532,()=>hisaExpression(g,p,'mouth'))
  g.restore()
  g.lineWidth=1.85;g.strokeStyle='#582827';g.stroke(path)
  locks.front(ear)
  // A faint brow remains visible through thin locks, as in the full-size key.
  g.save();g.clip(path)
  for(const s of [-1,1]){
    const k=s<0?'L':'R'
    place('brow'+k,s<0?455:666,s<0?310:309,()=>hisaExpression(g,p,'brow'+k))
  }
  g.restore()
}
// Follow the collar in the shirt's drawing coordinates. Only the upper neck
// yields to the head, so the two ends of the neckline stay on the sailor collar.
function drawNeck(g,p,pose,align,jaw){
  const world=g.getTransform()
  const shirt=(x,y)=>pose.vertex({space:'torso'},x,y)
  const [x,y]=shirt(566,646),[u,v]=shirt(666,646),[a,b]=shirt(566,746)
  g.save()
  g.translate(x,y)
  g.transform((u-x)/100,(v-y)/100,(a-x)/100,(b-y)/100,0,0)
  g.translate(-566,-646)
  const shift=9*p.yaw+5*p.roll
  const project=(x,y)=>[x+shift*ease(y,682,550),y]
  function paint(d,c){g.fillStyle=c;g.fill(curve(d,project))}
  const neck=curve('M503 498 C505 562 518 620 501 661 Q496 674 479 685 Q491 717 506 754 Q566 728 631 754 Q645 716 658 685 Q642 676 636 661 C619 619 631 562 634 498Z',project)
  const skin=g.createLinearGradient(567,542,567,751)
  skin.addColorStop(0,'#c17b69');skin.addColorStop(.32,'#eca38e')
  skin.addColorStop(.63,'#fbc1a9');skin.addColorStop(.87,'#ffd8c1');skin.addColorStop(1,'#ffdeca')
  g.fillStyle=skin;g.fill(neck)
  g.save();g.clip(neck)
  const side=g.createLinearGradient(493,670,640,670)
  side.addColorStop(0,'#fff2c7cd');side.addColorStop(.33,'#ffe3bc00')
  side.addColorStop(.62,'#ab484500');side.addColorStop(1,'#ab484533')
  g.fillStyle=side;g.fillRect(450,483,240,300)
  paint('M494 563 C513 651 510 671 490 696 L473 680Z','#fff7cd98')
  paint('M628 562 Q621 656 656 684 L651 705 Q634 700 621 655Z','#c9635440')
  paint('M505 625 C517 660 532 693 553 717 Q536 709 519 672Z','#fff5d832')
  paint('M627 627 Q616 681 581 717 Q598 693 608 663Z','#c666571f')
  // Project the posed jaw into the clip, feathering the cast shadow in
  // portrait units so close-ups have the same falloff as the full figure.
  g.save();g.setTransform(world);align()
  // Canvas shadows are measured in device pixels and do not rotate with the jaw.
  const transform=g.getTransform(),scale=Math.hypot(transform.a,transform.b)
  g.shadowBlur=scale*14
  g.shadowOffsetX=scale*3.5
  g.shadowOffsetY=scale*10
  g.shadowColor='#893d3c8c';g.fillStyle='#893d3c';g.fill(jaw)
  g.restore()
  paint('M488 698 Q503 706 522 705 C536 705 545 715 555 717 Q541 716 528 710 Q506 710 488 702Z','#ca796444')
  paint('M647 698 Q631 706 611 706 C597 706 592 715 579 718 Q595 715 605 711 Q632 711 647 704Z','#c06b5c44')
  paint('M489 702 C519 714 527 699 553 717 C530 703 522 715 489 702Z M644 703 C615 714 609 698 581 718 C606 704 615 717 644 703Z','#944e49a3')
  paint('M501 710 Q532 709 546 719 Q530 713 501 713Z M591 718 Q606 711 632 711 Q608 715 591 718Z','#fff3daa0')
  g.restore()
  g.strokeStyle='#89423c';g.lineWidth=1.55;g.stroke(neck)
  g.restore()
}
function draw(g,p,fit,pose){
  const r=rig(p,fit)
  const origin=pose.origin
  g.save()
  function align(){
    g.translate(origin[0]+4*p.yaw,origin[1]+neckInset+2*p.pitch)
    g.scale(.477,.477);g.translate(0,-38);g.rotate(r.angle);g.translate(-566,-571)
  }
  g.lineJoin=g.lineCap='round'
  const {path}=outline(r)
  drawNeck(g,p,pose,align,path)
  align()
  const locks=hisaLocks(g,p,r.lock,curve)
  locks.back()
  face(g,p,r,locks,path)
  hisaTails(g,p,r.tail,curve)
  g.restore()
}
window.hisaPortrait={draw,rig}
})()
