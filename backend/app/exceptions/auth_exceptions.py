class InvalidCredentialsError(Exception):
    def __init__(self):
        # Deliberately identical for unknown username and wrong password (prevents user enumeration).
        super().__init__("Invalid username or password")
