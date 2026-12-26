"""Cuentas de días en la hora local de Mari. El día 1 es el del tatuaje."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.config import settings

LOCAL_TIMEZONE = ZoneInfo(settings.timezone)


def local_now() -> datetime:
    return datetime.now(LOCAL_TIMEZONE)


def local_date(moment: datetime) -> date:
    return moment.astimezone(LOCAL_TIMEZONE).date()


def day_number(tattooed_at: datetime, today: date) -> int:
    return (today - local_date(tattooed_at)).days + 1


def review_is_due(
    tattooed_at: datetime,
    last_reviewed_at: datetime | None,
    follow_up_days: int,
    today: date,
) -> bool:
    tattoo_day = local_date(tattooed_at)

    if (today - tattoo_day).days >= follow_up_days:
        return False

    start = tattoo_day
    if last_reviewed_at is not None:
        reviewed_day = local_date(last_reviewed_at)
        if settings.review_repeat:
            start = max(tattoo_day, reviewed_day)
        elif (reviewed_day - tattoo_day).days >= settings.review_after_days:
            return False

    return (today - start).days >= settings.review_after_days


def photos_deleted_on(tattooed_at: datetime, follow_up_days: int) -> date:
    return local_date(tattooed_at) + timedelta(
        days=follow_up_days + settings.photo_retention_days
    )
