# -*- coding: utf-8 -*-
from __future__ import annotations

import logging
import mimetypes
import re
from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.http import FileResponse, HttpResponse
from django.utils.translation import gettext_lazy as _
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.tokens import AccessToken

from dvadmin.system.models import Users
from dvadmin.utils.json_response import ErrorResponse, SuccessResponse

from dvadmin.funds import prompts as fund_prompts

from . import services
from .models import DocAiJob, DocAiSetting, DocAiUserPrompt
from .permissions import DocAiPermission, access_info
from .services import (
    MAX_FILE_BYTES,
    MAX_IMAGES,
    MAX_TEXT_CHARS,
    MAX_TOTAL_BYTES,
    detect_kind,
    job_files,
    zip_files,
)
from .tasks import run_docai

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _serialize(job: DocAiJob, with_html: bool = False) -> dict:
    data = {
        "id": job.id, "kind": job.kind, "filename": job.filename, "email": job.email,
        "status": job.status, "step": job.step, "error": job.error,
        "analysis": job.analysis, "duration_ms": job.duration_ms,
        "file_count": len(job_files(job)),
        "created_at": job.create_datetime.strftime("%Y-%m-%d %H:%M:%S") if job.create_datetime else None,
    }
    if with_html:
        data["report_html"] = job.report_html
    return data


def _validate_emails(email: str) -> str:
    parts = [p.strip() for p in re.split(r"[,;，；]", email or "") if p.strip()]
    if not parts:
        raise ValueError("请填写收件邮箱")
    bad = [p for p in parts if not _EMAIL_RE.fullmatch(p)]
    if bad:
        raise ValueError(f"邮箱格式不正确: {', '.join(bad)}")
    return ",".join(parts)


def _safe_name(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', "-", name or "upload").strip(" -")
    return name[:120] or "upload"


def _text_filename(text: str) -> str:
    line = next((ln.strip() for ln in (text or "").splitlines() if ln.strip()), "")
    snippet = re.sub(r"\s+", " ", line)[:40]
    return _safe_name(f"文本：{snippet}") if snippet else "文本输入"


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def access(request):
    info = access_info(request.user)
    data = dict(info)
    if request.user.is_superuser:
        s = DocAiSetting.load()
        data["settings"] = {
            "allow_internal": s.allow_internal,
            "allow_manager": s.allow_manager,
            "allow_member": s.allow_member,
        }
    return SuccessResponse(data=data)


_MAX_PROMPT_CHARS = 12000


def _prompt_payload(user) -> dict:
    default_prompt = fund_prompts.get_prompt("docai.prompt", services.DEFAULT_PROMPT)
    row = DocAiUserPrompt.objects.filter(user=user).first()
    user_prompt = (row.prompt if row else "") or ""
    return {
        "default_prompt": default_prompt,
        "user_prompt": user_prompt,
        "prompt": user_prompt or default_prompt,
    }


@api_view(["GET", "PUT"])
@permission_classes([DocAiPermission])
def prompts_view(request):
    """当前用户的自定义分析提示词；GET 返回默认值 + 用户覆盖，PUT 保存或清空覆盖。"""
    if request.method == "PUT":
        text = str(request.data.get("prompt") or "").strip()[:_MAX_PROMPT_CHARS]
        row = DocAiUserPrompt.objects.filter(user=request.user).first()
        if not text:
            if row is not None:
                row.delete()
                logger.info("[DOCAI] prompt reset to default by %s", request.user.username)
        elif row is None:
            DocAiUserPrompt.objects.create(
                user=request.user, prompt=text, creator=request.user,
                modifier=request.user.username, dept_belong_id=getattr(request.user, "dept_id", None),
            )
            logger.info("[DOCAI] prompt saved by %s", request.user.username)
        elif row.prompt != text:
            row.prompt = text
            row.modifier = request.user.username
            row.save(update_fields=["prompt", "modifier", "update_datetime"])
            logger.info("[DOCAI] prompt updated by %s", request.user.username)
    return SuccessResponse(data=_prompt_payload(request.user))


@api_view(["GET", "PUT"])
@permission_classes([IsAuthenticated])
def settings_view(request):
    if not request.user.is_superuser:
        return ErrorResponse(msg=_("仅超级管理员可修改"))
    s = DocAiSetting.load()
    if request.method == "PUT":
        for f in ("allow_internal", "allow_manager", "allow_member"):
            if f in request.data:
                setattr(s, f, bool(request.data.get(f)))
        s.save()
        logger.info("[DOCAI] settings updated by %s", request.user.username)
    return SuccessResponse(data={
        "allow_internal": s.allow_internal,
        "allow_manager": s.allow_manager,
        "allow_member": s.allow_member,
    })


@api_view(["POST"])
@permission_classes([DocAiPermission])
def analyze(request):
    uploads = request.FILES.getlist("file")
    text = str(request.data.get("text") or "").strip()
    if not uploads and not text:
        return ErrorResponse(msg=_("请上传 PDF/图片，或粘贴文本"))
    if not uploads and len(text) > MAX_TEXT_CHARS:
        return ErrorResponse(msg=_(f"文本过长（最多 {MAX_TEXT_CHARS} 字）"))

    blobs: list[bytes] = []
    names: list[str] = []
    kinds: list[str] = []
    if uploads:
        total = 0
        for upload in uploads:
            data = upload.read()
            if not data:
                return ErrorResponse(msg=_(f"文件为空：{upload.name}"))
            if len(data) > MAX_FILE_BYTES:
                return ErrorResponse(msg=_(f"文件过大（单文件最大 30MB）：{upload.name}"))
            file_kind = detect_kind(data)
            if not file_kind:
                return ErrorResponse(msg=_("只支持 PDF 或图片（PNG/JPEG/GIF/WebP/BMP）"))
            total += len(data)
            blobs.append(data)
            names.append(_safe_name(upload.name))
            kinds.append(file_kind)
        if total > MAX_TOTAL_BYTES:
            return ErrorResponse(msg=_("文件总大小过大（最大 100MB）"))
        if kinds.count("image") > MAX_IMAGES:
            return ErrorResponse(msg=_(f"图片最多 {MAX_IMAGES} 张"))
        if len(uploads) == 1 and kinds[0] == "pdf":
            kind = "pdf"
            filename = names[0]
        elif all(k == "image" for k in kinds):
            kind = "image"
            filename = names[0] if len(names) == 1 else f"{len(names)} 张图片"
        else:
            return ErrorResponse(msg=_("暂不支持 PDF 与图片混传，或多份 PDF 一起上传"))
    else:
        kind = "text"
        filename = _text_filename(text)

    try:
        email = _validate_emails(str(request.data.get("email") or ""))
    except ValueError as exc:
        return ErrorResponse(msg=str(exc))

    prompt = str(request.data.get("prompt") or "").strip()
    if not prompt and kind != "text":  # backward compatibility with the old two-field form
        legacy = "prompt_image" if kind == "image" else "prompt_pdf"
        prompt = str(request.data.get(legacy) or "").strip()
    if not prompt:  # fall back to this user's saved prompt
        saved = DocAiUserPrompt.objects.filter(user=request.user).first()
        prompt = (saved.prompt if saved else "") or ""
    prompt = prompt.strip()[:_MAX_PROMPT_CHARS]

    job = DocAiJob.objects.create(
        user=request.user, tenant_id=getattr(request.user, "tenant_id", None),
        kind=kind, filename=filename, email=email, status="queued", step="queued",
        prompt=prompt, content_text=text if kind == "text" else "",
    )
    if kind != "text":
        root = Path(getattr(settings, "DOCAI_DATA_DIR", "") or (Path(settings.BASE_DIR) / "docai_data"))
        folder = root / str(job.id)
        folder.mkdir(parents=True, exist_ok=True)
        if kind == "pdf":
            path = folder / filename
            path.write_bytes(blobs[0])
            DocAiJob.objects.filter(id=job.id).update(file_path=str(path))
        else:
            files: list[dict] = []
            for i, (name, blob) in enumerate(zip(names, blobs), 1):
                target = folder / f"{i:02d}_{name}"
                target.write_bytes(blob)
                files.append({"name": name, "path": str(target)})
            DocAiJob.objects.filter(id=job.id).update(
                files=files, file_path=files[0]["path"] if files else "")

    run_docai.apply_async(args=[job.id], queue="docai")
    size = len(text) if kind == "text" else sum(len(b) for b in blobs)
    logger.info("[DOCAI] job %s queued by %s (%s, %s files, %s bytes)",
                job.id, request.user.username, kind, len(blobs), size)
    return SuccessResponse(data={"id": job.id}, msg=_("已提交，分析完成后会发送邮件"))


@api_view(["GET"])
@permission_classes([DocAiPermission])
def jobs(request):
    qs = DocAiJob.objects.all()
    if not request.user.is_superuser:
        qs = qs.filter(user=request.user)
    return SuccessResponse(data=[_serialize(j) for j in qs.order_by("-id")[:50]])


@api_view(["GET"])
@permission_classes([DocAiPermission])
def job_detail(request, pk: int):
    job = DocAiJob.objects.filter(id=pk).first()
    if job is None or (not request.user.is_superuser and job.user_id != request.user.id):
        return ErrorResponse(msg=_("任务不存在"))
    return SuccessResponse(data=_serialize(job, with_html=True))


def _report_user_and_job(request, pk: int):
    """Resolve the requesting user (JWT header or ?token=) and the job it may read."""
    token = request.GET.get("token", "")
    user = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
    if user is None and token:
        try:
            user = Users.objects.filter(id=AccessToken(token)["user_id"]).first()
        except Exception:  # noqa: BLE001
            user = None
    if user is None:
        return None, None
    job = DocAiJob.objects.filter(id=pk).first()
    if job is None or (not user.is_superuser and job.user_id != user.id):
        return user, None
    return user, job


def report(request, pk: int):
    """HTML report (for the '查看报告' link). Supports ?token=<jwt>."""
    user, job = _report_user_and_job(request, pk)
    if user is None:
        return HttpResponse("unauthorized", status=401, content_type="text/plain")
    if job is None:
        return HttpResponse("not found", status=404, content_type="text/plain")
    if not job.report_html:
        return HttpResponse("report not ready", status=404, content_type="text/plain")
    resp = HttpResponse(job.report_html, content_type="text/html; charset=utf-8")
    resp["Content-Disposition"] = "inline"
    resp["Cache-Control"] = "private, max-age=60"
    return resp


def report_pdf(request, pk: int):
    """PDF report download. Supports ?token=<jwt>."""
    user, job = _report_user_and_job(request, pk)
    if user is None:
        return HttpResponse("unauthorized", status=401, content_type="text/plain")
    if job is None:
        return HttpResponse("not found", status=404, content_type="text/plain")
    if not job.report_html:
        return HttpResponse("report not ready", status=404, content_type="text/plain")
    try:
        pdf_bytes = services.render_report_pdf(job.report_html)
    except Exception as exc:  # noqa: BLE001
        logger.exception("[DOCAI] PDF render failed for job %s", pk)
        return HttpResponse(f"PDF generation failed: {exc}", status=500, content_type="text/plain")
    stem = re.sub(r'[\\/:*?"<>|]+', "_", Path(job.filename or "report").stem).strip(" .")[:80] or "report"
    fname = f"{stem}-AI分析报告.pdf"
    resp = HttpResponse(pdf_bytes, content_type="application/pdf")
    resp["Content-Disposition"] = (
        f"attachment; filename=report-{pk}.pdf; filename*=UTF-8''{quote(fname)}"
    )
    resp["Cache-Control"] = "private, max-age=60"
    return resp


def original_file(request, pk: int):
    """Download the original uploaded PDF/image. Supports ?token=<jwt>."""
    user, job = _report_user_and_job(request, pk)
    if user is None:
        return HttpResponse("unauthorized", status=401, content_type="text/plain")
    if job is None:
        return HttpResponse("not found", status=404, content_type="text/plain")
    if job.kind == "text":
        content = job.content_text or ""
        stem = re.sub(r'[\\/:*?"<>|]+', "_", Path(job.filename or "文本输入").stem).strip(" .")[:80] or "文本输入"
        fname = f"{stem}.txt"
        resp = HttpResponse(content, content_type="text/plain; charset=utf-8")
        resp["Content-Disposition"] = (
            f"attachment; filename=input-{pk}.txt; filename*=UTF-8''{quote(fname)}"
        )
        resp["Cache-Control"] = "private, max-age=60"
        return resp
    if job.kind == "image":
        files = job_files(job)
        if len(files) > 1:
            zip_bytes = zip_files(files)
            stem = re.sub(r'[\\/:*?"<>|]+', "_", Path(job.filename or "图片").stem).strip(" .")[:80] or "图片"
            fname = f"{stem}.zip"
            resp = HttpResponse(zip_bytes, content_type="application/zip")
            resp["Content-Disposition"] = (
                f"attachment; filename=original-{pk}.zip; filename*=UTF-8''{quote(fname)}"
            )
            resp["Cache-Control"] = "private, max-age=60"
            return resp
    path = Path(job.file_path) if job.file_path else None
    if not path or not path.is_file():
        root = Path(getattr(settings, "DOCAI_DATA_DIR", "") or (Path(settings.BASE_DIR) / "docai_data"))
        path = root / str(job.id) / (job.filename or "")
    if not path.is_file():
        return HttpResponse("original file not found", status=404, content_type="text/plain")
    mime = mimetypes.guess_type(job.filename or path.name)[0] or "application/octet-stream"
    fname = job.filename or path.name
    resp = FileResponse(open(path, "rb"), content_type=mime)
    resp["Content-Disposition"] = (
        f"attachment; filename=original-{pk}{path.suffix}; filename*=UTF-8''{quote(fname)}"
    )
    resp["Cache-Control"] = "private, max-age=60"
    return resp
