"""OS-owned nonblocking lock. Kernel releases it if a worker coordinator dies."""

import msvcrt

from . import core as c


class WorkerGuard:
    def __enter__(self):
        c.need(c.ROOT.is_dir(), "WORKSPACE_REQUIRED")
        self.file = c.safe("native-worker.lock").open("a+b")
        if self.file.seek(0, 2) == 0:
            self.file.write(b"0")
            self.file.flush()
        self.file.seek(0)
        try:
            msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self.file.close()
            raise c.Problem("NATIVE_WORKER_BUSY") from None
        return self

    def __exit__(self, *exc):
        self.file.seek(0)
        msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
        self.file.close()
