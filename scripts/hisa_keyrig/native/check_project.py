"""Independent structural check of the editable project built by project.mjs.

Reads the emitted CAFF, performs CRC checks, checks graph references, compares
the layered artwork byte-for-byte, and verifies every mesh form against its
parameter grid. This does not invoke the graphical Cubism Editor.
"""
import io
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile
import numpy as np


ROOT = Path(__file__).resolve().parents[3] / "output/Hisa_KeyRig/native"


def contents(data):
    assert data[:4]==b'CAFF' and data[-2:]==b'bc'
    key=42
    assert int.from_bytes(data[14:18],'big')==key
    cursor=54
    def num(n):
        nonlocal cursor
        cursor+=n
        return int.from_bytes(data[cursor-n:cursor],'big') ^ (key | (key<<32 if n==8 else 0))
    lut=bytes(i^key for i in range(256))
    def string():
        nonlocal cursor
        length=0
        for _ in range(4):
            nxt=num(1)
            length=(length<<7)|(nxt&127)
            if not (nxt&128):
                break
        cursor+=length
        return data[cursor-length:cursor].translate(lut).decode()
    files={}
    n=num(4)
    assert 0<n<500
    for _ in range(n):
        name=string()
        string()
        pos,length,flag,compression=num(8),num(4),num(1),num(1)
        cursor+=8
        assert name not in files and cursor<=pos<pos+length<=len(data)-2
        payload=data[pos:pos+length]
        if flag:
            payload=payload.translate(lut)
        if compression==33:
            with ZipFile(io.BytesIO(payload)) as archive:
                assert archive.testzip() is None
                payload=archive.read("contents")
        else:
            assert compression==16
        files[name]=payload
    return files


def check(root=ROOT):
    model=json.loads((root/'model.json').read_text(encoding='utf-8-sig'))
    files=contents((root.parent/'project/Hisa_KeyArt.cmo3').read_bytes())
    xml=ET.fromstring(files['main.xml'])
    shared=xml.find('shared')
    pool={el.attrib['xs.id']:el for el in shared}
    assert len(pool)==len(shared)
    for e in xml.iter():
        if 'xs.ref' in e.attrib:
            assert e.attrib['xs.ref'] in pool
        if e.tag in ('carray_list','array_list') and 'count' in e.attrib:
            assert int(e.attrib['count'])==len(e),(e.tag,e.attrib)
        if e.tag=='file' and 'path' in e.attrib:
            assert e.attrib['path'] in files
    parts=shared.findall('CArtMeshSource')
    assert len(parts)==len(model['meshes'])
    drawable_ids={n.find("ACDrawableSource/CDrawableGuid").get('xs.ref'):n.find("ACDrawableSource/CDrawableId").get('idstr') for n in parts}
    assert files['texture.png']==(root/model['texture']).read_bytes()
    atlas=shared.find("CTextureAtlas")
    tex_dims=np.array([int(atlas.find(f"i[@xs.n='{kind}']").text) for kind in ('width','height')])
    entries=atlas.find("carray_list[@xs.n='modelImages']")
    assert len(entries)==len(parts)
    def transform(p,coords):
        return coords*np.array([float(p.get(k)) for k in ['m00','m11']])+[float(p.get(k)) for k in ['m02','m12']]
    images=xml.findall('.//CModelImage')
    images=[el for el in images if el.get('xs.ref') is None]
    assert len(images)==len(parts)
    parameters=xml.findall('.//CParameterSource')
    assert len(parameters)==len(model['parameters'])
    param_map={}
    for p in parameters:
        id=pool[p.find('CParameterId').get('xs.ref')].get('idstr')
        param_map[p.find('CParameterGuid').get('xs.ref')]=id
        for key in ('min','max','default'):
            assert float(p.find(f"f[@xs.n='{key}Value']").text)==model['parameters'][id][key]
    setting_path=root/'Hisa_KeyArt/Hisa_KeyArt.physics3.json'
    physics=xml.findall('.//CPhysicsSettingsSource')
    if setting_path.is_file():
        settings=json.loads(setting_path.read_text(encoding='utf-8-sig'))
        assert len(physics)==len(settings['PhysicsSettings'])
        assert int(xml.find(".//i[@xs.n='settingFPS']").text)==settings['Meta']['Fps']
        for s,p in zip(physics,settings['PhysicsSettings']):
            assert s.find('CPhysicsSettingId').get('idstr')==p['Id']
            for direction,property_name in [('Input','Source'),('Output','Destination')]:
                for val,row in zip(s.findall('.//CPhysics'+direction),p[direction],strict=True):
                    assert param_map[val.find('CParameterGuid').get('xs.ref')]==row[property_name]['Id']
                    assert float(val.find("f[@xs.n='weight']").text)==row['Weight']
                    assert val.find("b[@xs.n='isReverse']").text==str(row['Reflect']).lower()
                    if direction=='Output':
                        assert int(val.find("i[@xs.n='vertexIndex']").text)==row['VertexIndex']
                        if row['Type']=='Angle':
                            assert float(val.find("f[@xs.n='angleScale']").text)==row['Scale']
            for v,ref in zip(s.findall('.//CPhysicsVertex'),p['Vertices'],strict=True):
                for key in ('Mobility','Delay','Acceleration','Radius'):
                    assert float(v.find(f"f[@xs.n='{key.lower()}']").text)==ref[key]
    nforms=0
    max_error=0.
    for j,(node,m) in enumerate(zip(parts,model['meshes'])):
        assert files[f'imageFileBuf_{j}.png']==(root/m['png']).read_bytes()
        assert node.find('ACDrawableSource/CDrawableId').get('idstr')==m['id']
        masks=[drawable_ids[g.get('xs.ref')] for g in node.find("ACDrawableSource/carray_list[@xs.n='clipGuidList']")]
        assert masks==m.get('masks',[m['mask']] if m.get('mask') else [])
        texture_xy=np.fromstring(node.find("float-array[@xs.n='positions']").text,sep=' ').reshape(-1,2)
        atlas_xy=np.array(m['uvs']).reshape(-1,2)*tex_dims
        uv=np.fromstring(node.find("float-array[@xs.n='uvs']").text,sep=' ').reshape(-1,2)
        local_xy=uv*np.array(m['rect'][2:])
        np.testing.assert_allclose(local_xy+m['rect'][:2],atlas_xy,atol=.001)
        np.testing.assert_allclose(transform(entries[j].find('CAffine'),atlas_xy),texture_xy,atol=.001)
        local=images[j].find("CAffine[@xs.n='_materialLocalToCanvasTransform']")
        np.testing.assert_allclose(transform(local,local_xy),texture_xy,atol=.002)
        assert entries[j].find('CModelImageGuid').get('xs.ref')==images[j].find('CModelImageGuid').get('xs.ref')
        ext=pool[node.find('.//CTextureInputExtension').get('xs.ref')]
        region=pool[ext.find('.//CTextureInput_TextureAtlasRegion').get('xs.ref')]
        np.testing.assert_allclose(transform(region.find('CAffine'),atlas_xy),texture_xy,atol=.001)
        assert np.array_equal(np.fromstring(node.find("int-array[@xs.n='indices']").text,sep=' ',dtype=int),m['indices'])
        grid=pool[node.find('.//KeyformGridSource').get('xs.ref')]
        axes={}
        for binding in grid.find("array_list[@xs.n='keyformBindings']"):
            ref=binding.get('xs.ref')
            b=pool[ref]
            id=param_map[b.find('CParameterGuid').get('xs.ref')]
            p=model['parameters'][id]
            keys=[float(v.text) for v in b.find('array_list')]
            assert keys==sorted(set([p['min'],p['default'],p['max']]))
            axes[ref]=(id,keys)
        assert [a for a,k in axes.values()]==list(m.get('params',{}))
        count=int(np.prod([len(keys) for _,keys in axes.values()]))
        binds=grid.find("array_list[@xs.n='keyformsOnGrid']")
        forms=node.find("carray_list[@xs.n='keyforms']")
        assert len(binds)==len(forms)==count
        nforms+=count
        seen=set()
        for bind,form in zip(binds,forms):
            assert bind.find('CFormGuid').get('xs.ref')==form.find('.//CFormGuid').get('xs.ref')
            key=[]
            pos=np.array(m['vertices'],dtype=float)
            opacity=m.get('opacity',1.)
            for comp in bind.findall('.//KeyOnParameter'):
                name,keys=axes[comp.find('KeyformBindingSource').get('xs.ref')]
                value=keys[int(comp.find('i').text)]
                param=model['parameters'][name]
                key.append(value)
                if value!=param['default']:
                    side='min' if value==param['min'] else 'max'
                    end=m['params'][name]
                    if side in end:
                        pos+=np.array(end[side])-m['vertices']
                    opacity+=end.get(side+'Opacity',m.get('opacity',1.))-m.get('opacity',1.)
            assert len(key)==len(axes)
            seen.add(tuple(key))
            actual=np.fromstring(form.find('float-array').text,sep=' ')
            err=float(np.max(abs(actual-pos)))
            assert err<.001
            max_error=max(max_error,err)
            assert abs(float(form.find(".//f[@xs.n='opacity']").text)-min(1.,max(0.,opacity)))<.00001
        assert len(seen)==count
    return {"structural_check":"pass","gui_verified":False,"embedded_layers":len(parts),
            "atlas":tex_dims.tolist(),"physics_settings":len(physics),
            "parameters":len(parameters),"keyforms":nforms,"max_position_error_px":max_error}


if __name__=='__main__':
    report=json.dumps(check(),indent=2)
    print(report)
    (ROOT/'project_test.json').write_text(report+'\n',encoding='utf8')
