from __future__ import annotations

import logging
import queue
import shutil
import threading
import time
from pathlib import Path

from celery import shared_task
from django.db import close_old_connections
from django.utils import timezone

from dvadmin.aikeys.context import reset_current_tenant_id, set_current_tenant_id

from . import paths, runner
from .engine.portal import NeedsHumanError
from .models import ProposalJob

logger = logging.getLogger(__name__)


def _wall_clock() -> str:
    """当前时间(按 Django TIME_ZONE)，避免依赖服务器 OS 时区。"""
    from datetime import datetime, timezone as dt_timezone
    from zoneinfo import ZoneInfo

    from django.conf import settings

    tz = ZoneInfo(getattr(settings, "TIME_ZONE", "Asia/Shanghai") or "Asia/Shanghai")
    return datetime.now(dt_timezone.utc).astimezone(tz).strftime("%H:%M:%S")


def _flush(job_id: int, lines: list[str]) -> None:
    if not lines:
        return
    job = ProposalJob.objects.filter(id=job_id).first()
    if job is None:
        return
    job.logs = (job.logs + "\n" + "\n".join(lines)) if job.logs else "\n".join(lines)
    if len(job.logs) > 30000:
        job.logs = job.logs[-30000:]
    job.save(update_fields=["logs"])
    lines.clear()


def _log_thread(job_id: int, q: "queue.Queue", stop: threading.Event) -> None:
    """Own thread for DB writes (the engine runs inside an asyncio loop)."""
    close_old_connections()
    buf: list[str] = []
    last = 0.0
    while True:
        try:
            item = q.get(timeout=1.0)
        except queue.Empty:
            item = "\0"  # sentinel-ish tick
        if item is None:
            break
        if item != "\0":
            buf.append(item)
        now = time.time()
        if buf and (now - last >= 1.2 or len(buf) >= 40):
            _flush(job_id, buf)
            last = now
        if stop.is_set() and q.empty():
            break
    _flush(job_id, buf)
    close_old_connections()


@shared_task(name="dvadmin.proposal.run_proposal")
def run_proposal_task(job_id: int):
    job = ProposalJob.objects.filter(id=job_id).select_related("portal").first()
    if job is None:
        return None
    if job.portal is None:
        ProposalJob.objects.filter(id=job_id).update(
            status="failed", error="未配置保险公司门户", finished_at=timezone.now())
        return None

    # extract plain creds BEFORE entering async (avoid lazy DB access in the loop)
    profile_dir = paths.profile_dir() / f"portal_{job.portal_id or 'default'}"
    portal_creds = {
        "base": job.portal.base_url,
        "account": job.portal.account,
        "password": job.portal.get_password(),
        "data_dir": str(profile_dir),
    }
    text, create_pdf = job.text, job.create_pdf

    ProposalJob.objects.filter(id=job_id).update(status="running", started_at=timezone.now())

    t0 = time.monotonic()
    last_ts = t0

    def _mmss(seconds: float) -> str:
        total = int(max(0, seconds))
        return f"{total // 60:02d}:{total % 60:02d}"

    log_q: "queue.Queue" = queue.Queue()
    stop = threading.Event()
    flusher = threading.Thread(target=_log_thread, args=(job_id, log_q, stop), daemon=True)
    flusher.start()

    def log(line: str) -> None:
        nonlocal last_ts
        line = (line or "").rstrip()
        if not line:
            return
        now = time.monotonic()
        prefix = (f"[{_wall_clock()} "
                  f"+{_mmss(now - t0)} Δ{_mmss(now - last_ts)}]")
        last_ts = now
        log_q.put(f"{prefix} {line}")

    try:
        token = set_current_tenant_id(job.tenant_id)
        try:
            out = runner.run_proposal(text, create_pdf, portal_creds, log)
        finally:
            reset_current_tenant_id(token)
        log(f"✅ 完成，总耗时 {_mmss(time.monotonic() - t0)}")
        stop.set()
        log_q.put(None)
        flusher.join(timeout=15)

        fields: dict = {
            "status": "succeeded",
            "finished_at": timezone.now(),
            "params": out.get("case") or {},
        }
        pdf = out.get("pdf")
        if pdf and Path(pdf).exists():
            dest = paths.pdf_dir() / f"{job_id}_{Path(pdf).name}"
            shutil.copy(str(pdf), str(dest))
            fields["pdf_path"] = dest.name
            fields["pdf_name"] = Path(pdf).name
        ProposalJob.objects.filter(id=job_id).update(**fields)
        logger.info("[PROPOSAL] job %s succeeded pdf=%s", job_id, fields.get("pdf_name"))
    except NeedsHumanError as exc:
        log(f"⚠️ 需人工处理：{exc}")
        stop.set()
        log_q.put(None)
        flusher.join(timeout=15)
        ProposalJob.objects.filter(id=job_id).update(
            status="needs_human", error=str(exc), finished_at=timezone.now())
    except Exception as exc:  # noqa: BLE001
        log(f"❌ 失败：{type(exc).__name__}: {exc}")
        stop.set()
        log_q.put(None)
        flusher.join(timeout=15)
        ProposalJob.objects.filter(id=job_id).update(
            status="failed", error=f"{type(exc).__name__}: {exc}", finished_at=timezone.now())
        logger.exception("[PROPOSAL] job %s failed", job_id)
    return None
