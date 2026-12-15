"""Use Cubism Core to evaluate actual exported parameter keyframes for proof renders."""
import json
from native.check import Model, ROOT
m=Model((ROOT/"Hisa_KeyArt/Hisa_KeyArt.moc3").read_bytes())
keys={'Full':{},'Neutral':{},'Turn':dict(AngleX=-26,AngleZ=21,AngleY=8,EyeBallX=.31,MouthForm=.55,BodyAngleX=3),
      'Blink':dict(AngleX=22,AngleY=-18,AngleZ=-19,EyeLOpen=0,EyeROpen=0,MouthOpenY=1,MouthForm=.6),
      'Wind':dict(ArmR=1,ElbowR=.85,HandR=-.7,AngleY=24,AngleZ=23,BodyAngleX=6,HairSwingL=1,HairSwingR=1,Ribbon=1,Skirt=.93),
      'Arms':dict(ArmR=1,ArmL=1,HandL=.62,ElbowL=.79,BodyAngleZ=-4,Breath=1)}
data={}
for name,pose in keys.items():
    xy,alpha=m.evaluate({'Param'+k:v for k,v in pose.items()})
    data[name]=dict(xy=xy.flatten().round(4).tolist(),alpha=alpha.tolist())
print(json.dumps(data))
