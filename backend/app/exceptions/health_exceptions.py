class DatabaseUnavailableError(Exception):
    def __init__(self):
        super().__init__("Database unavailable")
