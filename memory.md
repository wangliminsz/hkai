# memory.md · AI 文件分析（docai）多图改造

> 记录本次需求讨论的结论与实施计划，供后续继续开发时快速恢复上下文。
> 状态：**Phase A 已实现（后端 + 桌面 + 移动），待跑迁移与端到端测试。**
>
> 相关（2026-12-02）：「AI 文件分析」权限已改为**所有渠道成员（经理/主管/员工）统一开放**；
> 项目根 `MEMORY.md` 的 **§22 渠道级覆盖方案已废弃，不要再实施**（实际实现见 `MEMORY.md §29`）。

## 背景 / 痛点

- 现有「AI 文件分析」一次只能上传 1 个 PDF 或 1 张图片。
- 主要痛点：经常一次收到很多张图片，用户得先**手工拼成 1 张图**再分析；PDF 单文件没问题。
- 手工拼图的坏处：`extract_image_markdown` 会把图缩到最长边 1568px，拼图后每张分到的像素更少，文字/表格更容易糊。

## 核心思路（方案 1 图片版 / Phase A）

不合并图片，改为**逐张转文字再拼接**：

```
上传 N 张图 → 后端逐张 extract_image_markdown
            → 加「## 第 k/N 张图片（文件名）」标记拼接
            → 一次 qveris_run
            → 一份 HTML/PDF 报告 → 一封邮件
```

分析核心 `qveris_run` 不动，改动集中在「上传 → 解析」段。

## 已确认决策

1. **范围**：只做「多张图片」；PDF 维持单文件；**不支持** PDF+图片混传（混传以后再说）。
2. **顺序**：按**用户选择顺序**拼接（暂不做拖拽排序 UI）。
3. **原图附件**：多图时邮件里**打包成 zip**。
4. **上限**：最多 **9 张**图片；总大小 **100MB**；单文件仍 30MB。

## 改动清单

### 后端 `backend/dvadmin/docai/`

- [x] `models.py`：`DocAiJob` 新增 `files = JSONField(default=list)` 存 `[{name, path}]`；`filename` 多图时用摘要（如 `3 张图片`）；`file_path` 保留兼容。
- [x] 新 migration（`0004_docaijob_files.py`）。
- [x] `services.py`：
  - 新增常量 `MAX_IMAGES = 9`、`MAX_TOTAL_BYTES = 100MB`。
  - 新增 `job_files(job)`：优先读 `files`，兼容旧单文件 `file_path`。
  - 新增 `zip_files(files)`：把多张原图打成 zip 字节流（同名去重）。
- [x] `views.py: analyze`：
  - `request.FILES.get("file")` → `getlist("file")`。
  - 校验：非空、单文件 30MB、总大小 100MB、类型；全图片→`kind=image`；单 PDF→`kind=pdf`；混传/多 PDF→报错。
  - 多图存 `files` 列表；历史 `filename` 用 `N 张图片`。
- [x] `views.py: _serialize`：加 `file_count`（可选）。
- [x] `views.py: original_file`：多图→返回 zip（单文件保持原逻辑）。
- [x] `tasks.py: run_docai`（核心）：
  - 图片分支循环逐张 `extract_image_markdown` + 页码标记拼接。
  - `step` 实时更新「正在识别第 k/N 张…」。
  - 单张失败：重试→仍失败则该张留占位、继续；全失败才判失败。
  - 拼接后按 `MAX_TEXT_CHARS=60000` 截断。
  - 邮件原图：单图附原图；多图附 zip。
- [x] `services.render_report_html`：基本不用大改；标题/徽章用 `N 张图片` 摘要，正文带页码标记。

### 前端桌面 `web/src/views/system/docai/`

- [x] `api.ts`：`analyzeDoc` 改为接收 `File | File[]`，循环 `form.append('file', f)`。
- [x] `index.vue`：`el-upload` 去 `:limit="1"` 加 `multiple`；`files` 存数组；提交 `disabled` 用 `!files.length`；提交前校验（≤9 张 / 总 100MB / 不混传）；提示文案更新；`current.filename` 多图显示 `N 张图片`。

### 前端移动 `web_mobile/src/views/DocAi.vue` + `api/docai.ts`

- [x] `api/docai.ts`：同 web。
- [x] `DocAi.vue`：`<input multiple>`；`files` 数组（可追加/移除）；列表 UI；提交前校验；提示文案更新。
- [x] 两套前端 `kindLabel` 无需改。

## 建议落地节奏

- **Phase A（本次）**：多图选择 + 按选择顺序逐张转写 + 页码标记拼接 + 一次分析 + 合并报告/PDF/邮件 + 原图 zip。
- Phase B（以后）：缩略图拖拽排序、逐张实时进度、并行转写提速、原始图 zip 下载。

## 备注 / 风险

- `send_report_email` 的 `_MAX_ORIGINAL_ATTACH = 20MB`（services.py）：zip 超 20MB 会被跳过附件，属邮件服务限制，可接受。
- 顺序按选择顺序，手机相册多选顺序未必等于页序；如后续需要正确页序，再上 Phase B 的排序 UI。
- 两套前端都要改（桌面 + 移动）。
