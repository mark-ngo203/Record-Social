import datetime as dt


def utc_now() -> dt.datetime:
    """Column default for timestamps.

    Pass the function itself (`default=utc_now`) so it runs for every row. `default=utc_now()` would run once,
    when the app starts, and give every row that same time.
    """
    return dt.datetime.now(dt.timezone.utc)
