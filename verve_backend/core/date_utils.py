from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, AwareDatetime, BeforeValidator


def _parse_timestamp(value: object) -> datetime:
    if isinstance(value, str):
        return datetime.fromisoformat(value)
    if isinstance(value, datetime):
        return value
    raise ValueError("Timestamps must be datetime strings or datetime values")


def _normalize_timestamp_to_utc(value: datetime) -> datetime:
    try:
        return value.astimezone(UTC)
    except OverflowError as exc:
        raise ValueError("Timestamp cannot be represented in UTC") from exc


OffsetTimestamp = Annotated[AwareDatetime, BeforeValidator(_parse_timestamp)]
UtcTimestamp = Annotated[OffsetTimestamp, AfterValidator(_normalize_timestamp_to_utc)]


def to_utc_with_default_timezone(value: datetime, timezone: ZoneInfo) -> datetime:
    """Interpret offsetless input in the user's timezone and return UTC."""
    if value.utcoffset() is None:
        value = value.replace(tzinfo=timezone)
    return value.astimezone(UTC)


def get_local_date_range_utc_bounds(
    start_date: date, end_date: date, timezone: ZoneInfo
) -> tuple[datetime, datetime]:
    """Convert an inclusive local start and exclusive local end to UTC."""
    start = datetime(start_date.year, start_date.month, start_date.day, tzinfo=timezone)
    end = datetime(end_date.year, end_date.month, end_date.day, tzinfo=timezone)
    return start.astimezone(UTC), end.astimezone(UTC)


def get_local_period_utc_bounds(
    year: int, month: int | None, timezone: ZoneInfo
) -> tuple[datetime, datetime]:
    """Return UTC bounds for a year or month in the user's timezone."""
    start_month = month if month is not None else 1
    start_date = date(year, start_month, 1)
    if month is None or month == 12:
        end_year, end_month = year + 1, 1
    else:
        end_year, end_month = year, month + 1
    end_date = date(end_year, end_month, 1)
    return get_local_date_range_utc_bounds(start_date, end_date, timezone)


def get_week_date_range(year: int, week: int) -> tuple[date, date]:
    """
    Get the start and end dates for an ISO week (exclusive range).
    """
    jan_4 = datetime(year, 1, 4)  # Always in first week in ISO 8601
    week_1_monday = jan_4 - timedelta(days=jan_4.weekday())
    start_date = week_1_monday + timedelta(weeks=week - 1)
    end_date = start_date + timedelta(days=7)  # Exclusive end

    return start_date.date(), end_date.date()


def get_month_grid(year: int, month: int) -> list[list[date]]:
    first_day = date(year, month, 1)
    weekday_of_first = first_day.weekday()

    if month == 12:
        last_day = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        last_day = date(year, month + 1, 1) - timedelta(days=1)

    start_date = first_day - timedelta(days=weekday_of_first)

    grid = []
    current_date = start_date

    while current_date <= last_day or len(grid) == 0 or current_date.weekday() != 0:
        week = []
        for _ in range(7):
            week.append(current_date)
            current_date += timedelta(days=1)
        grid.append(week)

        if current_date > last_day and current_date.weekday() == 0:
            break

    return grid


def get_all_dates_in_month(year: int, month: int) -> list[date]:
    """
    Generate all dates for a given month.

    Args:
        year: The year
        month: The month (1-12)

    Returns:
        List of all dates in the month
    """
    first_day = date(year, month, 1)

    if month == 12:
        last_day = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        last_day = date(year, month + 1, 1) - timedelta(days=1)

    dates = []
    current_date = first_day
    while current_date <= last_day:
        dates.append(current_date)
        current_date += timedelta(days=1)

    return dates


def get_week_numbers_between_dates(start_date: date, end_date: date) -> list[int]:
    """
    Generate all ISO week numbers between two dates (inclusive).

    Args:
        start_date: Start date
        end_date: End date

    Returns:
        List of week numbers for all weeks between the dates
    """
    weeks = []
    current_date = start_date

    while current_date <= end_date:
        week_number = current_date.isocalendar()[1]

        if not weeks or weeks[-1] != week_number:
            weeks.append(week_number)

        current_date += timedelta(days=1)

    return weeks


def iso_week_date_weeks_ago(
    weeks_back: int, timezone: ZoneInfo, iso_weekday: int = 1
) -> date:
    if weeks_back < 0:
        raise ValueError("weeks_back must be >= 0")

    if not 1 <= iso_weekday <= 7:
        raise ValueError("iso_weekday must be in range 1..7")

    today = datetime.now(timezone).date()
    target = today - timedelta(weeks=weeks_back)
    iso = target.isocalendar()

    return datetime.fromisocalendar(iso.year, iso.week, iso_weekday).date()


if __name__ == "__main__":
    from pprint import pprint

    pprint(get_month_grid(2025, 11))
