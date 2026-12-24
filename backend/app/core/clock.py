from datetime import UTC, date, datetime, timedelta

IST = timedelta(hours=5, minutes=30)


def today() -> date:
    """The current date in India, where deposits mature."""
    return (datetime.now(UTC) + IST).date()
