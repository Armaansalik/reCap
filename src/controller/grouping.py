"""Decides when to recover: at once, or after a grouping window.

Pure Python, so it can be unit-tested without Ryu or Mininet.
"""


class GroupingWindow(object):
    """Fixed mode waits one window, then recovers everything collected.

    Adaptive mode recovers the first failure at once, then groups those that
    follow. It keeps opening windows while failures keep arriving.
    """

    def __init__(self, window_ms, adaptive=False):
        self.window_ms = window_ms
        self.adaptive = adaptive
        self.open = False

    def on_failure(self):
        """Return (recover_now, start_timer)."""
        if not self.window_ms:
            return True, False
        if self.open:
            return False, False
        self.open = True
        return self.adaptive, True

    def on_expiry(self, waiting):
        """`waiting` failures were collected. Return True to restart timer."""
        self.open = self.adaptive and waiting > 0
        return self.open
