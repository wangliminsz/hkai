# -*- coding: utf-8 -*-
from __future__ import annotations

import logging
import mimetypes
import re
import time
from pathlib import Path

from celery import shared_task
from django.conf import settings

from dvadmin.funds import holdings as fund_holdings
from dvadmin.funds import prompts
from dvadmin.funds.analysis import qveris_run

from . import services
from .models import DocAiJob

logger = logging.getLogger(__name__)


@shared_task(name="dvadmin.docai.run")
def run_docai(job_id: int):
    """Parse the uploaded file -> QVeris analysis -> HTML report -> email."""
    job = DocAiJob.objects.filter(id=job_id).first()
    if job is None:
        return None
    t0 = time.time()
    step = "正在读取文本…" if job.kind == "text" else "正在解析文件…"
    DocAiJob.objects.filter(id=job_id).update(status="running", step=step)
    data = b""
    zip_bytes = b""
    holdings: list[dict] = []
    try:
        if job.kind == "text":
            content = (job.content_text or "").strip()
            if not content:
                raise RuntimeError("文本内容为空")
            info = f"用户输入的文本内容：\n{content}"
        elif job.kind == "pdf":
            data = Path(job.file_path).read_bytes() if job.file_path else b""
            if not data:
                raise RuntimeError("文件不存在或为空")
            content = services.extract_pdf_text(data)
            try:
                holdings = fund_holdings.extract_top_holdings(data, tenant_id=job.tenant_id) or []
            except Exception as exc:  # noqa: BLE001 - holdings are optional
                logger.warning("[DOCAI] holdings extract failed: %s", exc)
            if content:
                info = f"文件名：{job.filename}\n\nPDF 完整内容：\n{content}"
            elif holdings:
                info = f"文件名：{job.filename}\n\n前十持仓：\n{services.holdings_markdown(holdings)}"
                content = services.holdings_markdown(holdings)
            else:
                raise RuntimeError("未能从 PDF 中提取到文本或持仓内容")
        else:
            files = services.job_files(job)
            if not files:
                raise RuntimeError("文件不存在或为空")
            total = len(files)
            blocks: list[str] = []
            ok = 0
            for i, item in enumerate(files, 1):
                path = Path(item.get("path") or "")
                name = item.get("name") or path.name or f"第{i}张图片"
                DocAiJob.objects.filter(id=job_id).update(step=f"正在识别第 {i}/{total} 张图片…")
                try:
                    if not path.is_file():
                        raise RuntimeError("文件缺失")
                    md = services.extract_image_markdown(path.read_bytes(), tenant_id=job.tenant_id)
                    ok += 1
                except Exception as exc:  # noqa: BLE001 - keep going, other images may be fine
                    logger.warning("[DOCAI] image %s/%s failed: %s", i, total, exc)
                    md = f"（本张图片识别失败：{exc}）"
                blocks.append(f"## 第 {i}/{total} 张图片（{name}）\n\n{md}")
            if ok == 0:
                raise RuntimeError("所有图片均识别失败")
            content = "\n\n".join(blocks)[:services.MAX_TEXT_CHARS]
            info = content
            if total == 1:
                data = Path(files[0]["path"]).read_bytes()
            else:
                try:
                    zip_bytes = services.zip_files(files)
                except Exception as exc:  # noqa: BLE001 - attachment is optional
                    logger.warning("[DOCAI] zip original images failed: %s", exc)

        prompt = (job.prompt or "").strip() or prompts.get_prompt("docai.prompt", services.DEFAULT_PROMPT)
        DocAiJob.objects.filter(id=job_id).update(step="QVeris AI 分析中…", content_text=content[:60000],
                                                  prompt=prompt)
        analysis = qveris_run(info, prompt, system_prompt="", tenant_id=job.tenant_id)

        DocAiJob.objects.filter(id=job_id).update(step="生成报告与 PDF 并发送邮件…", analysis=analysis)
        html = services.render_report_html(job.filename, job.kind, analysis, content, holdings)
        pdf_bytes = b""
        try:
            pdf_bytes = services.render_report_pdf(html)
        except Exception as exc:  # noqa: BLE001 - email should still go out
            logger.warning("[DOCAI] PDF render failed: %s", exc)
        stamp = time.strftime("%Y%m%d")
        display_name = re.sub(r"(?i)^mmexport\d+", "上传文件", Path(job.filename or "文件").name) or "文件"
        text_body = (
            f"您好，附件是「{display_name}」的 AI 分析报告。\n\n"
            f"{(analysis or '').strip()[:20000]}\n\n"
            "—— 本邮件由系统自动发送，请勿直接回复。"
        )
        if job.kind == "text":
            orig_bytes, orig_name, orig_mime = None, "", "application/octet-stream"
        elif job.kind == "image" and zip_bytes:
            orig_bytes = zip_bytes
            orig_name = f"上传图片-{stamp}.zip"
            orig_mime = "application/zip"
        else:
            ext = Path(job.filename or "").suffix.lower() if job.kind != "text" else ""
            orig_bytes = data
            orig_name = f"分析原始文件{ext}" if ext else "分析原始文件"
            orig_mime = mimetypes.guess_type(job.filename or "")[0] or (
                "application/pdf" if job.kind == "pdf" else "application/octet-stream")
        services.send_report_email(
            job.email, job.filename, html,
            pdf_bytes=pdf_bytes, pdf_name=f"AI分析报告-{stamp}.pdf",
            original_bytes=orig_bytes, original_name=orig_name,
            original_mime=orig_mime, text_body=text_body,
        )

        DocAiJob.objects.filter(id=job_id).update(
            status="succeeded", step="done", report_html=html,
            duration_ms=int((time.time() - t0) * 1000))
        logger.info("[DOCAI] job %s done in %.1fs", job_id, time.time() - t0)
    except Exception as exc:  # noqa: BLE001
        DocAiJob.objects.filter(id=job_id).update(
            status="failed", step="failed", error=f"{type(exc).__name__}: {exc}",
            duration_ms=int((time.time() - t0) * 1000))
        logger.exception("[DOCAI] job %s failed", job_id)
    return None
