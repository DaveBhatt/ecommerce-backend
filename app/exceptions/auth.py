class EmailAlreadyExistsError(Exception):
    """Raised when an email is already registered."""


class UsernameAlreadyExistsError(Exception):
    """Raised when a username is already registered."""


class InvalidCredentialsError(Exception):
    """Raised when login credentials are invalid."""


class InvalidRefreshTokenError(Exception):
    """Raised when a refresh token is invalid, expired, or revoked."""


class RefreshTokenReuseError(Exception):
    """Raised when an already-used refresh token is presented again."""
