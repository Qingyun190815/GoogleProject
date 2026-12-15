// Editor texture and physics structures based on Stretchy Studio's MIT format
// documentation. Store independent source layers AND their packed atlas regions.
import assert from 'node:assert/strict'
import {uuid} from './stretchy/xmlbuilder.mjs'

function field(x,parent,type,name,value) {
  const node=x.sub(parent,type,{'xs.n':name})
  if(value!==undefined)node.text=String(value)
  return node
}
function list(x,parent,name,count){
  return x.sub(parent,'carray_list',{'xs.n':name,count:String(count)})
}
function vec(x,parent,name,u,v){
  const node=field(x,parent,'GVector2',name)
  field(x,node,'f','x',u)
  field(x,node,'f','y',v)
}
function affine(x,parent,name,a=1,d=1,e=0,f=0) {
  x.sub(parent,'CAffine',{'xs.n':name,m00:String(a),m01:'0.0',m02:String(e),
    m10:'0.0',m11:String(d),m12:String(f)})
}
export function emitAtlas(x,texture){
  const width=texture.readUInt32BE(16),height=texture.readUInt32BE(20)
  const size={width:String(width),height:String(height)}
  const [,guid]=x.shared('CTextureAtlasGuid',{uuid:uuid(),note:'Hisa_KeyArt'})
  const [img,resource]=x.shared('CImageResource',{...size,type:'INT_ARGB',
    imageFileBuf_size:String(texture.length),previewFileBuf_size:'0'})
  x.sub(img,'file',{'xs.n':'imageFileBuf',path:'texture.png'})
  const [obj,pid]=x.shared('CTextureAtlas')
  field(x,obj,'s','name','Hisa_KeyArt')
  field(x,obj,'i','width',width)
  field(x,obj,'i','height',height)
  x.subRef(obj,'CImageResource',resource,{'xs.n':'cachedAtlasImage'})
  field(x,obj,'b','lockCachedAtlasImage',false)
  x.subRef(obj,'CTextureAtlasGuid',guid,{'xs.n':'guid'})
  const entries=list(x,obj,'modelImages',0)
  const cache=field(x,obj,'CCachedImageManager','cachedImageManager')
  x.sub(cache,'CachedImageType',{'xs.n':'defaultCacheType',v:'SCALE_1'})
  x.subRef(cache,'CImageResource',resource,{'xs.n':'rawImage'})
  const cached=x.sub(cache,'array_list',{'xs.n':'cachedImages',count:'1'})
  const ci=x.sub(cached,'CCachedImage')
  x.subRef(ci,'CImageResource',resource,{'xs.n':'_cachedImageResource'})
  field(x,ci,'b','isSharedImage',true)
  x.sub(ci,'CSize',{'xs.n':'rawImageSize',...size})
  field(x,ci,'i','reductionRatio',1)
  field(x,ci,'i','mipmapLevel',64)
  field(x,ci,'b','hasMargin',false)
  field(x,ci,'b','isCleaned',false)
  affine(x,ci,'transformRawImageToCachedImage')
  field(x,cache,'i','requiredMipmapLevel',64)
  function bind(m,image,inputs,owner) {
    const [ax,ay,aw,ah]=m.rect
    const [cx,cy,cw,ch]=m.bounds
    assert(ax>=0 && ay>=0 && ax+aw<=width && ay+ah<=height)
    const sx=cw/aw, sy=ch/ah, dx=cx-ax*sx, dy=cy-ay*sy
    const entry=x.sub(entries,'ModelImageEntry')
    entries.attrs.count=String(entries.children.length)
    x.subRef(entry,'CTextureAtlas',pid,{'xs.n':'atlas'})
    x.subRef(entry,'CModelImageGuid',image,{'xs.n':'modelImageGuid'})
    affine(x,entry,'atlasLocalToCanvasTransform',sx,sy,dx,dy)
    const transform=field(x,entry,'GTransform2','materialLocalToAtlasTransform')
    vec(x,transform,'position',ax,ay)
    vec(x,transform,'scale',1,1)
    field(x,transform,'f','eulerAngle',0)
    const [region,ref]=x.shared('CTextureInput_TextureAtlasRegion')
    const base=field(x,region,'ACTextureInput','super')
    affine(x,base,'optionalTransformOnCanvas')
    x.subRef(base,'CTextureInputExtension',owner,{'xs.n':'_owner'})
    x.subRef(region,'CTextureAtlasGuid',guid,{'xs.n':'textureAtlasGuid'})
    affine(x,region,'inputImageLocalToCanvasTransform',sx,sy,dx,dy)
    x.subRef(inputs,'CTextureInput_TextureAtlasRegion',ref)
  }
  return {pid,bind}
}

export function emitSettings(x,model,physics,defs) {
  const inputs={X:'SRC_TO_X',Y:'SRC_TO_Y',Angle:'SRC_TO_G_ANGLE'}
  const params=new Map(defs.map(p=>[p.id,p.pid]))
  const settings=physics.PhysicsSettings
  const group=field(x,model,'CPhysicsSettingsSourceSet','physicsSettingsSourceSet')
  const entries=list(x,group,'_sourceCubismPhysics',settings.length)
  for(const p of settings){
    const setting=x.sub(entries,'CPhysicsSettingsSource')
    const label=physics.Meta.PhysicsDictionary?.find(item=>item.Id===p.Id)?.Name??p.Id
    field(x,setting,'s','name',label)
    x.sub(setting,'CPhysicsSettingsGuid',{'xs.n':'guid',uuid:uuid(),note:p.Id})
    x.sub(setting,'CPhysicsSettingId',{'xs.n':'id',idstr:p.Id})
    for(const dir of ['Input','Output']){
      const out=dir==='Output', prop=out?'Destination':'Source'
      const items=list(x,setting,dir.toLowerCase()+'s',p[dir].length)
      for(const v of p[dir]){
        const id=v[prop].Id
        assert(params.has(id) && inputs[v.Type], id)
        const entry=x.sub(items,'CPhysics'+dir)
        x.sub(entry,'CPhysicsDataGuid',{'xs.n':'guid',uuid:uuid(),note:id})
        x.subRef(entry,'CParameterGuid',params.get(id),{'xs.n':prop.toLowerCase()})
        if(out)field(x,entry,'i','vertexIndex',v.VertexIndex)
        else field(x,entry,'f','angleScale',0)
        vec(x,entry,'translationScale',out&&v.Type==='X'?v.Scale:0,out&&v.Type==='Y'?v.Scale:0)
        if(out)field(x,entry,'f','angleScale',v.Type==='Angle'?v.Scale:0)
        field(x,entry,'f','weight',v.Weight)
        x.sub(entry,'CPhysicsSourceType',{'xs.n':'type',v:inputs[v.Type]})
        field(x,entry,'b','isReverse',Boolean(v.Reflect))
      }
    }
    const vertices=list(x,setting,'vertices',p.Vertices.length)
    for(const v of p.Vertices) {
      const e=x.sub(vertices,'CPhysicsVertex')
      x.sub(e,'CPhysicsDataGuid',{'xs.n':'guid',uuid:uuid(),note:p.Id})
      vec(x,e,'position',v.Position.X,v.Position.Y)
      for(const key of ['Mobility','Delay','Acceleration','Radius'])
        field(x,e,'f',key.toLowerCase(),v[key])
    }
    for(const type of ['Position','Angle']){
      const v=p.Normalization[type], prefix='normalized'+type
      field(x,setting,'f',prefix+'ValueMax',v.Maximum)
      field(x,setting,'f',prefix+'ValueMin',v.Minimum)
      field(x,setting,'f',prefix+'DefaultValue',v.Default)
    }
  }
  x.sub(group,'CPhysicsSettingsGuid',{'xs.n':'selectedCubismPhysics',uuid:uuid(),note:'selection'})
  if(physics.Meta.Fps) field(x,group,'i','settingFPS',physics.Meta.Fps)
  else field(x,group,'null','settingFPS')
}
