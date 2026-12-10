"""Dependency wiring for dashboard sections."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.dashboard_repository import SqlAlchemyDashboardRepository
from application.use_cases.dashboard.get_dashboard_section_use_case import (
    GetDashboardPlaybackActivityUseCase,
    GetDashboardRecentPlaybackUseCase,
    GetDashboardRecentScreensUseCase,
    GetDashboardSummaryUseCase,
)
from drivers.database.database import session_dependency
from ports.repositories.dashboard_repository import DashboardRepository


def get_dashboard_repository(
    session: Annotated[AsyncSession, Depends(session_dependency)],
) -> DashboardRepository:
    return SqlAlchemyDashboardRepository(session)


DashboardRepositoryDependency = Annotated[DashboardRepository, Depends(get_dashboard_repository)]


def get_dashboard_summary_use_case(
    repository: DashboardRepositoryDependency,
) -> GetDashboardSummaryUseCase:
    return GetDashboardSummaryUseCase(repository)


def get_dashboard_playback_activity_use_case(
    repository: DashboardRepositoryDependency,
) -> GetDashboardPlaybackActivityUseCase:
    return GetDashboardPlaybackActivityUseCase(repository)


def get_dashboard_recent_screens_use_case(
    repository: DashboardRepositoryDependency,
) -> GetDashboardRecentScreensUseCase:
    return GetDashboardRecentScreensUseCase(repository)


def get_dashboard_recent_playback_use_case(
    repository: DashboardRepositoryDependency,
) -> GetDashboardRecentPlaybackUseCase:
    return GetDashboardRecentPlaybackUseCase(repository)


DashboardSummary = Annotated[GetDashboardSummaryUseCase, Depends(get_dashboard_summary_use_case)]
DashboardPlaybackActivity = Annotated[
    GetDashboardPlaybackActivityUseCase, Depends(get_dashboard_playback_activity_use_case)
]
DashboardRecentScreens = Annotated[
    GetDashboardRecentScreensUseCase, Depends(get_dashboard_recent_screens_use_case)
]
DashboardRecentPlayback = Annotated[
    GetDashboardRecentPlaybackUseCase, Depends(get_dashboard_recent_playback_use_case)
]
