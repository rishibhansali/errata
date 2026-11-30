"""Two local process-shared slots covering body admission through processing.

All API/worker processes must share the same local artifact root. Never unlink
slot files: flock locks inodes, so replacing them would bypass existing holders.
"""
import fcntl
from pathlib import Path
import threading


class Slot:
    def __init__(self, stream):
        self.stream = stream
        self.lock = threading.Lock()

    def release(self):
        with self.lock:
            if not self.stream.closed:
                fcntl.flock(self.stream, fcntl.LOCK_UN)
                self.stream.close()


class Capacity:
    def __init__(self, root):
        self.directory = Path(root) / '.capacity'
        self.directory.mkdir(parents=True, exist_ok=True)

    def acquire(self):
        for number in range(2):
            stream = (self.directory / f'{number}.lock').open('a+b')
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                stream.close()
            else:
                return Slot(stream)
        return None
