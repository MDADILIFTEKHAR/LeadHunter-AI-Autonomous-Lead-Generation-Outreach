import time
import logging
from datetime import datetime
from pathlib import Path
from typing import Callable, Any

# Error Categories
TRANSIENT = "TRANSIENT"
RATE_LIMIT = "RATE_LIMIT"
AUTH_ERROR = "AUTH_ERROR"
QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
INVALID_INPUT = "INVALID_INPUT"
NOT_FOUND = "NOT_FOUND"
PERMANENT = "PERMANENT"
UNKNOWN = "UNKNOWN"

class ErrorHandler:
    def __init__(self, log_file="errors.log"):
        self.log_file = Path(log_file)

    def log_error(self, lead_id: str, exception: Exception, category: str):
        timestamp = datetime.now().isoformat()
        error_msg = f"{timestamp} | Lead: {lead_id} | Category: {category} | Error: {str(exception)}\n"
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(error_msg)

    def classify_error(self, exception: Exception) -> str:
        err_str = str(exception).lower()

        # 429 or Rate Limit
        if "429" in err_str or "rate limit" in err_str or "too many requests" in err_str:
            return RATE_LIMIT

        # Auth errors
        if "401" in err_str or "403" in err_str or "unauthorized" in err_str or "api key" in err_str:
            return AUTH_ERROR

        # Quota
        if "quota" in err_str or "limit exceeded" in err_str:
            return QUOTA_EXCEEDED

        # Not Found
        if "404" in err_str or "not found" in err_str:
            return NOT_FOUND

        # Invalid input
        if "invalid" in err_str or "malformed" in err_str:
            return INVALID_INPUT

        # Transient (Timeouts, Network)
        if any(x in err_str for x in ["timeout", "connection", "dns", "temporary", "503", "504"]):
            return TRANSIENT

        return UNKNOWN

    def retry_with_backoff(self, func: Callable, lead_id: str, *args, **kwargs):
        max_retries = 3
        base_delay = 2

        for attempt in range(max_retries + 1):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                category = self.classify_error(e)
                self.log_error(lead_id, e, category)

                if category == AUTH_ERROR:
                    print(f"CRITICAL AUTH ERROR: {e}. Stopping immediately.")
                    raise e

                if category == QUOTA_EXCEEDED:
                    print(f"QUOTA EXCEEDED: {e}. Stopping batch.")
                    raise e

                if category == PERMANENT or category == INVALID_INPUT:
                    print(f"Permanent error for {lead_id}: {e}. Skipping.")
                    return None

                if category == RATE_LIMIT:
                    # Simple retry once for rate limit
                    if attempt < 1:
                        # Try to find Retry-After header if it's an HTTP error
                        delay = 60
                        print(f"Rate limit hit for {lead_id}. Waiting {delay}s...")
                        time.sleep(delay)
                        continue
                    else:
                        print(f"Rate limit persist for {lead_id} after retry. Skipping.")
                        return None

                if category == TRANSIENT:
                    if attempt < max_retries:
                        delay = base_delay * (2 ** attempt)
                        print(f"Transient error {e}. Retrying in {delay}s (Attempt {attempt+1}/{max_retries})...")
                        time.sleep(delay)
                        continue
                    else:
                        print(f"Max retries reached for {lead_id}.")
                        return None

                if category == UNKNOWN:
                    print(f"Unknown error for {lead_id}: {e}. Skipping.")
                    return None

        return None

error_handler = ErrorHandler()
