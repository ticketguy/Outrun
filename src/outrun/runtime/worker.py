"""Autonomous background worker lifecycle and scheduler loop."""

from __future__ import annotations

import asyncio
import logging
import signal
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from outrun.config import Settings, get_settings
from outrun.db.session import build_engine, build_session_factory
from outrun.logging import configure_logging
from outrun.reference import populate_reference_universe

from .orchestrator import IngestionOrchestrator

logger = logging.getLogger("outrun.worker")


class AutonomousRuntime:
    """Manages Outrun's background seeding, scheduled ingestion, and processing loop."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        settings: Settings,
    ) -> None:
        self.session_factory = session_factory
        self.settings = settings
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self.started_at: datetime | None = None
        self.last_cycle_at: datetime | None = None
        self.cycles_completed: int = 0
        self.reference_seed_stats: dict[str, Any] | None = None

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    def bootstrap_sync(self) -> dict[str, Any]:
        """Idempotently seed the reference universe (if enabled) and register ingestion jobs."""

        with self.session_factory() as session:
            seed_summary: dict[str, Any] | None = None
            if self.settings.auto_seed_reference:
                stats = populate_reference_universe(session)
                seed_summary = stats.to_dict()
                self.reference_seed_stats = seed_summary
                logger.info(
                    "reference_universe_populated",
                    extra={
                        "total_created": seed_summary["total_created"],
                        "total_updated": seed_summary["total_updated"],
                        "total_unchanged": seed_summary["total_unchanged"],
                    },
                )

            orchestrator = IngestionOrchestrator(session, self.settings)
            jobs = orchestrator.sync_jobs()
            return {
                "reference_seed": seed_summary,
                "jobs_registered": len(jobs),
            }

    def run_cycle_sync(self) -> list[dict[str, Any]]:
        """Execute one synchronous sweep of due ingestion jobs."""

        with self.session_factory() as session:
            orchestrator = IngestionOrchestrator(session, self.settings)
            orchestrator.sync_jobs()
            results = orchestrator.run_due_jobs()
            self.last_cycle_at = datetime.now(timezone.utc)
            self.cycles_completed += 1
            return results

    async def _loop(self) -> None:
        logger.info(
            "autonomous_worker_started",
            extra={"tick_seconds": self.settings.worker_tick_seconds},
        )
        try:
            await asyncio.to_thread(self.bootstrap_sync)
        except Exception:
            logger.exception("autonomous_worker_bootstrap_failed")

        while not self._stop_event.is_set():
            try:
                results = await asyncio.to_thread(self.run_cycle_sync)
                if results:
                    logger.info(
                        "autonomous_worker_cycle_complete",
                        extra={"jobs_executed": len(results), "cycle": self.cycles_completed},
                    )
            except Exception:
                logger.exception("autonomous_worker_cycle_failed")

            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self.settings.worker_tick_seconds,
                )
            except TimeoutError:
                continue

        logger.info("autonomous_worker_stopped")

    async def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        self.started_at = datetime.now(timezone.utc)
        self._task = asyncio.create_task(self._loop(), name="outrun-autonomous-worker")

    async def stop(self) -> None:
        if not self._task:
            return
        self._stop_event.set()
        try:
            await asyncio.wait_for(self._task, timeout=10.0)
        except TimeoutError:
            self._task.cancel()
        self._task = None

    def snapshot(self) -> dict[str, Any]:
        return {
            "worker_enabled": self.settings.worker_enabled,
            "worker_running": self.is_running,
            "auto_seed_reference": self.settings.auto_seed_reference,
            "worker_tick_seconds": self.settings.worker_tick_seconds,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "last_cycle_at": self.last_cycle_at.isoformat() if self.last_cycle_at else None,
            "cycles_completed": self.cycles_completed,
            "reference_seed_stats": self.reference_seed_stats,
        }


async def _run_standalone_worker() -> None:
    settings = get_settings()
    configure_logging(level=settings.log_level, log_format=settings.log_format)
    engine = build_engine(settings.resolve_database_url())
    session_factory = build_session_factory(engine)
    runtime = AutonomousRuntime(session_factory, settings)

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop_event.set)

    await runtime.start()
    await stop_event.wait()
    await runtime.stop()
    engine.dispose()


def main() -> None:
    asyncio.run(_run_standalone_worker())


if __name__ == "__main__":
    main()
