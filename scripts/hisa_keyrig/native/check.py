"""Check Cubism Core decoding and actual parameter interpolation against model.json."""
import ctypes as c
import json
from pathlib import Path
import sys
import numpy as np


ROOT = Path(__file__).resolve().parents[3] / "output/Hisa_KeyRig/native"
CORE = Path(r"D:\SteamLibrary\steamapps\common\VTube Studio\VTube Studio_Data\Plugins\x86_64\Live2DCubismCore.dll")


class Model:
    def __init__(self, moc, core=CORE):
        self.lib = c.CDLL(str(core))
        self.mem = []
        def aligned(size, align):
            b = c.create_string_buffer(size+align)
            self.mem.append(b)
            return (c.addressof(b)+align-1) & -align

        def fn(name, result, *args):
            f = getattr(self.lib,"csm"+name)
            f.argtypes = args
            f.restype = result
            return f

        ptr, size, i, f, st = c.c_void_p, c.c_uint32, c.c_int32, c.c_float, c.c_char_p
        P = c.POINTER
        raw = aligned(len(moc),64)
        c.memmove(raw,moc,len(moc))
        if not fn("HasMocConsistency",i,ptr,size)(raw,len(moc)):
            raise ValueError("Core consistency check failed")
        handle = fn("ReviveMocInPlace",ptr,ptr,size)(raw,len(moc))
        if not handle:
            raise ValueError("Core load failed")
        self.version = fn("GetVersion",size)()
        n = fn("GetSizeofModel",size,ptr)(handle)
        self.model = model = fn("InitializeModelInPlace",ptr,ptr,ptr,size)(handle,aligned(n,16),n)
        if not model:
            raise ValueError("Core initialization failed")
        self.update = fn("UpdateModel",None,ptr)
        self.n = fn("GetDrawableCount",i,ptr)(model)
        self.params = fn("GetParameterCount",i,ptr)(model)
        self.ids = [v.decode() for v in fn("GetDrawableIds",P(st),ptr)(model)[:self.n]]
        self.pids = [v.decode() for v in fn("GetParameterIds",P(st),ptr)(model)[:self.params]]
        self.val = fn("GetParameterValues",P(f),ptr)(model)
        self.defaults = fn("GetParameterDefaultValues",P(f),ptr)(model)[:self.params]
        self.v = fn("GetDrawableVertexCounts",P(i),ptr)(model)[:self.n]
        self.xyz = fn("GetDrawableVertexPositions",P(P(f)),ptr)(model)
        self.uv = fn("GetDrawableVertexUvs",P(P(f)),ptr)(model)
        self.alphas = fn("GetDrawableOpacities",P(f),ptr)(model)
        self.order = fn("GetDrawableRenderOrders",P(i),ptr)(model)
        self.ic = fn("GetDrawableIndexCounts",P(i),ptr)(model)[:self.n]
        self.ind = fn("GetDrawableIndices",P(P(c.c_uint16)),ptr)(model)
        self.maskCounts = fn("GetDrawableMaskCounts",P(i),ptr)(model)[:self.n]
        self.masks = fn("GetDrawableMasks",P(P(i)),ptr)(model)
        self.canvas = (f*5)()
        fn("ReadCanvasInfo",None,ptr,ptr,ptr,ptr)(model,c.byref(self.canvas),c.byref(self.canvas,8),c.byref(self.canvas,16))

    def evaluate(self, weights):
        for j,id in enumerate(self.pids):
            self.val[j] = weights.get(id,self.defaults[j])
        self.update(self.model)
        xy = np.concatenate([np.ctypeslib.as_array(self.xyz[j],shape=(count,2)) for j,count in enumerate(self.v)])
        return xy.astype(float)*[self.canvas[4],-self.canvas[4]] + self.canvas[2:4], np.array(self.alphas[:self.n])


def check(source,moc):
    rig = json.loads(source.read_text(encoding="utf-8-sig"))
    if rig.get('texture'):
        assert (moc.parent/'texture.png').read_bytes()==(source.parent/rig['texture']).read_bytes()
    m = Model(moc.read_bytes())
    ps, ms = rig["parameters"], rig["meshes"]
    assert list(ps)==m.pids and [s["id"] for s in ms]==m.ids
    assert list(m.canvas[:2])==[rig["width"],rig["height"]]
    base, alphas = m.evaluate({})
    assert m.order[:m.n]==list(range(m.n)),m.order[:m.n]
    max_err = 0
    slices={}
    cursor=0
    for j,s in enumerate(ms):
        sl = slices[s["id"]] = slice(cursor,cursor+m.v[j])
        cursor+=m.v[j]
        assert m.v[j]*2==len(s["vertices"])
        # Core converts the original clockwise canvas winding to Y-up model space.
        tri=np.array(m.ind[j][:m.ic[j]]).reshape(-1,3)
        assert np.array_equal(tri[:,::-1].ravel(),s["indices"]),(s["id"],tri[0])
        uv=np.array(m.uv[j][:m.v[j]*2])
        uv[1::2]=1-uv[1::2]
        np.testing.assert_allclose(uv,s["uvs"],atol=1.e-6)
        np.testing.assert_allclose(base[sl].ravel(),s["vertices"],atol=.002,err_msg=s["id"])
        assert abs(alphas[j]-s.get("opacity",1))<1.e-5,s["id"]
        expected=s.get("masks",[s["mask"]] if s.get("mask") else [])
        assert m.maskCounts[j]==len(expected)
        if expected:
            assert [m.ids[i] for i in m.masks[j][:len(expected)]]==expected
    changed={}
    for name,p in ps.items():
        affected=set()
        for key in ("min","max"):
            if p[key]==p["default"]:
                continue
            for t in (1.,.5):
                xy,alpha = m.evaluate({name:p["default"]+t*(p[key]-p["default"])})
                for j,s in enumerate(ms):
                    sl=slices[s["id"]]
                    target=s.get("params",{}).get(name,{})
                    expected=np.asarray(target.get(key,s["vertices"])).reshape(-1,2)
                    err=np.abs(xy[sl]-(expected*t+base[sl]*(1-t))).max()
                    max_err=max(max_err,err)
                    assert np.isfinite(err) and err<.003,(s["id"],name,key,err)
                    assert abs(alpha[j]-(target.get(key+"Opacity",alphas[j])*t+alphas[j]*(1-t)))<1e-5,(name,s["id"])
                    if np.abs(xy[sl]-base[sl]).max()>.0001 or abs(alpha[j]-alphas[j])>.0001:
                        affected.add(s["id"])
        changed[name]=len(affected)
    for key in ("min","max"):
        xy,alpha = m.evaluate({name:p[key] for name,p in ps.items()})
        assert np.isfinite(xy).all() and np.isfinite(alpha).all() and alpha.min()>=0 and alpha.max()<=1
    return {"cubism_core":hex(m.version),"moc_consistent":True,"meshes":m.n,"vertices":sum(m.v),
            "triangles":sum(m.ic)//3,"parameters":m.params,"active":sum(bool(n) for n in changed.values()),
            "tested":"neutral, each endpoint, each midpoint, combined extremes",
            "max_vertex_error_px":float(max_err),"affected_meshes":changed}

if __name__=="__main__":
    source,moc = map(Path,sys.argv[1:3]) if len(sys.argv)>2 else (ROOT/"model.json",ROOT/"Hisa_KeyArt/Hisa_KeyArt.moc3")
    result=json.dumps(check(source,moc),ensure_ascii=False,indent=2)
    print(result)
    if len(sys.argv)==1:
        (ROOT/"core_test.json").write_text(result+"\n",encoding="utf8")
