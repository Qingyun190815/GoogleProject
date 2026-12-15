// Bake ArtMesh keys from the same bone pivots and reference anchors as the live stage.
;(()=>{
'use strict'
const param={
  AngleX:[-30,0,30],AngleY:[-30,0,30],AngleZ:[-30,0,30],
  EyeLOpen:[0,1,1],EyeROpen:[0,1,1],EyeBallX:[-1,0,1],EyeBallY:[-1,0,1],
  BrowLY:[-1,0,1],BrowRY:[-1,0,1],MouthOpenY:[0,0,1],MouthForm:[-1,0,1],
  Cheek:[0,0,1],BodyAngleX:[-10,0,10],BodyAngleZ:[-10,0,10],Breath:[0,0,1],
  HairFront:[-1,0,1],HairSwingL:[-1,0,1],HairSwingR:[-1,0,1],
  Ribbon:[-1,0,1],Skirt:[-1,0,1],ArmL:[0,0,1],ArmR:[0,0,1],
  ElbowL:[0,0,1],ElbowR:[0,0,1],HandL:[-1,0,1],HandR:[-1,0,1]
}
function frame(key,v){
  const a={AngleX:{yaw:v},AngleY:{pitch:-v},AngleZ:{roll:-v*.92},
    BodyAngleX:{body:v*.68,weight:v*.62},BodyAngleZ:{shoulder:-v*.79},
    Breath:{breath:v*1.4},HairFront:{hair:{center:v*8,fringeL:v*6,fringeR:v*6}},
    HairSwingL:{hair:{backL:v*12,tailTipL:v*26}},HairSwingR:{hair:{backR:v*12,tailTipR:v*26}},
    Ribbon:{hair:{ribbonL:v*25,ribbonR:v*23}},Skirt:{hair:{skirt:v*21,hem:v*7,pleatL:v*8,pleatR:v*8}}}
  for(const k of ['L','R']){
    a['Arm'+k]={['arm'+k]:v*.53}
    a['Elbow'+k]={['flex'+k]:v*.42}
    a['Hand'+k]={['wrist'+k]:v*.77}
  }
  return a[key]||{}
}
const headAxes=['AngleX','AngleY','AngleZ','BodyAngleX']
const trunkAxes=['BodyAngleX','BodyAngleZ','Breath']
function axes(n){
  const k=n.s<0?'R':'L'
  switch(n.space){
    case 'head':return headAxes.concat(n.id==='Bangs'?['HairFront']:[],n.extra||[])
    case 'tail':return headAxes.concat('HairSwing'+k)
    case 'scarf':return [...trunkAxes,'Ribbon']
    case 'neck':return [...trunkAxes,'AngleX','AngleZ']
    case 'torso':return trunkAxes
    case 'skirt':return ['BodyAngleX','Skirt']
    case 'legs':return ['BodyAngleX']
    case 'sleeve':return [...trunkAxes,'Arm'+k]
    case 'arm':return [...trunkAxes,'Arm'+k,...(n.bone>0?['Elbow'+k]:[]),...(n.bone>1?['Hand'+k]:[])]
    default:return []
  }
}
function faceLayers(front){
  const layers=[]
  function add(id,layer,box,p,extra,mod,alpha,mask){
    const [x,y,r,b]=box,canvas=document.createElement('canvas')
    canvas.width=r-x;canvas.height=b-y
    const g=canvas.getContext('2d');g.translate(-x,-y)
    hisaFeatures(g,{...HisaMesh.neutral,...p},front,layer)
    layers.push({id,group:'Expression',space:'head',canvas,box,step:23,extra,mod,alpha,mask})
  }
  add('Blush','blush',[398,413,734,511],{shy:1},['Cheek'],null,{base:0,Cheek:[0,1]})
  for(const side of ['L','R']){
    const l=side==='L',k=l?'R':'L', eye='Eye'+k+'Open', brow='Brow'+k+'Y'
    const box=l?[381,328,530,444]:[596,328,744,444]
    const lid=(x,y,key,v)=>[x,key===eye?y+(413-y)*.95:y]
    add('White'+k,'white'+side,box,{},[eye],lid,{base:1,[eye]:[0,1]})
    add('Iris'+k,'iris'+side,box,{},['EyeBallX','EyeBallY',eye],
      (x,y,key,v)=>[x+(key==='EyeBallX'?v*15:0),y-(key==='EyeBallY'?v*10:0)],{base:1,[eye]:[0,1]},'White'+k)
    add('Lash'+k,'lid'+side,box,{},[eye],lid,{base:1,[eye]:[0,1]})
    add('Closed'+k,'lid'+side,box,{['blink'+side]:1},[eye],null,{base:0,[eye]:[1,0]})
    add('Brow'+k,'brow'+side,l?[375,288,542,349]:[579,288,749,349],{},[brow],
      (x,y,key,v)=>[x,y-(key===brow?v*12:0)])
  }
  const mouth=(open)=>(x,y,key,v)=>[x+(key==='MouthForm'?(x-567)*v*.12:0),
    y+(key==='MouthForm'?-Math.min(1,Math.abs(x-567)/34)*v*8:0)+(key==='MouthOpenY'&&open?(y-532)*1.85:0)]
  add('MouthLine','mouth',[509,506,623,579],{},['MouthForm','MouthOpenY'],mouth(false),{base:1,MouthOpenY:[1,0]})
  add('MouthOpen','mouth',[509,505,623,578],{open:1,tongue:.5,teeth:.65},['MouthForm','MouthOpenY'],mouth(true),{base:0,MouthOpenY:[0,1]})
  return layers
}
const scale=2,dx=401,dy=0
const asXY=(x,y)=>[x*scale+dx,y*scale+dy]
const round=v=>Math.round(v*1000)/1000
function bake(art){
  const guide=HisaMesh.fit(art), bind=HisaMesh.skin({},guide)
  const nodes=hisaArtwork(art).filter(n=>!n.webOnly).concat(faceLayers(art.front))
  const atlas=document.createElement('canvas');atlas.width=atlas.height=4096
  const g=atlas.getContext('2d')
  let tx=10,ty=10,h=0
  for(const n of [...nodes].sort((a,b)=>b.canvas.height-a.canvas.height)){
    const c=n.canvas
    if(tx+c.width+8>=atlas.width){tx=10;ty+=h+16;h=0}
    if(ty+c.height+8>=atlas.height)throw Error('Texture overflow: '+n.id)
    n.rect=[tx,ty,c.width,c.height]
    g.drawImage(c,tx,ty);tx+=c.width+16;h=Math.max(h,c.height)
  }
  const meshes=nodes.map(n=>{
    // Native keyform products grow multiplicatively. Keep the facial grid dense
    // and decimate only the large rigid panels in this edit-friendly export.
    n.step=n.space==='head'&&n.group==='Head'?29:n.space==='tail'?28:n.step
    HisaMesh.grid(n)
    const {id,rect,group,box}=n,params={},uvs=[],indices=Array.from(n.indices)
    for(let j=0;j<n.uv.length;j+=2)uvs.push((rect[0]+n.uv[j]-box[0])/4096,(rect[1]+n.uv[j+1]-box[1])/4096)
    function sample(key,v){
      const pose=key?HisaMesh.skin(frame(key,v),guide):bind,vs=[]
      for(let j=0;j<n.uv.length;j+=2){
        let x=n.uv[j],y=n.uv[j+1]
        if(n.mod&&key)[x,y]=n.mod(x,y,key,v)
        if(n.id==='MouthOpen'&&key!=='MouthOpenY')y=532+(y-532)*.34
        else if(n.id==='MouthOpen')y=532+(y-532)/2.85
        const [u,t]=asXY(...pose.vertex(n,x,y));vs.push(round(u),round(t))
      }
      return vs
    }
    const vertices=sample()
    const bounds=[vertices[0],vertices[1],round(vertices.at(-2)-vertices[0]),round(vertices.at(-1)-vertices[1])]
    for(const key of axes(n)){
      const [lo,def,hi]=param[key],row={}
      if(lo!==def)row.min=sample(key,-1)
      if(hi!==def)row.max=sample(key,1)
      if(n.alpha?.[key]) [row.minOpacity,row.maxOpacity]=n.alpha[key]
      params['Param'+key]=row
    }
    return {id,group,vertices,params,indices,uvs,rect,mask:n.mask,opacity:n.alpha?.base??1,bounds,png:'parts/'+id+'.png'}
  })
  const parameters={}
  for(const [id,[min,def,max]] of Object.entries(param))parameters['Param'+id]={min,default:def,max}
  return {model:{width:2420,height:3888,texture:'texture.png',parameters,meshes},nodes,atlas}
}
window.bakeHisa=bake
})()
