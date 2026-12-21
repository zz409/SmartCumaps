"""Shared exception types."""


class BookingError(Exception):
    """A user-facing error raised by the data layer or agent actions."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
