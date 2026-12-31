import time


class Notifier:
    """Tells the receiver about every change of state."""

    MAX_ATTEMPTS = 4

    def __init__(self, send, sleep=time.sleep):
        self._send = send
        self._sleep = sleep

    def notify(self, address: str, message: str) -> bool:
        for attempt in range(self.MAX_ATTEMPTS):
            try:
                self._send(address, message)
                return True
            except ConnectionError:
                self._sleep(2**attempt)  # 1, 2, 4 and 8 seconds
        return False
