"""Package the room shell and local capture controls with only the new Hisa performer."""
from pathlib import Path
import shutil, json, re, zipfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
ROOM=ROOT/'output/Kiyosumi_Solo/Hisa'
OUT=ROOT/'output/Hisa_KeyRig'
WEB=OUT/'studio'
PORT=17704
MAIN='竹井久 · 夕照'
def read(file):
    return file.read_text(encoding='utf-8-sig')
def write(file,s):
    file.write_text(s,encoding='utf-8')
def publish():
    WEB.mkdir(exist_ok=True,parents=True)
    shell=ROOM/'studio'
    for item in ['extra.js','studio.css','pulse.js','room.png',
                 'vision/face.task','vision/pose.task','vision/vision_wasm_internal.js',
                 'vision/vision_wasm_internal.wasm','vision/worker.js']:
        (WEB/item).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(shell/item,WEB/item)
    shutil.copyfile(ROOM/'Apache-2.0.txt',OUT/'Apache-2.0.txt')
    theme=read(shell/'theme.css').replace(':is([data-cue=signature],[data-cue=collab])','button[data-cue=signature]')
    write(WEB/'theme.css',theme)
    camera=read(shell/'camera.js').replace('面部和肩臂跟踪','面部、肩部和手腕跟踪')
    write(WEB/'camera.js',camera)
    modules=['face','arms','legs','art','mesh','locks','tails','portrait','render','motion','stage']
    for n in modules:
        shutil.copyfile(HERE/(n+'.js'),WEB/(n+'.js'))
    page=read(shell/'index.html')
    cfg=json.loads(re.search(r'window.booth=(.+)',page)[1])
    cfg.update(port=PORT,key='Hisa_KeyArt',cx=400,top=24,chin=304,sole=1866,rig='Hisa-Portrait',renderer='canvas2d+webgl2',latin='HISA TAKEI')
    page=re.sub(r'window.booth=.+','window.booth='+json.dumps(cfg,ensure_ascii=False),page)
    # The controller builds keyboard shortcuts directly from these buttons.
    page=re.sub(r'<button (?:id="gear"|data-cue="(?:collab|wave|draw)")[^>]*>.*?</button>','',page)
    page=page.replace('竹井久 · 独立直播间',MAIN).replace('暮色部长室 · 独立直播间','夕照 · 暮色部长室')
    page=re.sub('  <p>OBS 场景集合.*?</p>','  <p>在 OBS 添加浏览器源，复制下方地址。 请保持控制台打开。</p>',page)
    page=page[:page.index('<script src="motion.js">')]+''.join(f'<script src="{n}.js"></script>\n' for n in modules)+'</body></html>'
    write(WEB/'index.html',page)
    controller=read(shell/'studio.js').replace('kiyosumi.solo.v1.','hisa.keyart.1.')
    controller=controller.replace("wind: ['风力', 0]","wind: ['风力', 0], wristL: ['左腕', -100], wristR: ['右腕', -100]")
    controller=controller.replace('wind: 0, demo:', 'wind: 0, wristL: 0, wristR: 0, demo:')
    write(WEB/'studio.js',controller)
    service=read(ROOM/'serve.py').replace('17694',str(PORT)).replace('kiyosumi-solo-Hisa-v1','Hisa-KeyArt-v1')
    write(OUT/'serve.py',service)
    for title,opt in [('启动',''),('停止',' --stop')]:
        (OUT/(title+'·竹井久夕照.cmd')).write_bytes(('@echo off\r\ncd /d "%~dp0"\r\npython -B serve.py'+opt+'\r\nif errorlevel 1 pause\r\n').encode('ascii'))
    shutil.copyfile(HERE/'使用说明.md',OUT/'使用说明.md')
    print('studio ready',PORT)
def packages(studio_only=False):
    for file,items,base in [
        ('Hisa_KeyArt_VTubeStudio.zip',[OUT/'native/Hisa_KeyArt'],OUT/'native'),
        ('Hisa_KeyArt_Studio.zip',[WEB,OUT/'serve.py',*OUT.glob('*.cmd'),OUT/'Apache-2.0.txt',OUT/'使用说明.md'],OUT),
        ('Hisa_KeyArt_Editor.zip',[OUT/'project',OUT/'使用说明.md'],OUT)]:
        if studio_only and file!='Hisa_KeyArt_Studio.zip':
            continue
        with zipfile.ZipFile(OUT/file,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for item in items:
                for path in sorted(item.rglob('*')) if item.is_dir() else [item]:
                    if path.is_file() and '__pycache__' not in path.parts:
                        z.write(path,path.relative_to(base))
        with zipfile.ZipFile(OUT/file) as z:
            assert z.testzip() is None
        print(file,(OUT/file).stat().st_size)
if __name__=='__main__':
    import sys
    publish()
    if '--package' in sys.argv:packages()
    elif '--studio-only' in sys.argv:packages(studio_only=True)
