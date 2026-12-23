#!/usr/bin/env python3
"""extract_proposal.py - 计划书 PDF -> 3 个 markdown 数据文件

策略：
  1. pypdfium2 提取纯文本 + pdfplumber 提取表格
  2. 首页信息：文本 + 表格（首页）
  3. 所有保单年：包含「所有保單年」关键字的页，只提取表格
  4. 不同投资回报：包含「不同投資回報下的說明」关键字的页，提取表格+标题

注意：仅适用于【原生带文字 PDF】且表格有边框线。扫描件请使用 OCR 流程。

支持 --detect-only: 只读首页检测产品类型, 立即输出 JSON 并退出 (<2s).
  用于前端上传 PDF 后立即决定出哪几张卡的覆盖输入框, 避免硬编码 11 张
  但实际只有 10 张 (PWL/joy) 或 11 张 (CI) 的错位问题.
"""

import argparse
import os
import re
import sys
import time

import pypdfium2 as pdfium
import pdfplumber


# ── 表格清理工具 ──────────────────────────────────────────────


def _clean_cell(cell):
    if cell is None:
        return ""
    return str(cell).replace("\n", " ").strip()


def _is_numeric(s):
    s = str(s).strip().replace(",", "")
    if not s:
        return False
    try:
        float(s)
        return True
    except ValueError:
        return False


def _is_data_row(row):
    for cell in row:
        if cell is None:
            continue
        for val in str(cell).split("\n"):
            if _is_numeric(val.strip()):
                return True
    return False


def _merge_header(header_rows, ncols):
    merged = []
    for j in range(ncols):
        parts = []
        for row in header_rows:
            val = _clean_cell(row[j] if j < len(row) else None)
            if val and val not in parts:
                parts.append(val)
        merged.append(" ".join(parts))
    return merged


def _expand_data_row(row, ncols):
    split_cells = []
    max_count = 1
    for j in range(ncols):
        raw = row[j] if j < len(row) else None
        if raw is None or str(raw).strip() == "":
            split_cells.append([""])
        else:
            vals = [v.strip() for v in str(raw).split("\n")]
            split_cells.append(vals)
            max_count = max(max_count, len(vals))
    result = []
    for i in range(max_count):
        new_row = []
        for j in range(ncols):
            vals = split_cells[j]
            new_row.append(vals[i] if i < len(vals) else (vals[-1] if vals else ""))
        result.append(new_row)
    return result


def _to_markdown(header, data_rows):
    ncols = len(header)
    if ncols == 0 or not data_rows:
        return ""
    all_rows = [header] + data_rows
    col_widths = [
        max(len(str(r[j]) if j < len(r) else "") for r in all_rows) for j in range(ncols)
    ]
    col_widths = [max(w, 3) for w in col_widths]

    def fmt(row):
        return "| " + " | ".join(
            str(row[j] if j < len(row) else "").ljust(col_widths[j]) for j in range(ncols)
        ) + " |"

    lines = [fmt(header)]
    lines.append("| " + " | ".join("-" * w for w in col_widths) + " |")
    for row in data_rows:
        lines.append(fmt(row))
    return "\n".join(lines)


def clean_table(table):
    if not table:
        return ""
    ncols = max(len(r) for r in table)
    header_rows = []
    data_rows = []
    for row in table:
        if _is_data_row(row):
            data_rows.append(row)
        else:
            header_rows.append(row)
    if not data_rows:
        return ""
    if header_rows:
        header = _merge_header(header_rows, ncols)
    else:
        header = [_clean_cell(c) for c in data_rows[0]]
        data_rows = data_rows[1:]
    if not data_rows:
        return ""
    expanded = []
    for row in data_rows:
        expanded.extend(_expand_data_row(row, ncols))
    return _to_markdown(header, expanded)


# ── pypdfium2 纯文本清理（首页信息用）──────────────────────────


def clean_text(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    result = []
    skip = False
    skip_kind = None

    for line in lines:
        s = line.strip()
        clean = re.sub(r"\s+", "", s)
        if not clean:
            continue

        if skip:
            # Terminate "important" skip on PWL markers OR the shared content
            # markers that appear in both PWL and 危疾加護保 (e.g. 受保人姓名,
            # 受保人資料, 基本計劃). Without these extra terminators the skip
            # would eat the entire first page of non-PWL proposals.
            if skip_kind == "important" and (
                "尚裕終身壽險" in clean
                or "建議書摘要" in clean
                or "受保人姓名" in clean
                or "受保人資料" in clean
                or "擬受保" in clean
                or "計劃摘要" in clean
                or "基本計劃" in clean
            ):
                skip = False
                skip_kind = None
                # re-process this line (it's real content, not boilerplate)
            elif skip_kind == "fee" and ("列印日期" in clean or "建議書編號" in clean):
                skip = False
                skip_kind = None
            else:
                continue

        if clean.startswith("保單編號："):
            skip = True
            skip_kind = "important"
            continue
        if clean.startswith("列印日期:"):
            skip = True
            skip_kind = "important"
            continue
        if clean.startswith("重要事項：") or clean.startswith("重要事項:"):
            skip = True
            skip_kind = "important"
            continue
        if clean.startswith("徵費"):
            skip = True
            skip_kind = "fee"
            continue
        if clean.startswith("徵費是應"):
            skip = True
            skip_kind = "fee"
            continue
        if clean.startswith("此建議書由列印日期"):
            continue
        if clean.startswith("建議書編號"):
            continue
        if clean.startswith("此建議書由"):
            continue
        if re.match(r"\d+/\d+$", clean):
            continue
        if clean == "SIS":
            continue

        result.append(s)
    return "\n".join(result)


# ── PRU (保誠 Prudential HK) 计划书适配 ──────────────────────
# PRU 的「銷售說明文件」版式与 YF/GF 不同:
#   - 摘要/受保人资料在第 3 页（不是第 1 页）
#   - 现金价值表在第 4 页，标题「退保價值之説明摘要」(説明 = U+8AAC)
#   - 情景表在第 6/7 页，标题「不同投資回報下的說明」
#   - pdfplumber 的 lines 策略会把 5 个保单年合成一格，且年度列丢失；
#     这里改用文字的 y 坐标重新聚合成行，列顺序与 GF parser 的
#     years.cash / scenario.cash 完全一致。
# 只在检测到 PRU 时启用，不改变其他保险公司的行为。

_PRU_YEARS_HEADER = [
    "保單年度終結", "繳付保費總額", "保證金額(A)",
    "累積歸原紅利(B)", "終期紅利(C)", "退保價值總額(A)+(B)+(C)",
]
_PRU_SCEN_CASH_HEADER = [
    "保單年度終結", "繳付保費總額", "保證金額(A)",
    "悲觀情景累積歸原紅利(B)", "悲觀情景終期紅利(C)", "悲觀情景退保價值總額(A)+(B)+(C)",
    "樂觀情景累積歸原紅利(D)", "樂觀情景終期紅利(E)", "樂觀情景退保價值總額(A)+(D)+(E)",
]
_PRU_SCEN_DEATH_HEADER = [
    "保單年度終結", "繳付保費總額", "最低身故賠償(A)", "保證現金價值(B)",
    "悲觀情景累積歸原紅利(C)", "悲觀情景終期紅利(D)", "悲觀情景身故賠償總額",
    "樂觀情景累積歸原紅利(E)", "樂觀情景終期紅利(F)", "樂觀情景身故賠償總額",
]

# CIM（誠保一生）的版式与 TRST 不同：
#   - 摘要表在 P2，一次包含「退保价值 + 身故/严重疾病保障」两组列
#   - 情景表在 P3（现金价值）与 P4（身故/严重疾病），各 7 列（无累积红利列）
_PRU_CIM_YEARS_HEADER = [
    "保單年度終結", "繳付保費總額", "保證金額(A)", "非保證特別紅利(B)",
    "退保價值總額(A)+(B)", "保證金額(C)+(D)", "非保證特別紅利(E)",
    "身故保障／嚴重疾病保障總額(C)+(D)+(E)",
]
_PRU_CIM_SCEN_CASH_HEADER = [
    "保單年度終結", "繳付保費總額", "保證金額(A)",
    "悲觀情景非保證特別紅利(B)", "悲觀情景退保價值總額(A)+(B)",
    "樂觀情景非保證特別紅利(C)", "樂觀情景退保價值總額(A)+(C)",
]
_PRU_CIM_SCEN_DEATH_HEADER = [
    "保單年度終結", "繳付保費總額", "保證金額(A)",
    "悲觀情景非保證特別紅利(B)", "悲觀情景身故／嚴重疾病保障總額(A)+(B)",
    "樂觀情景非保證特別紅利(C)", "樂觀情景身故／嚴重疾病保障總額(A)+(C)",
]


def _is_pru_cim(first_text):
    t = first_text or ""
    return "誠保一生" in t or "诚保一生" in t or "CIM3" in t or "CIM " in t



def _is_pru_proposal(first_text):
    """PRU 建议书的封面特征：保險計劃建議書 + 保誠/PRUDENTIAL。"""
    t = first_text or ""
    return (
        ("保險計劃建議書" in t or "保险计划建议书" in t)
        and ("保誠" in t or "保诚" in t or "PRUDENTIAL" in t.upper())
    )


def _words_to_rows(page, y_tol=4):
    """把一页 pdfplumber words 按 top 坐标聚成视觉行（每行内按 x 排序）。"""
    words = page.extract_words(use_text_flow=False, keep_blank_chars=False)
    words.sort(key=lambda w: (w["top"], w["x0"]))
    rows = []
    for w in words:
        if rows and abs(rows[-1]["top"] - w["top"]) <= y_tol:
            rows[-1]["words"].append(w)
        else:
            rows.append({"top": w["top"], "words": [w]})
    for r in rows:
        r["words"].sort(key=lambda w: w["x0"])
    return rows


def _pru_year_and_values(row):
    """从一行 words 中取 (保单年度, 后续数值列表)；非数据行返回 (None, None)。"""
    words = row["words"]
    toks = [w["text"] for w in words]
    if not toks:
        return None, None
    if re.fullmatch(r"\d+", toks[0]) and words[0]["x0"] < 110:
        return toks[0], toks[1:]
    if toks[0] == "@ANB" and len(toks) >= 2:
        return "@ANB " + toks[1], toks[2:]
    return None, None


def _pru_rows_to_data(rows, ncols):
    data = []
    for row in rows:
        year, vals = _pru_year_and_values(row)
        if year is None:
            continue
        vals = [v for v in (vals or []) if re.search(r"\d", v)]
        if len(vals) < max(3, ncols - 2):
            continue
        out = [year] + vals[: ncols - 1]
        out += [""] * (ncols - len(out))
        data.append(out[:ncols])
    return data


def _pru_find_pages(pdf_path, include, exclude=None, kind_of=None):
    exclude = exclude or []
    doc = pdfium.PdfDocument(pdf_path)
    found = []
    for i in range(len(doc)):
        page = doc[i]
        text_page = page.get_textpage()
        text = text_page.get_text_range()
        text_page.close()
        page.close()
        clean = re.sub(r"\s+", "", text)
        if all(k in clean for k in include) and not any(k in clean for k in exclude):
            found.append((i + 1, text, kind_of(clean) if kind_of else ""))
    doc.close()
    return found


def extract_pru_years(pdf_path, out_path):
    """PRU 第 4 页「退保價值之説明摘要」→ 6 列现金价值表。"""
    pages = _pru_find_pages(
        pdf_path, ["退保價值之説明摘要"], exclude=["不同投資回報"]
    )
    if not pages:
        return False
    page_no = pages[0][0]
    with pdfplumber.open(pdf_path) as pdf:
        rows = _words_to_rows(pdf.pages[page_no - 1])
    data = _pru_rows_to_data(rows, len(_PRU_YEARS_HEADER))
    md = _to_markdown(_PRU_YEARS_HEADER, data)
    if not md:
        return False
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(
            f"<!-- Page {page_no} -->\n\n"
            f"## 退保價值之説明摘要（現時假設基礎）\n\n{md}"
        )
    return True


def _cim_sum_amount(a, b):
    def _n(v):
        try:
            return float(str(v).replace(",", "").strip() or 0)
        except (TypeError, ValueError):
            return 0.0

    total = _n(a) + _n(b)
    return f"{total:,.0f}" if total == int(total) else f"{total:,.2f}"


def extract_pru_cim_years(pdf_path, out_path):
    """CIM P2「基本計劃 – 説明摘要」→ 8 列（现金 + 身故/危疾）表。"""
    pages = _pru_find_pages(
        pdf_path, ["説明摘要", "繳付保費總額", "退保價值"], exclude=["不同投資回報"]
    )
    if not pages:
        return False
    page_no = pages[0][0]
    with pdfplumber.open(pdf_path) as pdf:
        rows = _words_to_rows(pdf.pages[page_no - 1])
    raw = _pru_rows_to_data(rows, 9)
    data = []
    for r in raw:
        # 0 year, 1 premiums, 2 guaranteed cash, 3 bonus cash, 4 cash total,
        # 5 guaranteed CI/death(C), 6 upgrade(D), 7 bonus(E), 8 CI/death total
        if len(r) < 9:
            continue
        data.append([
            r[0], r[1], r[2], r[3], r[4],
            _cim_sum_amount(r[5], r[6]), r[7], r[8],
        ])
    md = _to_markdown(_PRU_CIM_YEARS_HEADER, data)
    if not md:
        return False
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(
            f"<!-- Page {page_no} -->\n\n"
            f"## 基本計劃 – 説明摘要（現時假設基礎）\n\n{md}"
        )
    return True


def extract_pru_cim_scenario(pdf_path, out_path):
    """CIM P3/P4「不同投資回報下的說明」→ 7 列现金 / 身故情景表。"""
    def _kind(clean):
        head = clean.split("不同投資回報下的說明")[0][-60:]
        return "death" if ("身故保障" in head or "身故賠償" in head) else "cash"

    pages = _pru_find_pages(
        pdf_path, ["不同投資回報下的說明"], kind_of=_kind
    )
    if not pages:
        return False
    parts = []
    with pdfplumber.open(pdf_path) as pdf:
        for page_no, _text, kind in pages:
            header = _PRU_CIM_SCEN_DEATH_HEADER if kind == "death" else _PRU_CIM_SCEN_CASH_HEADER
            rows = _words_to_rows(pdf.pages[page_no - 1])
            data = _pru_rows_to_data(rows, len(header))
            md = _to_markdown(header, data)
            if not md:
                continue
            label = "身故保障／嚴重疾病保障" if kind == "death" else "退保價值"
            parts.append(
                f"<!-- Page {page_no} -->\n\n"
                f"## {label} · 不同投資回報下的說明\n\n{md}"
            )
    if not parts:
        return False
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n\n---\n\n".join(parts))
    return True


def _pru_scenario_kind(clean):
    head = clean.split("不同投資回報下的說明")[0][-40:]
    return "death" if "身故賠償" in head else "cash"


def extract_pru_scenario(pdf_path, out_path):
    """PRU 第 6/7 页「不同投資回報下的說明」→ 9/10 列情景表。"""
    pages = _pru_find_pages(
        pdf_path, ["不同投資回報下的說明"], kind_of=_pru_scenario_kind
    )
    if not pages:
        return False
    parts = []
    with pdfplumber.open(pdf_path) as pdf:
        for page_no, _text, kind in pages:
            header = _PRU_SCEN_DEATH_HEADER if kind == "death" else _PRU_SCEN_CASH_HEADER
            rows = _words_to_rows(pdf.pages[page_no - 1])
            data = _pru_rows_to_data(rows, len(header))
            md = _to_markdown(header, data)
            if not md:
                continue
            label = "身故賠償" if kind == "death" else "退保價值"
            parts.append(
                f"<!-- Page {page_no} -->\n\n"
                f"## {label} · 不同投資回報下的說明\n\n{md}"
            )
    if not parts:
        return False
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n\n---\n\n".join(parts))
    return True


# ── 各模块提取 ────────────────────────────────────────────────


def extract_first_page(pdf_path, out_path, page_numbers=None):
    """首页信息：pdfplumber 表格 + pypdfium2 文本（去表格重复）。

    page_numbers: 1-based 页码列表，默认 [1]。PRU 的建议书摘要/受保人
    资料在第 3 页，调用方传 [1, 3]，这样 parser 才能拿到姓名/年龄/保费。
    """
    page_numbers = page_numbers or [1]
    tables_md = []
    table_cell_texts = set()
    with pdfplumber.open(pdf_path) as pdf:
        for page_no in page_numbers:
            if page_no < 1 or page_no > len(pdf.pages):
                continue
            page = pdf.pages[page_no - 1]
            raw_tables = page.extract_tables()
            for raw in raw_tables:
                md = clean_table(raw)
                if md:
                    tables_md.append(md)
                    for row in raw:
                        for cell in row:
                            if cell:
                                for val in str(cell).split("\n"):
                                    v = re.sub(r"\s+", "", val.strip())
                                    if v:
                                        table_cell_texts.add(v)

    doc = pdfium.PdfDocument(pdf_path)
    raw_texts = []
    for page_no in page_numbers:
        if page_no < 1 or page_no > len(doc):
            continue
        page = doc[page_no - 1]
        text_page = page.get_textpage()
        raw_texts.append(text_page.get_text_range())
        text_page.close()
        page.close()
    doc.close()
    raw_text = "\n".join(raw_texts)

    if len(raw_text.strip()) < 10:
        return False

    # 单页（YF 等）去掉与表格重复的文本行；多页（PRU）保留文本，
    # 避免把摘要页的标签/数值一并删掉。
    if table_cell_texts and len(page_numbers) == 1:
        lines = raw_text.split("\n")
        deduped = []
        for line in lines:
            s = line.strip()
            if not s:
                deduped.append(line)
                continue
            clean_line = re.sub(r"\s+", "", s)
            if clean_line in table_cell_texts:
                continue
            deduped.append(line)
        raw_text = "\n".join(deduped)

    cleaned = clean_text(raw_text)
    parts = [cleaned] if cleaned.strip() else []
    parts.extend(tables_md)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(parts))
    return True


def find_target_pages(pdf_path, keywords, exclude_keywords=None):
    """Find pages whose cleaned text contains ALL `keywords` and NONE of
    `exclude_keywords`. Used to scope the years table: 危疾加護保's main
    "說明摘要（現時假設基礎）" page must be picked up while the rider
    "推廣優惠額外保障" pages (which also contain "說明摘要") are excluded.
    """
    exclude_keywords = exclude_keywords or []
    doc = pdfium.PdfDocument(pdf_path)
    total_pages = len(doc)
    target_pages = []
    page_titles = {}
    first_text = ""
    for i in range(total_pages):
        page = doc[i]
        text_page = page.get_textpage()
        text = text_page.get_text_range()
        text_page.close()
        page.close()
        if i == 0:
            first_text = text.strip()
        clean = re.sub(r"\s+", "", text)
        if all(k in clean for k in keywords) and not any(
            k in clean for k in exclude_keywords
        ):
            target_pages.append(i + 1)
            page_titles[i + 1] = _extract_title(text, keywords)
    doc.close()
    return target_pages, total_pages, first_text, page_titles


def _extract_title(text, keywords):
    if not text:
        return ""
    lines = text.split("\n")
    candidates = []
    for line in lines:
        s = line.strip()
        if not s:
            continue
        clean = re.sub(r"\s+", "", s)
        if all(k in clean for k in keywords):
            candidates.append(s)
    if not candidates:
        return ""
    for s in candidates:
        if s.endswith(keywords[0]):
            return s
    return min(candidates, key=len)


def extract_pages_tables(pdf_path, keywords, out_path, with_titles=False, exclude_keywords=None):
    target_pages, total_pages, first_text, page_titles = find_target_pages(
        pdf_path, keywords, exclude_keywords=exclude_keywords
    )
    if total_pages > 0 and len(first_text) < 10:
        return False

    parts = []
    table_count = 0
    with pdfplumber.open(pdf_path) as pdf:
        for page_no in sorted(target_pages):
            page = pdf.pages[page_no - 1]
            tables = page.extract_tables()
            page.close()
            page_md = []
            for table in tables:
                md = clean_table(table)
                if md:
                    table_count += 1
                    page_md.append(md)
            if page_md:
                block = f"<!-- Page {page_no} / {total_pages} -->\n\n"
                if with_titles:
                    title = page_titles.get(page_no, "")
                    if title:
                        block += f"## {title}\n\n"
                block += "\n\n".join(page_md)
                parts.append(block)

    if not parts:
        return False
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n\n---\n\n".join(parts))
    return True


def detect_product(first_text):
    """Identify the product family from page-1 text so we can pick the right
    extraction keywords.

    数据驱动：委托给 product_registry（遍历所有 products/<id>/parser.json 的
    signature.keywords），这样新产品只要添加 parser.json 即可被识别，无需改代码。
    返回 product id（'unknown' 表示未匹配）。
    """
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent))
    try:
        import product_registry
        product, _plan = product_registry.detect_product(first_text or "")
        return product
    except Exception as exc:
        print(f"[detect] product_registry fallback failed: {exc}", file=_sys.stderr)
        return "unknown"


def main():
    parser = argparse.ArgumentParser(description="计划书 PDF -> 3 个 markdown 数据文件")
    parser.add_argument("pdf", type=str, help="计划书 PDF 路径")
    parser.add_argument("--output-dir", type=str, default="output", help="输出目录")
    parser.add_argument("--detect-only", action="store_true",
                        help="只检测产品类型, 立即输出 JSON {product, plan_name, ...} 并退出 (用于前端快速决定卡数)")
    args = parser.parse_args()

    if not os.path.isfile(args.pdf):
        print(f"PDF not found: {args.pdf}")
        sys.exit(1)

    # ── 快速检测模式: 只读首页, 输出 JSON, 退出 (<2s) ─────────
    if args.detect_only:
        import json
        try:
            doc = pdfium.PdfDocument(args.pdf)
            total_pages = len(doc)
            first_text = doc[0].get_textpage().get_text_range() if total_pages > 0 else ""
            # PRU 建议书封面只写「保險計劃建議書」，计划名/产品代号在摘要页
            # （第 3 页）。检测到 PRU 封面时多读几页，避免误判为 unknown。
            probe_text = first_text
            if _is_pru_proposal(first_text) and total_pages > 1:
                extras = []
                for i in range(1, min(total_pages, 5)):
                    tp = doc[i].get_textpage()
                    extras.append(tp.get_text_range())
                    tp.close()
                probe_text = first_text + "\n" + "\n".join(extras)
            doc.close()
        except Exception as exc:
            print(f"[detect-only] PDF read failed: {exc}", file=sys.stderr)
            sys.exit(2)
        product = detect_product(probe_text)
        # 尝试提取 plan_name (用于 UI 展示) —— 数据驱动：product_registry 会
        # 返回含 signature 关键字的首行作为 plan_name。
        plan_name = ""
        import sys as _sys
        from pathlib import Path as _Path
        _sys.path.insert(0, str(_Path(__file__).resolve().parent))
        try:
            import product_registry
            _product, _plan = product_registry.detect_product(probe_text)
            if _product == product:
                plan_name = _plan
        except Exception:
            pass
        if not plan_name:
            for line in probe_text.splitlines():
                line = line.strip()
                # 通用兜底：取第一条含「計劃 / 计划 / Plan」的行
                if any(k in line for k in ("計劃", "计划", "Plan")):
                    plan_name = line
                    break
        out = {
            "product": product,
            "plan_name": plan_name,
            "first_page_chars": len(first_text),
        }
        # 关键: 必须用 sys.stdout.write 而不是 print, 避免混入任何调试输出
        sys.stdout.write(json.dumps(out, ensure_ascii=False))
        sys.exit(0)

    os.makedirs(args.output_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(args.pdf))[0]

    # Peek at page 1 to pick product-specific keywords for the years table.
    # PWL: "所有保單年".  CI & 尚悅人生 (joy): prefer the 附加說明文件 (rider)
    # years table — it includes the 推廣優惠額外人壽保障 rider death benefit
    # that the main-plan 利益說明文件 page omits (e.g. year 1 death = 225,000
    # vs 150,000 on the main page). If the proposal has no rider, fall back to
    # the main-plan 說明摘要 (現時假設基礎) page.
    doc = pdfium.PdfDocument(args.pdf)
    first_text = doc[0].get_textpage().get_text_range() if len(doc) > 0 else ""
    doc.close()
    product = detect_product(first_text)
    is_pru = _is_pru_proposal(first_text)
    is_pru_cim = is_pru and _is_pru_cim(first_text)
    if is_pru_cim:
        print("[detect] product=pru-cim (PRU CIM adapter)")
    elif is_pru:
        print("[detect] product=pru (PRU adapter)")
    else:
        print(f"[detect] product={product}")

    years_path = os.path.join(args.output_dir, f"{base}-所有保单年.md")
    if is_pru_cim:
        years_ok = extract_pru_cim_years(args.pdf, years_path)
    elif is_pru:
        years_ok = extract_pru_years(args.pdf, years_path)
    elif product.startswith("ci") or product == "joy":
        years_ok = extract_pages_tables(args.pdf, ["附加說明文件", "現時假設基礎"], years_path)
        if not years_ok:
            years_ok = extract_pages_tables(
                args.pdf, ["說明摘要", "現時假設基礎"], years_path, exclude_keywords=["推廣優惠"]
            )
    else:
        # 其余产品（含 AIA/GF）的年份表关键字由 parser.json 的
        # tables.years.page_hints / fallback_hints 驱动，新增或改版产品
        # 只需改配置，避免像 GF 改版后仍硬编码「所有保單年」而漏抓。
        import sys as _sys
        from pathlib import Path as _Path
        _sys.path.insert(0, str(_Path(__file__).resolve().parent))
        try:
            import product_registry
            years_cfg = product_registry.load_parser(product).get("tables", {}).get("years", {})
        except Exception:
            years_cfg = {}
        hints = years_cfg.get("page_hints") or ["所有保單年"]
        fallback_hints = years_cfg.get("fallback_hints") or []
        years_ok = False
        for keywords in (hints, fallback_hints):
            if not keywords:
                continue
            years_ok = extract_pages_tables(args.pdf, keywords, years_path)
            if years_ok:
                break

    scenario_path = os.path.join(args.output_dir, f"{base}-不同投资回报.md")
    parser_cfg = {}
    if not (is_pru or is_pru_cim):
        try:
            import sys as _sys
            from pathlib import Path as _Path
            _sys.path.insert(0, str(_Path(__file__).resolve().parent))
            import product_registry
            parser_cfg = product_registry.load_parser(product)
        except Exception:
            parser_cfg = {}
    first_pages = None
    if is_pru_cim:
        first_pages = [1]
    elif is_pru:
        first_pages = [1, 3]
    else:
        first_pages = (parser_cfg.get("first_page") or {}).get("pages")
    scen_cfg = (parser_cfg.get("tables") or {}).get("scenario") or {}
    results = {
        "首页信息": extract_first_page(
            args.pdf,
            os.path.join(args.output_dir, f"{base}-首页信息.md"),
            page_numbers=first_pages,
        ),
        "所有保单年": years_ok,
        "不同投资回报": (
            extract_pru_cim_scenario(args.pdf, scenario_path)
            if is_pru_cim
            else (
                extract_pru_scenario(args.pdf, scenario_path)
                if is_pru
                else extract_pages_tables(
                    args.pdf,
                    scen_cfg.get("page_hints") or ["不同投資回報下的說明"],
                    scenario_path,
                    with_titles=True,
                    exclude_keywords=scen_cfg.get("exclude_keywords"),
                )
            )
        ),
    }

    print("=" * 50)
    for name, ok in results.items():
        status = "OK " if ok else "FAIL"
        print(f"  [{status}] {name}: {os.path.join(args.output_dir, base + '-' + name + '.md')}")
    print("=" * 50)

    # ── 友好错误提示: 缺关键表格很可能是上传了产品介绍/合同条款/产品手册, ──
    # 而非真正的「计划书」(带保单年度演示 + 投资回报情景). 计划书才包含
    # 「所有保单年」和「不同投资回报下的说明」这两张关键表, 产品介绍/合同
    # 条款等不包含. 把诊断写到 stderr 并 exit 2, 让上游 pipeline 包成更
    # 清晰的错误 (用户看到「请上传计划书, 不是产品介绍」而不是生硬的
    # 「缺少数据文件: years, scenario」).
    missing_sections = [name for name, ok in results.items() if not ok]
    if missing_sections:
        hint = (
            f"\n[extract_proposal] 警告: PDF 中没有提取到以下关键表格: {missing_sections}\n"
            f"  本系统只处理「计划书」(policy illustration), 通常文件名包含「计划书」\n"
            f"  且正文包含保单年度演示表 + 不同投资回报情境表.\n"
            f"  如果你上传的是「产品介绍」「产品手册」「合同条款」「单张宣传页」等\n"
            f"  营销/法律文件, 它们不含演示数据, 无法生成保单摘要卡片.\n"
            f"  请从保险公司的顾问系统重新下载带数据表的「计划书」PDF 后再上传.\n"
        )
        print(hint, file=sys.stderr)
        # exit 2 → 上游 pipeline 会把 stderr 拼进 PipelineError 抛给前端
        sys.exit(2)


if __name__ == "__main__":
    main()
