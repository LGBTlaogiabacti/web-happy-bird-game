"""Precise frame pacing (v2.7.0).

pygame's Clock.tick(60) waits a whole number of milliseconds (16), so the game ran at about 62 fps and measured
dt in whole milliseconds. FramePacer keeps an exact 1/60 s schedule with time.perf_counter: it sleeps for most
of the wait and spins only for the last fraction of a millisecond.
"""
import sys
import time


class FramePacer(object):
    SNAP = 0.0025          # an on-time frame advances the game by exactly one period (even motion)

    def __init__(self, fps=60, max_dt=0.05, clock=time.perf_counter, sleep=time.sleep, margin=None):
        self.period = 1.0 / fps
        self.max_dt = max_dt
        self.clock, self.sleep = clock, sleep
        # Windows sleeps are coarser even with a 1 ms timer
        self.margin = (0.002 if sys.platform == 'win32' else 0.0006) if margin is None else margin
        self.deadline = self.last = None

    def wait(self):
        """Wait for the next frame slot and return the dt (seconds) the game should advance."""
        now = self.clock()
        if self.last is None:
            self.deadline = self.last = now
            return self.period
        self.deadline += self.period
        if now - self.deadline > self.period:        # more than a frame late: do not try to catch up
            self.deadline = now
        while True:
            left = self.deadline - self.clock()
            if left <= 0:
                break
            self.sleep(left - self.margin if left > self.margin else 0)
        now = self.clock()
        dt, self.last = now - self.last, now
        if abs(dt - self.period) < self.SNAP:
            dt = self.period
        return min(dt, self.max_dt)


def request_fine_timer():
    """Windows: ask for 1 ms timer resolution (released at exit). A no-op elsewhere."""
    if sys.platform != 'win32':
        return False
    try:
        import atexit
        import ctypes
        winmm = ctypes.windll.winmm
        if winmm.timeBeginPeriod(1) != 0:
            return False
        atexit.register(winmm.timeEndPeriod, 1)
        return True
    except (AttributeError, OSError):
        return False
