"""Start the full local ClipStudio workspace, stop both services on Ctrl+C."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"


def main():
    py = BACKEND / ("venv/Scripts/python.exe" if os.name=="nt" else "venv/bin/python")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        try:
            import ffmpeg_downloader
            home=Path(ffmpeg_downloader.ffmpeg_path).parent
            os.environ["PATH"]=str(home)+os.pathsep+os.environ.get("PATH","")
        except (ImportError,TypeError):
            pass
    node = shutil.which("node")
    next_bin = FRONTEND / "node_modules/next/dist/bin/next"
    if not py.is_file() or not node or not next_bin.is_file() or not all(shutil.which(n) for n in ("ffmpeg","ffprobe")):
        raise SystemExit("Install project dependencies first. See docs/plan/local-studio.md.")
    for port in (3000,8000):
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1",port))==0:
                raise SystemExit(f"Port {port} is busy. Leave the running service intact or use the separate startup commands.")
    env = dict(os.environ,NEXT_PUBLIC_API_URL="http://127.0.0.1:8000")
    if "--no-publish" in sys.argv:
        env["DISABLE_PUBLISHING"]="true"
        print("External posting disabled for this run.",flush=True)
    else:
        print("Previously enabled publishing will resume approved schedules.",flush=True)
    children = []
    try:
        children.append(subprocess.Popen([str(py),"-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8000"],
                                         cwd=BACKEND,env=env))
        children.append(subprocess.Popen([node,str(next_bin),"dev","-H","127.0.0.1","-p","3000"],
                                         cwd=FRONTEND,env=env))
        print("ClipStudio opens at http://127.0.0.1:3000 · Press Ctrl+C to stop.",flush=True)
        while all(p.poll() is None for p in children):
            time.sleep(1)
        raise SystemExit("A service stopped. Check the log above.")
    except KeyboardInterrupt:
        pass
    finally:
        for p in children:
            if p.poll() is None:
                try:
                    p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    p.terminate()
                    p.wait()


if __name__ == "__main__":
    main()
