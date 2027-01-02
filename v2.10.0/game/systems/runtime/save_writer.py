"""Writes save snapshots on a background thread so a slow disk cannot stall a frame (v2.7.0).

The caller serialises the data itself (so the thread never touches live game objects) and submits a job.
Only the newest pending job is kept: every snapshot is complete, so older ones are obsolete. A pending job
that asked for durability keeps that request when it is replaced.
"""
import atexit
import threading


class SaveWriter(object):
    def __init__(self, write):
        self._write = write                      # write(text, durable) -> bool
        self._cond = threading.Condition()
        self._job = None
        self._busy = False
        self._thread = None
        self.last_ok = True

    def submit(self, text, durable=False):
        with self._cond:
            if self._job is not None:
                durable = durable or self._job[1]
            self._job = (text, durable)
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name='save-writer', daemon=True)
                self._thread.start()
                atexit.register(self.drain)          # also covers a crash: finish the write before exiting
            self._cond.notify_all()

    def drain(self, timeout=10.0):
        """Block until everything submitted is on disk. Returns False on timeout."""
        with self._cond:
            return self._cond.wait_for(lambda: self._job is None and not self._busy, timeout)

    def _run(self):
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._job is not None)
                job, self._job, self._busy = self._job, None, True
            try:
                ok = self._write(*job)
            except Exception:                    # the thread must survive any single failure
                ok = False
            with self._cond:
                self.last_ok, self._busy = ok, False
                self._cond.notify_all()
