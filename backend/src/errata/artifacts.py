"""Content-addressed local storage. Keys never contain caller supplied paths."""
import hashlib
import os
from pathlib import Path
import re
import tempfile


class ArtifactStore:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> Path:
        if not re.fullmatch(r'[0-9a-f]{64}', key):
            raise ValueError('invalid artifact key')
        path = self.root / key[:2] / key
        if not path.resolve().is_relative_to(self.root):
            raise ValueError('invalid artifact path')
        return path

    def put(self, data: bytes) -> str:
        key = hashlib.sha256(data).hexdigest()
        path = self.path(key)
        path.parent.mkdir(exist_ok=True)
        fd, temporary = tempfile.mkstemp(dir=path.parent)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary, path)
            except FileExistsError:
                if self.read(key) != data:
                    raise OSError('artifact integrity failure')
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            os.unlink(temporary)
        return key

    def read(self, key: str) -> bytes:
        data = self.path(key).read_bytes()
        if hashlib.sha256(data).hexdigest() != key:
            raise OSError('artifact integrity failure')
        return data
