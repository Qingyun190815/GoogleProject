"""Write evaluated native vertex positions and opacities, without rendering or editing any art."""
import json,sys
from math import sin,cos,pi
import numpy as np
from native.check import Model,ROOT
native=ROOT/'Hisa_KeyArt'
m=Model((native/'Hisa_KeyArt.moc3').read_bytes())
wave=json.loads((native/'animations/Wave.motion3.json').read_text(encoding='utf8'))
def s(t):
    x=max(0,min(t,1))
    return x*x*(3-2*x)
def pulse(t,a,b,c,d):
    return s((t-a)/(b-a))*s((d-t)/(d-c))
def curve(row,t):
    v=row['Segments']
    for j in range(2,len(v),7):
        if t<=v[j+5]:
            u=(t-v[j-2])/(v[j+5]-v[j-2]);w=1-u
            return w**3*v[j-1]+3*w**2*u*v[j+2]+3*w*u*u*v[j+4]+u**3*v[j+6]
    return v[-1]
def sample(t):
    turn=pulse(t,.45,1.7,2.61,3.73)
    glance=pulse(t,3.95,5.12,5.63,6.56)
    nod=pulse(t,5.55,5.93,6.09,6.63)
    talk=pulse(t,1.6,1.86,3.05,3.51)+pulse(t,4.1,4.44,5.35,5.74)+pulse(t,10.62,11.06,12,12.38)
    smile=pulse(t,9.7,10.85,12.08,13)
    air=pulse(t,6.64,7.78,9.4,10.51)
    blink=sum(pulse(t,q,q+.1,q+.16,q+.34) for q in [.35,3.46,5.8,8.56,12.55])
    wink=pulse(t,11.04,11.22,11.65,11.91)
    x=-21*turn+24*glance-9*air-4*sin(t*1.55)
    z=22*turn-9*glance+5*sin(t*1.2)-13*smile
    mouth=talk*max(.0,.33+.29*sin(16*t)+.22*cos(11*t)+.17*sin(24*t))
    p=dict(AngleX=x,AngleY=2.6*sin(t*2.2)-19*nod+6*turn,AngleZ=z,Breath=.49-.45*cos(1.57*t),
        EyeBallX=-.013*x+.12*sin(t*3),EyeBallY=-.1*sin(t*2.1)+.12*glance,
        EyeLOpen=1-blink,EyeROpen=1-max(blink,wink),
        BrowLY=.29*turn+.18*air-.37*nod,BrowRY=.43*smile+.28*turn-.42*nod,
        MouthOpenY=mouth,MouthForm=.3*turn+.77*smile-.46*glance,Cheek=.52*smile,
        BodyAngleX=.17*x+3*sin(1.05*t),BodyAngleZ=.11*z+2*sin(1.3*t),
        HairFront=.35*sin(t*3.2)+.15*turn,HairSwingL=.39*sin(t*2.62)+.25*turn-.36*air,HairSwingR=.47*sin(t*2.48+.4)+.24*turn-.32*air,
        Skirt=air*.58+.34*sin(1.87*t),Ribbon=.38*sin(2.79*t)+air*.53)
    args={'Param'+k:v for k,v in p.items()}
    if 6.95<t<9.55:
        args.update({r['Id']:curve(r,t-6.95) for r in wave['Curves']})
    return args
for i in range(13*30):
    coords,opacity=m.evaluate(sample(i/30))
    assert np.isfinite(coords).all()
    sys.stdout.buffer.write(np.concatenate((coords.flatten(),opacity)).astype('<f4').tobytes())
