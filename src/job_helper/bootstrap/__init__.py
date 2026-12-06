"""Raíz de composición: crea las dependencias concretas de cada caso de uso."""

from job_helper.bootstrap.daily_shortlist import build_daily_shortlist_service
from job_helper.bootstrap.list_daily_shortlist import (
    DailyShortlistError,
    first_login,
    list_daily_shortlist,
)
from job_helper.bootstrap.purge_old_offers import build_purge_old_offers_service
from job_helper.bootstrap.setup import clean_answers, load_setup, save_setup
from job_helper.bootstrap.web_app import setup_status, start_chrome

__all__ = [
    "DailyShortlistError",
    "build_daily_shortlist_service",
    "build_purge_old_offers_service",
    "clean_answers",
    "first_login",
    "list_daily_shortlist",
    "load_setup",
    "save_setup",
    "setup_status",
    "start_chrome",
]
