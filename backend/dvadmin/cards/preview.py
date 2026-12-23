"""Single-card HTML preview for the template editor (ported from refer-03 admin.py)."""
from __future__ import annotations

import json
from pathlib import Path

from . import paths, pipeline


def _style_card_raw_indices(template: dict, product: str, style: str) -> list[int]:
    out = []
    for i, card in enumerate(template.get("cards", [])):
        if product in (card.get("omit_when") or []):
            continue
        style_filter = card.get("styles")
        if style_filter and style not in style_filter:
            continue
        out.append(i)
    return out


def _age_variant(product: str, age: str) -> str:
    """Resolve parser.json variant.age_rules for the preview sample age."""
    import product_registry

    try:
        age_val = float(str(age).replace(",", "").strip())
    except (TypeError, ValueError):
        return ""
    rules = (product_registry.load_parser(product).get("variant") or {}).get("age_rules") or []
    for rule in rules:
        min_age = rule.get("min_age")
        max_age = rule.get("max_age")
        if min_age is not None and age_val < min_age:
            continue
        if max_age is not None and age_val > max_age:
            continue
        return str(rule.get("key") or "")
    return ""


def _resolve_preview_card(product: str, card_idx: int, style: str, edits: dict, sample_data: dict | None):
    pipeline._ensure_imports()
    import build_templated_cards
    import product_registry

    template = product_registry.load_template(product)

    if sample_data:
        cards = build_templated_cards.build_cards(sample_data, template, style=style)
        if not 0 <= card_idx < len(cards):
            raise ValueError(f"card_idx {card_idx} out of range")
        card = cards[card_idx]
    else:
        structs = product_registry.card_structures_for(product, style=style)
        if not 0 <= card_idx < len(structs):
            raise ValueError(f"card_idx {card_idx} out of range")
        raw_idx = _style_card_raw_indices(template, product, style)[card_idx]
        card_tpl = (template.get("cards") or [])[raw_idx]

        copy = template.get("copy") or {}
        age = str(copy.get("preview_age") or "45")
        info = {
            "name": str(copy.get("preview_name") or "样例客户"),
            "gender": str(copy.get("preview_gender") or "男性"),
            "age": age,
            "age_anb": str(int(age) + 1) if age.isdigit() else "",
            "smoking": str(copy.get("preview_smoking") or "非吸烟"),
            "currency": str(copy.get("preview_currency") or "美元"),
            "sum_insured": str(copy.get("preview_sum_insured") or "1,000,000"),
            "nominal_amount": str(copy.get("preview_nominal_amount") or ""),
            "base_sum_insured": str(copy.get("preview_base_sum_insured") or ""),
            "upgrade_sum_insured": str(copy.get("preview_upgrade_sum_insured") or ""),
            "annual_premium": str(copy.get("preview_annual_premium") or "25,000"),
            "premium_total": str(copy.get("preview_premium_total") or "250,000"),
            "premium_term": str(copy.get("preview_premium_term") or "10"),
            "country_group": str(copy.get("preview_country_group") or "地区 B"),
            "plan_name": (template.get("copy") or {}).get("plan_default", product),
            "policy_term_display": "终身",
        }
        info["salutation"] = build_templated_cards.card_lib.salutation(info)
        preview_variant = _age_variant(product, age)
        ctx = build_templated_cards._build_ctx(
            {
                "product": product, "plan_name": info["plan_name"], "info": info,
                "variant": preview_variant,
                "tables": {"years": {"cash": [], "death": []}, "scenario": {"cash": [], "death": []}},
            },
            template, preview_variant,
        )
        bound = dict(card_tpl.get("bound_data") or {})
        if preview_variant:
            v_over = (card_tpl.get("variants") or {}).get(preview_variant)
            if isinstance(v_over, dict):
                bound = build_templated_cards._deep_merge(bound, v_over)
        role_layout = build_templated_cards.ROLE_TO_LAYOUT.get(
            style, build_templated_cards.ROLE_TO_LAYOUT["llm"])
        layout = role_layout.get(card_tpl.get("role"), "llm-letter")
        card = {"role": card_tpl.get("role"), "file": "", "layout": layout}
        card.update(build_templated_cards._resolve_value(bound, ctx))

    for k, v in (edits or {}).items():
        card[k] = v
    card["title"] = (edits or {}).get("title", card.get("title", ""))
    card["title_zh_short"] = (edits or {}).get(
        "title_zh_short", card.get("title_zh_short", card.get("title", "")))

    if card.get("layout") in ("llm-hero", "cover"):
        # 与生成流程一致：模板「封面图」优先，卡内固定 hero_image 只作兜底
        img = (template.get("cover") or {}).get("image") or card.get("hero_image")
        if img:
            p = Path(img)
            if not p.is_absolute():
                p = paths.skill_dir() / p
            if p.is_file():
                card["hero_image"] = str(p.resolve())
    return card, template


def build_preview(product: str, card_idx: int, style: str = "llm",
                  edits: dict | None = None, sample_data: dict | None = None) -> dict:
    pipeline._ensure_imports()
    import render_llm

    card, template = _resolve_preview_card(product, card_idx, style, edits or {}, sample_data)

    meta = dict(template.get("meta") or {})
    if style:
        meta["style"] = style
    themes = json.loads((paths.skill_dir() / "assets" / "llm-themes.json").read_text(encoding="utf-8"))
    theme = themes.get(meta.get("theme")) or themes[next(iter(themes))]
    html = render_llm.build_card_html(meta, card, card_idx + 1, 1, theme)

    edit_keys = ("title", "subtitle", "eyebrow", "hook", "body", "headline",
                 "headline_label", "narrative", "pullquote")
    fields = {k: card.get(k) for k in edit_keys if k in card}
    return {"html": html, "card": fields, "card_idx": card_idx}
