"""Private job cache for the expensive, untitled crop and clean audio pass."""
import hashlib
import json
import logging
from pathlib import Path
import shutil
import subprocess
from tempfile import NamedTemporaryFile

LIMIT = 256 * 1024**2


def encode_base(cmd, source, folder=None):
    def encode():
        return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    if folder is None:
        return encode()
    folder = Path(folder)
    try:
        if folder.is_symlink():
            return encode()
        folder.mkdir(exist_ok=True)
        stat = Path(source).stat()
        key = hashlib.sha256(json.dumps(
            [cmd[:-1], stat.st_size, stat.st_mtime_ns, stat.st_ino], default=str
        ).encode()).hexdigest()
        cached = folder / (key + ".base")
        if not cached.is_symlink() and cached.is_file():
            shutil.copyfile(cached, cmd[-1])
            logging.getLogger(__name__).info("Reused cropped video for graphics pass")
            return subprocess.CompletedProcess(cmd, 0, "", "")
    except OSError:
        return encode()
    result = encode()
    if result.returncode:
        return result
    temp = None
    try:
        size = Path(cmd[-1]).stat().st_size
        if 0 < size <= LIMIT:
            with NamedTemporaryFile(dir=folder, delete=False) as dest:
                temp = Path(dest.name)
                with open(cmd[-1],"rb") as src:
                    shutil.copyfileobj(src,dest)
            temp.replace(cached)
            total = size
            for file in sorted(folder.glob("*.base"), key=lambda f:f.stat().st_mtime_ns,reverse=True):
                if file == cached or file.is_symlink():
                    continue
                total += file.stat().st_size
                if total > LIMIT:
                    file.unlink(missing_ok=True)
    except OSError:
        logging.getLogger(__name__).debug("Cache unavailable", exc_info=True)
    finally:
        if temp and temp.exists():
            try:
                temp.unlink()
            except OSError:
                pass
    return result
