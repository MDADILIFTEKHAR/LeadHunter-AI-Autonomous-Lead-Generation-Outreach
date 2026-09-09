import time
from config import config
from utils.logger import logger

class RateLimiter:
    def __init__(self):
        self.email_timestamps = []
        self.whatsapp_timestamps = []

    def _clean_old_timestamps(self, timestamps):
        now = time.time()
        return [ts for ts in timestamps if now - ts < 3600]

    def can_send_email(self) -> bool:
        self.email_timestamps = self._clean_old_timestamps(self.email_timestamps)
        if len(self.email_timestamps) < config.MAX_EMAILS_PER_HOUR:
            return True
        return False

    def mark_email_sent(self):
        self.email_timestamps.append(time.time())

    def can_send_whatsapp(self) -> bool:
        self.whatsapp_timestamps = self._clean_old_timestamps(self.whatsapp_timestamps)
        if len(self.whatsapp_timestamps) < config.MAX_WHATSAPP_PER_HOUR:
            return True
        return False

    def mark_whatsapp_sent(self):
        self.whatsapp_timestamps.append(time.time())

# Global limiter instance
limiter = RateLimiter()
