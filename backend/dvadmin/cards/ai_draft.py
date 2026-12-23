"""AI 生成新卡片产品草稿: 样例计划书 + 产品手册 + 参考模板 → parser/template。

设计要点: 不要求 AI 输出整份 template(易截断/幻觉), 而是
  - parser.json 全量(AI 生成, schema 校验)
  - template 只输出「相对参考模板的差异」(copy/meta/cover + 按 role 覆盖卡片字段)
后端把差异合并到参考模板, 保证结构/layout/styles 不被破坏。
"""
from __future__ import annotations

import copy
import json
import logging
import re
import shutil
import tempfile
from pathlib import Path

import jsonschema

from . import paths, pipeline

logger = logging.getLogger(__name__)

REQUIRED_INFO = ["sum_insured", "annual_premium", "premium_term", "plan_name"]

# 公司 → 品牌视觉预设。AI 草稿会沿用参考产品的 theme/cover_layout，
# 因此生成后按公司覆盖，避免“PRU 产品却是 YF/AIA 封面”的情况。
_COMPANY_PRESETS = {
    "PRU": {
        "brand": "PRUDENTIAL 保誠保險",
        "theme": "pru-red",
        "cover_layout": "pru",
        "keywords": ["保誠", "保诚", "PRUDENTIAL", "信守明天", "TRST"],
    },
    "AIA": {
        "brand": "AIA HK 友邦保险",
        "theme": "aia-red",
        "cover_layout": "",
        "keywords": ["AIA", "友邦"],
    },
    "YF": {
        "brand": "YF Life 万通保险",
        "theme": "yf-cream",
        "cover_layout": "",
        "keywords": ["萬通", "万通", "YF LIFE"],
    },
    "MNL": {
        "brand": "Manulife 宏利",
        "theme": "manulife-green",
        "cover_layout": "",
        "keywords": ["MANULIFE", "宏利", "宏摯", "宏挚"],
    },
}


def _opt(name, default=None):
    from django.conf import settings
    return getattr(settings, name, None) or default


def _pdf_text(path: Path, pages: int = 8, chars: int = 7000) -> str:
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(path))
        out = []
        for i in range(min(pages, len(doc))):
            try:
                out.append(doc[i].get_textpage().get_text_range())
            except Exception:
                pass
        return "\n".join(out)[:chars]
    except Exception:
        return ""


def _draft_model(cred) -> str:
    """草稿生成用的模型。

    deepseek-flash / *-reasoner 等“推理型”模型在「大段计划书 + 完整 schema」这种
    长提示词下，reasoning 会非常慢（实测 >180s），导致 gunicorn worker 超时被
    SIGKILL（前端只看到 500 internal error）。结构化 JSON 生成改用非推理模型
    更快更稳；可用 settings/env ``CARDS_DRAFT_MODEL`` 覆盖。
    """
    override = str(_opt("CARDS_DRAFT_MODEL", "") or "").strip()
    if override:
        return override
    raw = cred.model or _opt("DEEPSEEK_MODEL", "deepseek-flash") or "deepseek-flash"
    low = raw.lower()
    base = (cred.base_url or "").lower()
    if ("deepseek" in base or low.startswith("deepseek")) and ("flash" in low or "reason" in low):
        return "deepseek-chat"
    return raw


def _llm_json(prompt: str, max_tokens: int = 8000, tenant_id=None) -> dict:
    import litellm

    from dvadmin.aikeys import resolver

    cred = resolver.get_single(tenant_id, "deepseek", require=True, use_context=False)
    if cred is None:  # require=True 时理论上不会发生
        raise RuntimeError("未配置可用的 DeepSeek Key")
    raw_model = _draft_model(cred)
    model = raw_model if raw_model.startswith("openai/") else "openai/" + raw_model
    is_reasoning = ("flash" in raw_model.lower() or "reason" in raw_model.lower())
    base = cred.base_url
    api_key = cred.api_key
    # 单次调用超时 < gunicorn --timeout(180)，避免慢调用把 worker 拖到被 SIGKILL；
    # 超时直接抛出，由视图返回清晰的错误文案。
    timeout = int(_opt("CARDS_LLM_TIMEOUT", 150))

    messages = [
        {"role": "system", "content": "你是保险计划书卡片模板工程师。只输出 JSON。"},
        {"role": "user", "content": prompt},
    ]
    base_kwargs = dict(model=model, api_key=api_key, base_url=base, messages=messages,
                       temperature=0.2, timeout=timeout)

    # 非推理模型输出上限约 8K，不放大；推理模型可能因 reasoning 用尽预算返回空
    # content（finish_reason=length），逐级放大再试。
    budgets: list[int] = []
    if is_reasoning:
        b = max(1, int(max_tokens))
        for _ in range(3):
            budgets.append(b)
            if b >= 32000:
                break
            b = min(b * 2, 32000)
    else:
        budgets = [min(max(1, int(max_tokens)), 8192)]

    last = None
    for budget in budgets:
        kwargs = dict(base_kwargs, max_tokens=budget,
                      response_format={"type": "json_object"})
        try:
            if is_reasoning:
                try:
                    resp = litellm.completion(reasoning_effort="low", **kwargs)
                except Exception:
                    resp = litellm.completion(**kwargs)
            else:
                try:
                    resp = litellm.completion(**kwargs)
                except Exception:
                    # some gateways reject response_format — retry plain
                    resp = litellm.completion(**dict(base_kwargs, max_tokens=budget))
            choice = resp.choices[0]
            finish = getattr(choice, "finish_reason", "") or ""
            msg = choice.message
            text = (msg.content or "").strip()
            if not text:
                last = RuntimeError(
                    f"模型未返回内容 (model={raw_model}, finish_reason={finish or '-'}, "
                    f"max_tokens={budget})；输出可能被截断，已尝试更大预算"
                )
                continue
            text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
            text = re.sub(r"```$", "", text).strip()
            m = re.search(r"\{.*\}", text, re.S)
            return json.loads(m.group(0) if m else text)
        except Exception as exc:  # noqa: BLE001
            last = exc
            if "timeout" in type(exc).__name__.lower() or "timed out" in str(exc).lower():
                raise
    raise last or RuntimeError("AI 生成失败")


def _proposal_markdown(pdf_path: Path, tenant_id=None) -> dict:
    work = Path(tempfile.mkdtemp(prefix="card_ai_"))
    try:
        pipeline._run(["extract_proposal.py", str(pdf_path), "--output-dir", str(work)],
                      timeout=180, tenant_id=tenant_id)
        out = {}
        for key, suffix in (("first", "首页信息"), ("years", "所有保单年"), ("scenario", "不同投资回报")):
            for f in work.glob(f"*-{suffix}.md"):
                out[key] = f.read_text(encoding="utf-8")[:9000]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out


def _schema(name: str) -> dict:
    return json.loads((paths.schemas_dir() / name).read_text(encoding="utf-8"))


_PROMPT = """你是保险计划书卡片模板工程师。根据下面的【样例计划书 md】【产品手册文本】【参考产品模板】，
为一个新保险产品生成卡片模板配置。只输出一个 JSON，格式：

{{
  "product": "<新的 product id>",
  "parser": {{ ...完整的 parser.json，须符合 parser schema... }},
  "template": {{
    "copy": {{ "plan_default": "...", "plan_short": "...", "english_name": "...", "variant": "...", "product_positioning": "...", "positioning_points": ["..."], "label": "...", "hook": "...", "tagline": "..." }},
    "meta": {{ "brand": "...", "footer": "..." }},
    "cover": {{ "image": "assets/..." }},
    "cards": [ {{ "role": "hero", "title": "...", "subtitle": "...", "bound_data": {{ "字段": "值或占位符" }} }} ]
  }}
}}

要求：
- parser 必须能把这个样例计划书解析出关键字段：{required}。重点填写 plan_row 正则、fields 标签、tables(years/scenario) 的列名。数字必须来自 PDF。
- template 只需给出与参考模板不同的部分；cards 按 role 覆盖（不要改 role/layout/styles）。
- copy 必须写出 plan_default / plan_short / english_name / variant / label / hook / tagline（不要让参考产品的旧文案残留）。
- 文案用繁体中文（与样例一致），保留风险提示/非保证声明。
- product id：{pid}。
- **必须严格遵守下面两个 schema**（类型/枚举/必填/不允许额外字段）。特别是 parser 的
  `first_page.plan_row` 必须是对象或 null，不能是字符串。

=== parser schema ===
{parser_schema}

=== template schema ===
{template_schema}

=== 参考产品 template.json ===
{ref_template}

=== 参考产品 parser.json ===
{ref_parser}

=== 样例计划书 - 首页信息 ===
{md_first}

=== 样例计划书 - 所有保单年 ===
{md_years}

=== 样例计划书 - 不同投资回报 ===
{md_scenario}

=== 产品手册文本 ===
{brochure}
"""


def _merge_template(base: dict, merges: dict, pid: str) -> dict:
    tpl = copy.deepcopy(base)
    tpl["product"] = pid
    for key in ("copy", "meta", "cover"):
        if isinstance(merges.get(key), dict):
            tpl.setdefault(key, {}).update(merges[key])
    by_role = {c.get("role"): c for c in tpl.get("cards", [])}
    for item in merges.get("cards") or []:
        if not isinstance(item, dict):
            continue
        ref = by_role.get(item.get("role"))
        if ref is None:
            continue
        for k in ("title", "subtitle", "kicker"):
            if k in item:
                ref[k] = item[k]
        if isinstance(item.get("bound_data"), dict):
            ref.setdefault("bound_data", {}).update(item["bound_data"])
    return tpl


def _infer_company(text: str, fallback: str = "") -> str:
    """从计划书/手册文本推断保险公司代号。"""
    up = (text or "").upper()
    for code, cfg in _COMPANY_PRESETS.items():
        if any(k.upper() in up for k in cfg["keywords"]):
            return code
    return (fallback or "").upper()


def _apply_company_design(template: dict, code: str) -> dict:
    """按公司套用品牌视觉（brand/theme/cover_layout），保证草稿不沿用参考产品的样式。

    公司 → 设计预设；未识别的公司只写回 company，不动 theme/cover_layout。
    """
    code = (code or "").upper().strip()
    meta = template.setdefault("meta", {})
    if code:
        meta["company"] = code
    preset = _COMPANY_PRESETS.get(code)
    if preset:
        meta["brand"] = preset["brand"]
        meta["theme"] = preset["theme"]
        meta["cover_layout"] = preset["cover_layout"]
    return template


def generate_draft(pid: str, base_pid: str, proposal_pdf: Path, brochure_pdf: Path | None = None,
                   company_code: str | None = None, tenant_id=None) -> dict:
    """生成并落盘草稿到 products/<pid>/ (含 _draft.json)。返回摘要。"""
    available = pipeline.list_products(include_drafts=True)
    if pid in available:
        raise ValueError(f"产品 {pid} 已存在")
    if base_pid not in available:
        raise ValueError(f"参考产品不存在: {base_pid}")

    base_tpl = json.loads((paths.products_dir() / base_pid / "template.json").read_text(encoding="utf-8"))
    base_parser = json.loads((paths.products_dir() / base_pid / "parser.json").read_text(encoding="utf-8"))

    md = _proposal_markdown(proposal_pdf, tenant_id=tenant_id)
    brochure = _pdf_text(brochure_pdf) if brochure_pdf else ""

    # 公司：优先用前端选择；未选/token 无法匹配时，从计划书/手册/参考产品品牌推断。
    resolved_company = (company_code or "").upper().strip()
    if resolved_company not in _COMPANY_PRESETS:
        fallback = (base_tpl.get("meta") or {}).get("company", "")
        probe = "\n".join([md.get("first", ""), brochure, (base_tpl.get("meta") or {}).get("brand", "")])
        resolved_company = _infer_company(probe, fallback)

    prompt = _PROMPT.format(
        required=", ".join(REQUIRED_INFO), pid=pid,
        parser_schema=json.dumps(_schema("parser.schema.json"), ensure_ascii=False),
        template_schema=json.dumps(_schema("template.schema.json"), ensure_ascii=False),
        ref_template=json.dumps(base_tpl, ensure_ascii=False),
        ref_parser=json.dumps(base_parser, ensure_ascii=False),
        md_first=md.get("first", ""), md_years=md.get("years", ""), md_scenario=md.get("scenario", ""),
        brochure=brochure,
    )

    def build(result: dict):
        parser = result.get("parser")
        merges = result.get("template") or {}
        if not isinstance(parser, dict):
            raise ValueError("AI 未返回 parser")
        jsonschema.validate(parser, _schema("parser.schema.json"))
        template = _merge_template(base_tpl, merges, pid)
        _apply_company_design(template, resolved_company)
        jsonschema.validate(template, _schema("template.schema.json"))
        return parser, template, merges

    result = _llm_json(prompt, tenant_id=tenant_id)
    try:
        parser, template, tpl_merges = build(result)
    except jsonschema.ValidationError as exc:
        logger.warning("[CARDS] ai draft schema invalid, retrying: %s", exc.message)
        fix_prompt = prompt + (
            f"\n\n注意：上一次输出不符合 schema：{exc.message}。"
            "请修正后重新输出完整 JSON（严格按 schema，plan_row 必须是对象或 null）。"
        )
        result = _llm_json(fix_prompt, max_tokens=6000, tenant_id=tenant_id)
        parser, template, tpl_merges = build(result)
    parser["product"] = pid

    dest = paths.products_dir() / pid
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "parser.json").write_text(json.dumps(parser, ensure_ascii=False, indent=2), encoding="utf-8")
    (dest / "template.json").write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
    shutil.copy(str(proposal_pdf), str(dest / "_sample.pdf"))
    (dest / "_draft.json").write_text(json.dumps({
        "created_at": __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "base_pid": base_pid,
        "name": tpl_merges.get("copy", {}).get("plan_default") or pid,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("[CARDS] AI draft created %s (base=%s)", pid, base_pid)
    return {"product": pid, "base": base_pid,
            "name": tpl_merges.get("copy", {}).get("plan_default") or pid}


def validate_draft(pid: str) -> dict:
    """用草稿 parser 对样例 PDF 提取, 检查关键字段 + 能否构建卡片。"""
    dest = paths.products_dir() / pid
    sample = dest / "_sample.pdf"
    if not sample.exists():
        raise ValueError("缺少样例 PDF")
    work = Path(tempfile.mkdtemp(prefix="card_val_"))
    try:
        pipeline._run(["extract_proposal.py", str(sample), "--output-dir", str(work)], timeout=180)
        data_out = work / "data.json"
        pipeline._run([
            "extract_templated.py", str(work),
            "--parser", str(dest / "parser.json"), "--output", str(data_out),
        ], timeout=90)
        data = json.loads(data_out.read_text(encoding="utf-8"))
        info = data.get("info") or {}
        missing = [k for k in REQUIRED_INFO if info.get(k) in (None, "", "—", "-")]

        pipeline._ensure_imports()
        import build_templated_cards
        template = json.loads((dest / "template.json").read_text(encoding="utf-8"))
        saved = build_templated_cards._LLM_SLOTS
        build_templated_cards._LLM_SLOTS = {}
        try:
            cards = build_templated_cards.build_cards(data, template, style="llm")
        finally:
            build_templated_cards._LLM_SLOTS = saved

        return {
            "product": pid,
            "info": {k: info.get(k) for k in REQUIRED_INFO},
            "missing": missing,
            "card_count": len(cards),
            "ok": not missing and len(cards) > 0,
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)


def publish_draft(pid: str) -> dict:
    dest = paths.products_dir() / pid
    marker = dest / "_draft.json"
    if not marker.exists():
        raise ValueError("不是草稿产品")
    check = validate_draft(pid)
    if not check["ok"]:
        raise ValueError(f"校验未通过: 缺少字段 {check['missing']} / 卡片 {check['card_count']}")
    marker.unlink()
    (dest / "_sample.pdf").unlink(missing_ok=True)
    logger.info("[CARDS] draft published %s", pid)
    return {"product": pid, "card_count": check["card_count"]}
