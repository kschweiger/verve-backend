import json
from datetime import datetime
from enum import StrEnum
from functools import lru_cache
from importlib.resources import files
from typing import Annotated, Literal

from fastapi import Query

import verve_backend.locales
from verve_backend.models import SupportedLocale

CatalogLocale = Annotated[
    SupportedLocale | None,
    Query(description="Defaults to the account preference, or English if unset."),
]


class TimeOfDay(StrEnum):
    MORNING = "morning"  # 05:00 - 11:59
    AFTERNOON = "afternoon"  # 12:00 - 17:59
    EVENING = "evening"  # 18:00 - 21:59
    NIGHT = "night"  # 22:00 - 04:59


@lru_cache()
def load_translations(locale: SupportedLocale) -> dict:
    """Load translations using importlib.resources and cache in memory"""
    try:
        locale_file = files(verve_backend.locales).joinpath(f"{locale}.json")
        return json.loads(locale_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        # Fallback to English
        locale_file = files(verve_backend.locales).joinpath("en.json")
        return json.loads(locale_file.read_text(encoding="utf-8"))


def get_time_of_day(timestamp: datetime) -> TimeOfDay:
    """Determine time of day from timestamp"""
    hour = timestamp.hour

    if 5 <= hour < 12:
        return TimeOfDay.MORNING
    elif 12 <= hour < 18:
        return TimeOfDay.AFTERNOON
    elif 18 <= hour < 22:
        return TimeOfDay.EVENING
    else:  # 22-04
        return TimeOfDay.NIGHT


def get_activity_name(
    activity_type: str,
    timestamp: datetime,
    locale: str = "en",
    *,
    activity_sub_type: str | None = None,
) -> str:
    """Use the most specific localized name available for the time of day."""
    translations = load_translations(locale)
    time_of_day = get_time_of_day(timestamp).value
    type_key = activity_type.lower().replace(" ", "_")
    if activity_sub_type is not None:
        sub_type_key = activity_sub_type.lower().replace(" ", "_")
        sub_type_names = translations.get("activity_sub_type_name", {}).get(
            type_key, {}
        )
        if name := sub_type_names.get(sub_type_key, {}).get(time_of_day):
            return name

    activity_names = translations["activity_name"]
    return activity_names.get(type_key, activity_names["default"])[time_of_day]


def get_tag_name(
    name: str,
    locale: str = "en",
    data_type: Literal["tag", "tag_category"] = "tag",
) -> str:
    if locale == "en":
        return name
    translations = load_translations(locale)

    tag_translations = translations[data_type]
    if name in tag_translations:
        return tag_translations[name]
    return name
