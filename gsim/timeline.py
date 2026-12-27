"""Things waiting for their frame."""
import heapq


class Timeline:
    """Callbacks waiting for their frame, run in order of (frame, order added)."""

    def __init__(self):
        self.queue = []
        self.count = 0

    def add(self, frame, callback):
        heapq.heappush(self.queue, (frame, self.count, callback))
        self.count += 1

    def run(self, now):
        while self.queue and self.queue[0][0] <= now:
            heapq.heappop(self.queue)[2]()

    def shift(self, frames):
        self.queue = [(frame + frames, order, callback) for frame, order, callback in self.queue]
