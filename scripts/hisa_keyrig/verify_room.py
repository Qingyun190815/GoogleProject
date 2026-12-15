"""Smoke test the packaged studio isolated from the user's live relay, settings and media."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from zipfile import ZipFile
import subprocess
import importlib.util

here = Path(__file__).resolve().parent
out = here.parents[1] / 'output' / 'Hisa_KeyRig'
with TemporaryDirectory(prefix='hisa_portrait_') as folder:
    test = Path(folder)
    with ZipFile(out / 'Hisa_KeyArt_Studio.zip') as z:
        assert z.testzip() is None
        z.extractall(test)
    spec = importlib.util.spec_from_file_location('isolated_room', test / 'serve.py')
    room = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(room)
    with room.Rooms(0, test / 'studio', test / 'settings') as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            subprocess.run(['node', 'check_room.mjs', str(server.server_port)], cwd=here, check=True, timeout=60)
        finally:
            server.shutdown()
            worker.join()
