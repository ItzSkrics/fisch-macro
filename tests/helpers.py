import time
class FakeClock:
    """Runs simulated hours in seconds."""
    instant = True
    def __init__(self): self.t = 100.0
    def now(self): return self.t
    def sleep(self, s): self.t += max(s, 0.0005)
class FrameClock(FakeClock):
    """Every screenshot costs time, like a real capture."""
    def __init__(self, frame): super().__init__(); self.frame = frame
