"""Raíz de composición: crea las dependencias concretas de cada caso de uso."""

from job_helper.bootstrap.daily_shortlist import build_daily_shortlist_service
from job_helper.bootstrap.list_daily_shortlist import (
    DailyShortlistError,
    first_login,
    list_daily_shortlist,
)
from job_helper.bootstrap.purge_old_offers import build_purge_old_offers_service
from job_helper.bootstrap.tailor_applications import (
    build_tailor_applications_service,
    tailor_shortlist_applications,
)

__all__ = [
    "DailyShortlistError",
    "build_daily_shortlist_service",
    "build_purge_old_offers_service",
    "build_tailor_applications_service",
    "first_login",
    "list_daily_shortlist",
    "tailor_shortlist_applications",
]
