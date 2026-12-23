class RateLimitExceededError(Exception):
    """
    Raised when a client exceeds the configured API rate limit.
    Attributes:
        retry_after (int): The number of seconds the client should wait before retrying.
    """

    def __init__(self, retry_after: int):
        self.retry_after = retry_after
        super().__init__("Rate limit exceeded.")


class RateLimitServiceUnavailableError(Exception):
    """
    Raised when the rate-limiting service cannot process a request.
    """

    def __init__(self):
        super().__init__("Rate-limiting service is unavailable.")
