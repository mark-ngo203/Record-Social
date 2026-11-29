class InvalidCredentialsError(Exception):
    def __init__(self):
        # Deliberately identical for unknown username and wrong password (prevents user enumeration).
        super().__init__("Invalid username or password")


class PermissionDeniedError(Exception):
    """The caller is authenticated but not allowed to perform this action (HTTP 403)."""
    def __init__(self, message: str = "You do not have permission to perform this action"):
        super().__init__(message)
