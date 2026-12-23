# MEMORY — hkins project

> Session log + project guide. Read this first to understand the project state.
> Last updated: 2026-12-09 (see §36 = 超管「渠道 AI Key」总览 + 代配临时 Key；§11.8 = PRU 主题/封面布局 L1/L2 已做 + L3 TODO；§11.9 = PRU/TRST 建议书提取 + trst 产品已端到端验证；§11.10 = 该改动的服务器部署步骤；§11.11 = AI 草稿 JSON 报错/超时修复；§11.12 = AI 草稿沿用参考样式+删草稿；§11.13 = PRU ANB 年龄 + 一笔过缴费 IRR 修正；§35 = 登录过期/401 刷屏治理 + refresh 续期 + 复用指南；§34 = 超管「飞书群列表」跨渠道启停；§33 = DocAI 用户自定义 Prompt + memory 文件规范；§32 = 渠道计划书生成开关；§30 = 计划书渠道自有账号[简化版]；§29 = DocAI 渠道全开放；§28 = proposal 进度；§22 = DocAI 渠道权限设计[已废弃]；§21 = 计划书渠道账号[已按简化版实现，见 §30]；§20 = session summary；§9–§19 = full detail)
>
> **⚠️ Memory files — use `MEMORY.md` ONLY.** Do NOT read or write
> `memory.md` (lowercase) or `MEMORY_1.md`. All project memory lives in this file.

---

## 1. What this project is

`hkins` is a **Django + Vue3 admin** project for **"channels"** (a channel = a
tenant/company, i.e. a customer account). It was created by **copying the template
at `vue_django/django-vue3-admin`** and then modifying it.

**Terminology (2026-10-15)**: all *user-facing* text now says **渠道 / Channel**
(renamed from 租户 / Tenant). This was a display-text-only change: frontend
i18n values + hardcoded strings (`web/src`, incl. `租戶`→`渠道`), and the backend
Chinese catalog `locale/zh_Hans/.../django.po` (msgstr 租户→渠道, recompiled `.mo`).
Internal code intentionally still uses `Tenant` / `tenant*` identifiers, DB tables,
API paths and model `verbose_name`s — do NOT rename those without a planned migration.

Key requirements from the user:
- **Reuse the template's login system** (JWT login) as-is.
- **Remove the Omise payment** part entirely.
- Channels **do not pay**; they **register → verify email → wait for admin approval**
  ("verify in backend" = superadmin manually approves).
- **Database = PostgreSQL**.

The whole template (`property` SaaS + LINE notify) was copied; those apps are still
present and NOT yet removed (see §7 Next steps).

---

## 2. Architecture (as inherited from the template)

- Backend: Django 4.2 + DRF + simplejwt + channels + celery (`dvadmin3-celery`).
  - `backend/application/` → settings, urls, asgi, wsgi, celery, sse.
  - `backend/conf/env.py` → main runtime config (DB, redis, secrets, SMTP…).
    `conf/env_server.py` is a server variant; `conf/env.example.py` is the sample.
  - `backend/dvadmin/system/` → Users, Role, Dept, Menu, login, config, logs.
  - `backend/dvadmin/tenant/` → **Tenant (=channel)** + signup + provisioning + org chart.
  - `backend/dvadmin/property/` → property SaaS (from template, still present).
  - `backend/dvadmin/notify/` → LINE bot + message (from template, still present).
- Frontend: Vue 3 + Vite + Element Plus + fast-crud.
  - `web/src/views/system/login/` → login UI.
  - `web/src/views/signup/` → self-signup UI.
  - `web/src/views/admin/` → superadmin console (dashboard / channels / tenant / …).
  - `web/src/router/route.ts` + `web/src/router/index.ts` → routes + guards.
  - `web/src/i18n/` → i18n auto-loaded by filename from `i18n/**/*.ts`
    (`en.ts`, `zh-cn.ts`, `zh-tw.ts`, `th.ts`).

### Login flow (reused, unchanged)
`web/src/views/system/login/` → `POST /api/login/` (`LoginView`/`LoginSerializer`
in `dvadmin/system/views/login.py`). Features: multi-identifier login
(username/email/mobile), SVG captcha, Redis rate-limit, per-account lockout
(`login_error_count`/`login_locked_until`), email-not-verified gating, JWT.

### Signup → approval flow (NEW, this session)
1. `POST /api/tenant/signup/send/` (`SendSignupView`): validate → create **inactive**
   user (`user_type=1`) → email a 24h one-time token (`SignupToken`).
2. `POST /api/tenant/signup/verify/` (`VerifySignupView`): set `is_active=True`.
   User now = **pending channel** (has account, no tenant).
3. Superadmin console → **Channel Review** page (`/admin/channels`) →
   the row shows a **Status** badge. If the user never clicked the email link it
   reads "Email unverified" and offers **Verify email**
   (`POST /api/tenant/tenant/verify/` → sets `is_active=True` + marks token used),
   an admin shortcut for step 2. Then **Approve**
   (`POST /api/tenant/tenant/approve/` → `activate_signup_user()` creates the
   `Tenant` + binds the user as `tenant_manager` + roles/menus + feishu notice);
   Approve also auto-verifies if still unverified.
   Reject: `POST /api/tenant/tenant/reject/` → deactivate the user.
4. List pending: `GET /api/tenant/tenant/pending/` (now includes unverified rows
   via the `email_verified` field; excludes previously-rejected/deactivated).

---

## 3. Changes made in the earlier session (Omise/payment removal)

### Backend
- **ADDED `backend/dvadmin/tenant/provisioning.py`** — payment-free provisioning:
  `activate_signup_user()` (moved out of `payment.py`), `_gen_tenant_code()`,
  `send_tenant_created_notice()`, `_on_tenant_created()`, `FEISHU_WEBHOOK_URL`,
  `DEFAULT_TENANT_DAYS = 365`.
- **DELETED `backend/dvadmin/tenant/payment.py`** (all Omise/PromptPay logic/webhook).
- **DELETED `TenantPayment` model** from `tenant/models.py`.
- **DELETED migrations** `tenant/0008_tenantpayment.py` and
  `0009_tenantpayment_purpose_signup_user.py`; re-pointed
  `0010_referral_code.py` dependency to `0007_...`. (Safe: nothing else depended on
  0008/0009; `notify`/`property`/`system` depend on tenant `0010`, which is kept.)
- **DELETED** `tenant/management/commands/init_payment_menu.py`.
- `tenant/urls.py`: removed all `payment/*` + `signup/payment` + `signup/activate_free`
  routes; kept `signup/send`, `signup/verify`.
- `tenant/signup.py`: removed `signup_requires_payment()` and `ActivateFreeView`;
  removed `IsAuthenticated` import; updated email/verify texts to "wait for admin review".
- `tenant/views.py`: added `TenantViewSet` actions `pending` / `approve` / `reject`
  (superadmin-only, `SuperuserPermission`); removed `TenantPayment` usage in `destroy()`.
- `tenant/dashboard.py`: removed payment rows from the env-config view.
- `tenant/org_chart.py`: removed `/payment` from `MENU_BASE_PATHS`.
- `system/views/user.py`: removed `signup_settings` + `signup_settings/save` endpoints.
- `conf/env.py` + `conf/env_server.py`: **removed** all `OMISE_*` / `PAYMENT_*`;
  set `DATABASE_NAME = 'hkins'`.

### Frontend
- **DELETED** `web/src/views/system/payment/` and `web/src/i18n/pages/payment/`.
- **DELETED** `web/src/views/signup/activate.vue` (the payment/QR page).
- **ADDED** `web/src/views/signup/pending.vue` = "awaiting approval" screen
  (replaces `/signup/pay`; route is now `/signup/pending`, name `signupPending`).
- `web/src/views/signup/api.ts`: kept only `SendSignup`, `VerifySignup`.
- `web/src/views/signup/verify.vue`: button now goes to `/login`; no payment.
- **ADDED** admin Channel Review page:
  `web/src/views/admin/channels/index.vue` + `api.ts`
  (route `/admin/channels`, name `adminChannels`; console menu item added in
  `web/src/layout/console/index.vue`).
- `web/src/router/route.ts`: `/signup/pay` → `/signup/pending`; added `/admin/channels`.
- `web/src/router/index.ts`: guard redirects users without `tenant_id` to
  `/signup/pending` (was `/signup/pay`).
- `web/src/views/admin/superadmin/index.vue` + `api.ts`: removed the
  "自助注册模式 / require_payment" card + its API calls.
- i18n: removed `signupPay` key → added `signupPending` + `adminChannels`
  (`i18n/lang/*.ts`), added `consoleLayout.menu.channels`
  (`i18n/pages/consoleLayout/*.ts`), added `i18n/pages/channels/{en,zh-cn}.ts`,
  updated `i18n/pages/signup/{en,zh-cn}.ts` (verifySubtitle + pending* keys).

### Verification done
- `python -m py_compile` passed on all changed backend files.
- NOT run yet: `manage.py check` / `migrate`, `vite build` (deps not installed).

---

## 4. Config / connection summary

| Item | Value | Where |
| --- | --- | --- |
| DB engine | PostgreSQL | `conf/env.py` `DATABASE_ENGINE` |
| DB name | `hkins` | `conf/env.py` `DATABASE_NAME` |
| DB host:port | `127.0.0.1:5433` | `conf/env.py` |
| DB user/pass | `postgres` / `DVADMIN3` | `conf/env.py` |
| Redis | `redis://:DVADMIN3@127.0.0.1:6379` | `conf/env.py` `REDIS_URL` |
| Table prefix | `dvadmin_` (unchanged) | `conf/env.py` `TABLE_PREFIX` |
| Frontend port | `8080` | `web/.env.development` `VITE_PORT` |
| Frontend → backend | `http://127.0.0.1:8000` | `web/.env.development` `VITE_API_URL` |
| Backend port | `8000` | run manually |
| SMTP / COS / translator keys | still in `conf/env.py` | ⚠️ secrets committed |

⚠️ **Secrets still committed in `conf/env.py`** (SMTP password, Tencent COS keys,
DeepL/Google/Baidu keys, LINE proxy). Rotate + move to env vars before shipping.

---

## 5. How to run

### Linux (this sandbox — verified 2026-10-15)

**Prereqs**: Python 3.12 (`python3.12-venv`), Node 22 + npm, Docker.
Venv lives at `hkins/venv` (Python 3.12.3). Postgres/Redis run in Docker
(`dvadmin-pg` → host `:5433`, `dvadmin-redis` → host `:6379`).

```bash
# 1) infra (must be running before the backend)
docker start dvadmin-pg dvadmin-redis
# Redis is created with NO password; align it with conf/env.py (runtime only — lost on container recreate):
docker exec dvadmin-redis redis-cli CONFIG SET requirepass DVADMIN3
# one-time: create the DB
PGPASSWORD=DVADMIN3 psql -h 127.0.0.1 -p 5433 -U postgres -c "CREATE DATABASE hkins OWNER postgres;"

# 2) backend (venv already created)
cd backend
../venv/bin/pip install -r req_nodb.txt psycopg2-binary   # see deps note below
../venv/bin/python manage.py migrate
../venv/bin/python manage.py init -y                      # seed data + superadmin/admin/test
../venv/bin/python manage.py init_tenant_menu             # tenant (channel) admin menus
# ⚠️ REQUIRED: seed the channel-workspace Menu rows, else channel users see 404 on every
# page except /home (the frontend hardcodes only /home). Then grant to the tenant roles:
../venv/bin/python manage.py init_property_menu
../venv/bin/python manage.py init_notify_menu
../venv/bin/python manage.py init_changelog_menu
../venv/bin/python manage.py init_broadcast_menu
../venv/bin/python manage.py init_workspace_menu          # /calendar /org /personal
../venv/bin/python manage.py init_tenant_roles             # grant menus+buttons to tenant roles
../venv/bin/python manage.py runserver 0.0.0.0:8000       # ASGI (channels installed)

# 3) frontend
cd web
npm install --legacy-peer-deps      # plain `npm install` fails: eslint peer conflict
npm run dev                         # http://127.0.0.1:8080 → backend :8000
```

**Login**: `superadmin / admin123456`. Captcha is **on** (`dvadmin_system_config`
`captcha_state=true`) — the login page renders it. Note the login serializer
hashes `md5(plaintext)` before Django's check (stored hash = Django hash of `md5(plaintext)`),
so raw `check_password('admin123456')` returns False; that's expected.

**Linux dependency notes** (why `requirements.txt` alone isn't enough here):
- `mysqlclient` cannot compile (no `libmysqlclient-dev`) and is unused (project is
  Postgres) → use `req_nodb.txt` (drops `mysqlclient`) + `psycopg2-binary`
  (`psycopg2` source build also needs `libpq-dev`, which is absent).
- `notify`/`property` import these at import time, so they are now pinned into
  `requirements.txt` + `req_nodb.txt`: `line-bot-sdk`, `google-api-python-client==2.199.0`,
  `google-auth==2.57.0`, `deep-translator`, `GitPython`.

- `src/theme/media/` was **missing** from the hkins copy (template had it) → Vite/sass
  error `Can't find stylesheet to import: ./media/media.scss` (`theme/index.scss:5`).
  Fixed by copying `theme/media/` from the template. It was the only file-tree gap
  vs `django-vue3-admin/web/src` besides the intentional `payment`/`activate.vue` removals.

Logs (when started via background shell): `/tmp/hkins_backend.log`, `/tmp/hkins_frontend.log`.

### Backend (Windows / PowerShell — original)
```powershell
# from project root: vue_django\hkins
.\venv\Scripts\Activate.ps1                       # or use venv\Scripts\python.exe directly
pip install -r backend\requirements.txt

# ensure PostgreSQL is running and database "hkins" exists:
#   createdb -h 127.0.0.1 -p 5433 -U postgres hkins   (password DVADMIN3)

cd backend
python manage.py migrate
python manage.py init -y            # seed data + superuser (see init.py)
python manage.py init_tenant_menu   # tenant admin menus (superadmin only)
python manage.py runserver 0.0.0.0:8000
# (channels is installed, so runserver is ASGI; alt: uvicorn application.asgi:application --port 8000)
```

### Frontend (Windows / PowerShell)
```powershell
cd web
npm install --legacy-peer-deps   # plain `npm install` hits an eslint peer conflict
npm run dev                      # serves on http://127.0.0.1:8080, calls backend :8000
```

### Optional
- Redis (127.0.0.1:6379, pass `DVADMIN3`) — needed for login rate-limit + celery.
  Login degrades gracefully without it.
- Celery worker/beat (`dvadmin3-celery`) — only needed for scheduled notify jobs.

### ⚠️ Python version (Windows venv)
The created venv is **Python 3.14.4**, but `requirements.txt` pins
`Django==4.2.14` + `psycopg2==2.9.9` + `Pillow==10.4.0` etc. **Django 4.2 does not
support Python 3.14**, and many pins have no cp314 wheels (build may fail).
**Recommended: recreate the venv with Python 3.11 or 3.12.**

### App branding (env-driven logo + name) — 2026-10-15
Brand = logo image + display name, both configurable from `web/.env` (base file, applies
to all modes):
- `VITE_APP_TITLE = 'DayBetter'` — app name
- `VITE_APP_LOGO = '/db_trans.png'` — logo URL (file sits in `web/public/`)

Consumed via one helper `web/src/config/brand.ts` (`APP_TITLE`, `APP_LOGO`).
- Logo used by: `views/system/login`, signup (`index`/`checkIndex`/`verify`/`pending`),
  and `layout/console` + `layout/tenant` (replaced the old
  `assets/img/proNotify_logo_black_trans.png` imports).
- Name used by: `index.html` (`<title>%VITE_APP_TITLE%</title>`), login footer,
  `utils/other.ts` title fallback, and a runtime `proNotify` → `APP_TITLE`
  substitution over i18n messages in `i18n/index.ts`.
- Rebrand = change the two `.env` values + drop a new image in `web/public/`, then
  **restart Vite** (`.env` is read at startup). Browser hard-refresh to see it.
- `meta.proNotify` in `router/route.ts` is an unused leftover key (never read) — not display text.
- `web/.env` also has `VITE_SIGN_IN_TEXT` (login card title override; empty → i18n per-language).

Backend emails use `APP_NAME` in `backend/conf/env.py` (+ `env_server.py`, `env.example.py`),
default `'DayBetter'`. Brand is swapped at runtime via `.replace("proNotify", APP_NAME)`
while keeping the original gettext **msgid**, so the `locale/zh_Hans` translations still apply.
Used by: signup verify email (`tenant/signup.py`), password-reset subject
(`system/views/user_reset.py`), and the LINE signature fallback (`notify/tasks.py`).
Rebrand = set `APP_NAME` in `conf/env.py` + `VITE_APP_TITLE` in `web/.env`; restart backend/frontend.

---

## 6. Key endpoints (tenant/channel)

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/login/` | JWT login (reused) |
| POST | `/api/tenant/signup/send/` | start signup, send verify email |
| POST | `/api/tenant/signup/verify/` | verify email → pending |
| GET | `/api/tenant/tenant/pending/` | list channels awaiting review (superadmin); includes **unverified** rows (`email_verified` flag) |
| POST | `/api/tenant/tenant/verify/` | **superadmin manually verify email** → activate account (`user_id`) |
| POST | `/api/tenant/tenant/approve/` | approve → create tenant (`user_id`); auto-verifies if still unverified |
| POST | `/api/tenant/tenant/reject/` | reject → deactivate (`user_id`) |
| POST | `/api/tenant/tenant/batch_extend/` | batch extend: **all** channels' `expire_time` +1 year (superadmin; nulls set now+1y) |
| GET/POST | `/api/tenant/tenant/feishu_webhook/` | Feishu group-notice webhook: read / save (superadmin) |
| GET | `/api/rag/products/` | AI 知识库: product list (all authenticated users) |
| POST | `/api/rag/chat/` | AI 知识库: Q&A (non-stream) |
| POST | `/api/rag/chat/stream/` | AI 知识库: Q&A (SSE stream) |
| POST | `/api/rag/explain/` | AI 知识库: 术语大白话 |

---

## 7. Known issues / next steps

1. **`property` + `notify` apps are still present** (whole template SaaS). Decide
   whether to remove them (would also touch `application/urls.py`, `settings.py`
   INSTALLED_APPS, `tenant/views.py destroy()`, `tenant/serializers.py`, menus).
2. **Rename `Tenant` → `Channel`** (code identifiers + `dvadmin_` table prefix) —
   user said "rename where useful"; not done yet (deferred because property/notify
   still reference `tenant`).
3. **Rotate the committed secrets** in `conf/env.py`.
4. `USE_TZ = False` in settings — consider `True` for a HK project.
5. Run `manage.py makemigrations --check` after first run to confirm the deleted
   `TenantPayment` migrations are consistent.
6. `signup.require_payment` system_config is now unused (harmless leftover row).

---

## 8. Template reference

- Original template: `vue_django/django-vue3-admin` (do not edit; treat as read-only
  reference). It has Omise payment + property + LINE notify.
- Multi-tenant isolation notes: `backend/dvadmin/tenant/TENANT_ISOLATION.md`.

---

## 9. Session log — 2026-10-15 → 10-16

**TL;DR** — brought the inherited `hkins` template up on Linux and shipped, in order:
Linux bring-up + missing deps + `theme/media` fix (§9.1–9.2) · env-driven branding / logo / signInText
(§9.3) · default locale 繁中 (§9.4) · superadmin channel email-verify (§9.5) · console menu order
(§9.6) · batch extend +1y (§9.7) · 租户→渠道 rename (§9.8) · editable Feishu group webhook (§9.10) ·
the "channel 404" menu-seeding fix (§9.11) · default password → `insurance123` (§9.12) · 渠道管理 card
tweaks (§9.13) · login button spinner (§9.14) · **the RAG / PageIndex AI knowledge base** — port
(§9.15), superadmin upload + async Celery index + AI metadata extraction + insurer de-dup/format +
search box (§9.16), and category-based product compare (§9.17). Detail below.

### 9.1 Environment bring-up (first run on Linux)
- Started Docker infra `dvadmin-pg` (Postgres 16 → host `:5433`, `postgres`/`DVADMIN3`)
  and `dvadmin-redis` (`:6379`); Redis had **no password** → aligned via
  `docker exec dvadmin-redis redis-cli CONFIG SET requirepass DVADMIN3` (runtime only).
- Created the `hkins` database. Venv `hkins/venv` = **Python 3.12.3** (recommended version).
- Installed `backend/req_nodb.txt` + `psycopg2-binary` (see §5 dep notes), ran
  `migrate` → `init -y` → `init_tenant_menu`. Services: backend `:8000`, frontend `:8080`.

### 9.2 Dependencies fixed
- `backend/requirements.txt` **and** `req_nodb.txt` gained the packages `notify`/`property`
  import at load time: `line-bot-sdk==3.26.0`, `google-api-python-client==2.199.0`,
  `google-auth==2.57.0`, `deep-translator==1.11.4`, `GitPython==3.2.1`.
- `web/src/theme/media/` was missing from the copy → copied from template (fixed the
  `@use './media/media.scss'` sass error). Only other gaps vs template were intentional.

### 9.3 Branding → env-driven (logo + name)
- `web/.env`: `VITE_APP_TITLE = 'DayBetter'`, `VITE_APP_LOGO = '/db_trans.png'`
  (logo file at `web/public/db_trans.png`), `VITE_SIGN_IN_TEXT = '歡迎回來！'`.
- Helpers: `web/src/config/brand.ts` (`APP_TITLE`,`APP_LOGO`), `web/src/config/text.ts`
  (`SIGN_IN_TEXT`). Logo wired into login/signup/console+tenant layouts; name into
  `index.html`, login footer, `utils/other.ts`, and a runtime `proNotify→APP_TITLE`
  substitution over i18n messages (`i18n/index.ts`).
- Backend: `APP_NAME='DayBetter'` in `conf/env.py` (+ `env_server.py`, `env.example.py`);
  used in signup verify email (`tenant/signup.py`), password-reset subject
  (`system/views/user_reset.py`), LINE signature fallback (`notify/tasks.py`), swapped via
  `.replace("proNotify", APP_NAME)` keeping gettext msgids (translations preserved).

### 9.4 Default locale → 繁體中文
- `web/src/stores/themeConfig.ts` `globalI18n: 'en'` → `'zh-tw'` (login card etc.).
  Caveat: console pages only ship `en`+`zh-cn` i18n, so they fall back to English under `zh-tw`.

### 9.5 Channel signup verification (superadmin can verify)
- `tenant/views.py`: `pending` now lists **all** channel signups incl. unverified
  (`email_verified` flag); new **`POST /api/tenant/tenant/verify/`** (`{user_id}`) sets
  `is_active=True` + marks token used; `approve` auto-verifies if still unverified.
- Frontend `views/admin/channels/`: Status badge + **Verify email** button (`api.ts` `Verify`).
- The stale login error "该账号尚未完成邮箱验证…" was gate ①(email). Verified real account
  `tprice@163.com` (now `is_active=true`, `user_type=1`, tenant not yet created).

### 9.6 Console menu order
- `layout/console/index.vue`: swapped so **渠道管理 (`/admin/tenant`)** now precedes
  **渠道审核 (`/admin/channels`)**.
- 当前顺序(§13.5 后): 概览 · 渠道管理 · 渠道审核 · 知识库管理 · 保险公司系统 · 保险图文卡 ·
  图文卡-模板 · 图文卡-公司 · 新闻源 · 新闻推送 · 基金推送 · Superadmin · 内部用户 · 个人中心。

### 9.7 Batch extend (all channels +1 year)
- `tenant/views.py`: **`POST /api/tenant/tenant/batch_extend/`** (superadmin) → atomic bulk
  `expire_time += 365d` (nulls → now+365). Frontend button **批量延期** next to 新增租户
  (`views/admin/tenant/index.vue`, `system/tenant/api.ts` `BatchExtend`), confirm + toast.
  Tested in a rolled-back tx (2 tenants → +1y).

### 9.8 Terminology: 租户 → 渠道 (display text only)
- Frontend: all `租户`/`租戶` → `渠道` (30 files), English i18n **values** `Tenant→Channel`
  (12 files). Keys/identifiers untouched.
- Backend: `locale/zh_Hans/.../django.po` msgstr `租户→渠道` (26) + recompiled `django.mo`
  (via `polib`, since `msgfmt` is absent). Backend restarted to load it.
- Not touched (by design): code identifiers, DB tables/columns, API paths, model
  `verbose_name`/`help_text`, backend docstrings/logs, Thai translations. See §1 Terminology.

### 9.9 Verification / current state
- Backend `manage.py check` clean; endpoints tested via DRF APIClient (mutating ops run
  inside a rolled-back transaction). Frontend modules compile (Vite 200), app loads.
- Servers left running: backend `:8000` (log `/tmp/hkins_backend.log`), frontend `:8080`
  (log `/tmp/hkins_frontend.log`); Docker `dvadmin-pg` + `dvadmin-redis` up.

### 9.10 Feishu group notice (editable webhook) — 2026-10-15
- Found the hard-coded webhook: `tenant/provisioning.py` `FEISHU_WEBHOOK_URL`
  (used by `send_tenant_created_notice()`, fired on **channel approval/tenant creation**,
  not at signup) — it also contained a `租户标识` line, changed to `渠道标识`.
- Made it configurable: `get_feishu_webhook_url()` reads `system_config` key
  `base.feishu_webhook_url`; **missing key → fall back to the default constant**, empty
  string → notifications disabled. `FEISHU_WEBHOOK_CONFIG_KEY` constant added.
- New endpoint **`GET/POST /api/tenant/tenant/feishu_webhook/`** (superadmin) on
  `TenantViewSet`: GET returns `{webhook_url, is_custom, default_url}`; POST upserts the
  `SystemConfig` row (parent `base`, key `feishu_webhook_url`, title 飞书群通知链接) then
  `dispatch.refresh_system_config()`. Tested GET→POST→GET + default fallback (row deleted after).
- Frontend `views/admin/tenant/`: **飞书群通知** button (next to 新增租户/批量延期) → modal
  to view/edit the webhook; `system/tenant/api.ts` `GetFeishuWebhook`/`SaveFeishuWebhook`;
  i18n keys `feishu*` (zh-cn/en). Empty value disables the notice.

### 9.11 Channel login: every page except /home shows 404 — FIXED (2026-10-15)
- **Symptom**: a channel manager logs in; `/home` renders, every other page 404s.
- **Root cause** (same as `refer-memory` MEMORY_2nd §本轮新增② and MEMORY §3): the frontend
  gets dynamic routes from `/api/system/menu/web_router/`, which returns only the menus the
  user's role is granted (`RoleMenuPermission`). `utils/menu.ts handleMenu` **hardcodes only
  `/home`**; all other routes come from backend menus. In `hkins` the channel-workspace
  `Menu` rows were never seeded (`Menu` had only system/admin rows), so
  `org_chart.ensure_tenant_tier_roles()` couldn't match `MENU_BASE_PATHS` by `web_path` →
  `tenant_manager` had **1** menu (`/system`) → `web_router` returned 1 (childless) → only
  `/home` (hardcoded) worked → 404 elsewhere. Not a code bug.
- **Fix** (idempotent): seed the workspace menus and re-grant.
  - Ran `init_property_menu` `/property`, `init_notify_menu` `/linebot /messagelog /groupdoc`,
    `init_changelog_menu` `/changelog`, `init_broadcast_menu` `/broadcast`.
  - **NEW** command `tenant/management/commands/init_workspace_menu.py` → creates the 3 rows
    that had **no** creator: `/calendar`, `/org`, `/personal` (`/home` intentionally omitted —
    the frontend hardcodes it; granting a backend `/home` would duplicate the route).
  - Ran `init_tenant_roles` (+ `init_tenant_menus`) → grants menus+buttons to every tenant's
    three tier roles. Now `web_router` returns
    `[/broadcast /calendar /changelog /groupdoc /linebot /org /personal /property /system]`.
  - **Channel users must re-login** (dynamic routes register at login).
- **Why it won't recur**: once the rows exist, `ensure_tenant_tier_roles()` (called by
  `activate_signup_user()` on every channel approval) auto-grants the full menu set.
- **Note**: `MENU_BASE_PATHS` still lists `/home`; the grant loop skips it (missing) harmlessly.
  Full seeding order is now in §5.

### 9.12 Default password: pronotify123 → insurance123 (2026-10-15)
- Source of truth is system_config `base.default_password` (shown/edited on the
  superadmin page via `/api/system/superadmin/default_password_settings[/save]/`).
- Changed: fixture `system/fixtures/init_systemconfig.json` (`"value": "insurance123"`),
  **and the live DB row** + `dispatch.refresh_system_config()`.
- Code fallbacks (used only if the config is empty) changed `admin123456` → `insurance123`
  in `tenant/org_chart.py` (×3), `tenant/views.py` (×2), `system/views/user.py`
  (`UserProfileImportSerializer`). Verified endpoint now returns `insurance123`.
  Login still hashes `md5(plaintext)` as before.
- **Frontend is dynamic, not hardcoded**: the "默认密码：{pw}（首次登录请修改）" text
  (`i18n/pages/orgChart/*.ts` `defaultPwdTip`) interpolates `{pw}` from the org-template
  API (`.../orgchart_template/` → `default_password`). No frontend code change needed.
  ("请先选择要导入的文件" is an unrelated generic validation message.)
- ⚠️ **`DISPATCH_DB_TYPE` defaults to `memory`** (not set) → the config is cached **in the
  server process**, so out-of-band DB edits to system_config require a **backend restart**
  (the in-UI save endpoint calls `refresh_system_config()` itself, so it's live). Restarted
  the backend; verified the running server returns `insurance123`.

### 9.13 渠道管理 card: drop Google ID, relabel Line Bot → 飞书群 (2026-10-15)
- `web/src/views/admin/tenant/index.vue`: removed the card **Google ID** row and the
  edit-dialog **Google ID** form item (display-only; backend `google_calendar_id` untouched).
- Relabelled the card row **Line Bot → 飞书群**; also the edit-dialog label via i18n
  `message.pages.tenant.dialog.lineBot` → `飞书群` (en `Feishu Group`) + `lineBotPh`.
  Value source unchanged (`botNames(row.line_bots)`). Thai/`cards.*` untouched.
- **Left as-is**: the conditional **同步日历** (`sync-btn`) button + `syncCalendar()` still
  reference `google_calendar_id` (a separate feature; only shows when set). Say the word to
  drop it too.

### 9.14 Login button spinner (login "pauses" on the form) — 2026-10-15
- **Symptom**: after clicking 登录 the form sits for a moment with no feedback before the page opens.
- **Cause**: on success the frontend runs `await initBackEndControlRoutes()` **before** navigating —
  it fetches `/user_info/` then the menu tree (plus permissions/config/dept/dictionary) to register
  dynamic routes. That's the wait. The 登录 button already binds `:loading="loading.signIn"`, but
  `loginSuccess()` set `state.loading.signIn = true` **after** that work (a bug) → never showed.
- **Fix** (`views/system/login/component/account.vue`): set `state.loading.signIn = true` at the
  **start** of `loginClick` (converted to async/await, guards double-submit), reset to `false` on
  non-2000/error (+ refresh captcha), keep it true through navigation (`loginSuccess`), and removed
  the misplaced late assignment. Button now shows a spinner for the whole login+route-init window.

### 9.15 AI 知识库 (RAG / PageIndex) 集成 — 2026-10-16
Ported the standalone `refer-01-rag-pageindex` app (HK insurance product KB) into hkins as a
first-class, **all-channel** feature.

**Backend**
- New Django app **`backend/dvadmin/rag/`**:
  - `kb/` = ported core (`router.py`/`qa.py`/`explain.py` unchanged; `config.py` rewired to read
    Django settings + a data dir instead of the app's own `.env`/`OS ROOT`).
  - `views.py` → DRF function views `products` / `chat` / `chat_stream` (SSE via
    `StreamingHttpResponse`, same `CiteStripper`/`_sse` as the original) / `explain`;
    auth = `IsAuthenticated` (JWT default; any channel user can use it).
  - `urls.py` → mounted at `/api/rag/`.
- Data copied to **`backend/rag_data/`** (`catalog/`, `products/` incl. PDFs + `index/doc_ids.json`,
  `.pageindex/`) ~28MB. `config.ROOT` = `settings.RAG_DATA_DIR` or `BASE_DIR/rag_data`.
- Config in **`conf/env.py`**: `PI_INDEX_MODEL`/`PI_CHAT_MODEL`=`openai/deepseek-flash`,
  `PI_BASE_URL=https://api.deepseek.com/v1`, `PI_API_KEY=<DeepSeek key>` (⚠️ secret, consistent
  with the other committed secrets there — rotate/move to env vars before shipping).
  Optional: `PI_REASONING_EFFORT`, `RAG_DATA_DIR`, `PI_STORAGE_PATH`.
- Deps added to `requirements.txt` + `req_nodb.txt`: **`pageindex==0.4.0`**, **`litellm==1.105.1`**.
- Registered in `INSTALLED_APPS` + `application/urls.py`.

**Frontend**
- Ported UI **`web/src/views/system/rag/index.vue`** (product picker + 對比產品 + auto-plain toggle +
  SSE streaming chat + page citations + 術語大白話 box), dark-theme adapted.
- `web/src/views/system/rag/api.ts`: products/explain via the hkins `request`; chat/stream via raw
  `fetch` with the JWT header. ⚠️ Auth failures return **HTTP 200 + `{code:4000,msg}`** (custom
  exception handler), so the stream client checks `content-type: text/event-stream` and reads the
  body on mismatch.
- Sidebar item `/rag` ("AI 知识库") in `layout/tenant/index.vue` + `tenantLayout` i18n.
- Menu row `/rag` (component `system/rag/index`) seeded via `init_workspace_menu`; **`/rag` added to
  `org_chart.MENU_BASE_PATHS`** so every channel (existing + new) auto-gets it (re-ran
  `init_tenant_menus`).

**Verified live**: `/api/rag/products/` (5 products, all indexed), non-stream `/chat/`, SSE
`/chat/stream/` (start/meta/delta), `/api/rag/explain/`; `web_router` for a channel now includes
`/rag`; frontend compiles. Adding a product = drop into `rag_data/products/`, update
`catalog.json`, run `scripts/ingest.py` (needs the LLM key).

**Fix + Company filter (2026-10-16)**: the product `el-select` showed only the raw value (e.g.
`PRD-0001`) because the page read `res.products` — but the hkins `request` wrapper resolves to the
**whole body** `{code,data:{products}}`, so it must be `res.data.products`. Now the options show the
**product name** (`productLabel()` = name + 未建索引 badge; rendered as both `:label` and slot).
Added a **Company (保險公司)** `el-select` before the product one: `companies` = unique
`catalog.json.insurer`; picking a company filters `productOptions`; auto-route (`meta` event) also
sets the company. No data/folder change needed.
**Adding a product (indexing)** — ported the ingest step too:
`dvadmin/rag/kb/ingest.py` (`ingest(product_id, force)`, `ingest_all`) +
management command **`python manage.py rag_ingest --product PRD-000X`** (or `--product all`, `--force`).
Steps: (1) put PDFs in `rag_data/products/<PRD-xxxx-name>/` + `meta.json`; (2) add a
`catalog.json` entry (incl. `path`/`insurer`/`summary`/`tags`/`compare_group`); (3) run
`rag_ingest`. It calls `client.submit_document(pdf)` → LLM builds the tree → writes
`doc_ids.json`; product then appears in the UI automatically. ⚠️ Costs ~$0.001/page and takes
time (minutes for a big contract). Also exposed in the superadmin UI — see §9.16.

- **Company folder? Not necessary for PageIndex.** PageIndex indexes each document independently
  (each PDF → its own `doc_id` in `.pageindex/`); the `products/` layout is only file organization
  and does **not** affect indexing. Company is already available via `catalog.json.insurer` (used by
  the UI filter). Keep `products/<PRD-xxxx-name>/` flat; if you later want physical grouping it's
  cosmetic only (`path` in catalog + `config.product_dir()` resolves by `path`).

### 9.16 知识库管理 (superadmin upload + async index) — 2026-10-16
Superadmin UI to add products by uploading PDFs and building the index in the background.

**Backend**
- `dvadmin/rag/services.py`: `next_product_id()`, `create_product(payload, brochure, contract)`
  (writes `products/<id>-<name>/` + `meta.json` + appends `catalog.json`), and status helpers
  `read_status/write_status` (per-product `products/<id>/index/status.json`) + `admin_list()`.
- `dvadmin/rag/tasks.py`: `ingest_product` (`@shared_task`, name `dvadmin.rag.ingest_product`) →
  status `indexing`→`done`/`error`.
- `dvadmin/rag/views.py` (superadmin-only, `SuperuserPermission`): `GET/POST /api/rag/admin/products/`
  (list / create-with-upload) and `POST /api/rag/admin/ingest/` (`{product_id, force}`). Create saves
  files, appends catalog, writes `queued` status, then `ingest_product.delay(...)`.
- **Celery worker is required**: `cd backend && ../venv/bin/celery -A application worker -l info -c 1`
  (log when ran here: `/tmp/hkins_celery.log`). Broker = redis db3 (`CELERY_BROKER_DB`).
- ⚠️ `django_celery_results` is installed **without migrations** (can't create its table), so
  `conf/env.py` now sets `CELERY_RESULT_BACKEND = REDIS_URL/4`, `CELERY_RESULT_EXTENDED=False`,
  `CELERY_TASK_IGNORE_RESULT=True`. Task progress is tracked in `status.json`, not the result backend.

**Frontend**
- New superadmin page `web/src/views/admin/kb/index.vue` (+ `api.ts`): product table with per-row
  status tag (未建索引/排队中/建立中/已建索引/失败) and 「建立索引」/「重新建立」(force) buttons; a
  「新增产品」dialog (id auto = next, name/name_en/insurer(select+allow-create)/category/summary/tags/
  compare_group + 2 PDF inputs). Polls every 4s while any row is queued/indexing.
- Static route `/admin/kb` added in `router/route.ts`; sidebar item in `layout/console/index.vue`;
  i18n `consoleLayout.menu.kb` (zh-cn 知识库管理 / en Knowledge Base). Console-only (not channels).

**Upload-only + AI auto-fill (2026-10-16)**: the dialog no longer requires typing product info —
the superadmin just **drops PDFs (any number ≥1)** and the backend figures everything out:
- `dvadmin/rag/kb/extract.py` `extract_metadata(docs)` → one LLM call returning
  `{name, name_en, insurer, category, summary, tags[], compare_group, documents:[{filename,doc_type,title}]}`
  (doc_type = brochure/contract/other); text pulled from the first ~3 pages via `pypdfium2`.
- `services.create_product_auto(payload, files)`: stages files → AI extract (fallback: filename /
  heuristic doc_type) → `payload` fields still **override** when provided → writes `meta.json` +
  `catalog.json` → returns product_id (enqueue index as before).
- Endpoint `POST /api/rag/admin/products/` accepts **`files` (multiple)** (or legacy brochure/contract).
- Dialog = drag-drop `el-upload` (multi PDF) + a collapsed 「可选：手动填写/覆盖」 (all fields optional).
- ⚠️ `doc_ids.json` now keyed by **filename** (was `doc_type`) so N same-type docs don't collide;
  `kb/ingest.py` + `services.admin_list()` check filename **or** doc_type (backward compatible).

**Verified live**: `PRD-9001` (2 tiny PDFs, explicit fields) → queued→indexing→done, appeared in the
channel product list; then upload-only create (2 PDFs, no fields) → AI extracted + auto id `PRD-0006`
→ indexed; AI extraction on a real brochure returned the correct name/insurer/tags/doc-types.
Test products removed (catalog + folder). **Prereq**: the Celery worker must be running (see §9.16).
To add real products: superadmin → 知识库管理 → 新增产品 → drop the PDFs → 上传并建立索引.

**Extraction hardening (2026-10-16)**: a real upload came out as name `万通-富饶万家-产品手册`
(no English name) → `extract_metadata` had thrown and fallen back to the filename. Cause:
`deepseek-flash` is a **reasoning model**, so a completion can occasionally return empty/truncated
`content` (all in `reasoning_content`) → JSON parse failed → fallback. Fixes:
- `kb/extract.py`: `max_tokens` 1500→**2048**, **retry once** (2nd attempt appends “务必只输出 JSON”),
  still falls back to `reasoning_content` if `content` empty. Prompt now explicitly says the name must
  **not** include 產品手冊/產品介紹/計劃書 etc. New helpers `clean_name()` (strip those noise suffixes +
  separators), `guess_name_zh()` (cover first line), `guess_name_en()` (ASCII insurance line).
- `create_product_auto`: `name = clean_name(AI name) or guess_name_zh(text) or clean_name(filename)`;
  `name_en = AI name_en or guess_name_en(text)`; `_classify()` now also treats 手册/手冊/計劃書 as brochure.
- Re-extracted + fixed the live **PRD-0006** → `富饒萬家儲蓄保險計劃` / `Beyond Infinity Savings Insurance
  Plan` / `YF Life（萬通保險）` (meta.json + catalog updated in place).

**Insurer de-duplication (2026-10-16)**: AI returned different strings for the same company
(`AIA（友邦保險（國際）有限公司）` vs `友邦保險（國際）有限公司 (AIA International Limited)`) → duplicate
companies in the 保險公司 dropdown. Added `normalize_insurer()` in `services.py`: exact-normalized
match, else **brand-token match** (`_brand_tokens` drops generic words 保險/有限公司/International/
Life… so `AIA`/`友邦` or `YF`/`萬通` still overlap) → reuse the existing catalog string. `create_product_auto`
now passes the known insurers into `extract_metadata(..., known_insurers=...)` so the AI reuses an
existing spelling. One-off fix applied to existing data: `PRD-0008` insurer → PRD-0007's AIA string;
all `meta.json` insurers normalized. Now only **2** distinct companies (YF Life, AIA).

**Insurer display format rule (2026-10-16)**: always `英文名(或缩写)（中文名）` — English first, Chinese
in full-width parens, abbreviation OK. e.g. `YF Life（萬通保險）`, `AIA（友邦保險）`, `Prudential（保誠）`.
- `kb/extract.py` prompt enforces it (with examples).
- `services.format_insurer()` normalizes non-conforming strings (e.g. Chinese-first
  `友邦保險（國際）有限公司 (AIA International Limited)` → `AIA（友邦保險）`); applied together with
  `normalize_insurer()` in `create_product_auto`. Existing data reformatted: AIA → `AIA（友邦保險）`,
  YF → `YF Life（萬通保險）`.
- **KB page search box** (2026-10-16): added a search input to `views/admin/kb/index.vue` (same style as
  the tenant page `.page-search` / `.search-ico`). Filters **client-side** over name / product_id /
  company / category / group / tags, and applies **only** on Enter, clicking the 搜索 icon, or clear
  (`keyword` vs `applied`; table binds `filtered`) — not while typing.

### 9.17 产品对比 (same category) — 2026-10-16
Cross-product comparison was **already ported** with the RAG app; this makes it work by **category**.
- **Rule** (`kb/qa.py` `_comparable(a,b)`): comparable if **same `compare_group` OR same `category`**
  (was: same `compare_group` only). Different categories are still rejected.
- **Auto-compare**: `qa.resolve_products()` — question with comparison words (`vs|對比|比較|差異|區別…`)
  and no explicit product → auto-returns `[top, <first comparable>]`. Explicit `product_ids` are filtered
  to comparables of the head.
- **Frontend** `views/system/rag/index.vue`: the 「對比產品（可選）」dropdown lists products comparable to
  the selected one (`comparable()` mirrors the backend); `send()` passes `product_ids=[主力, 對比]`.
- **KB management** `views/admin/kb/index.vue`: added a **类别 / 分组** column (category + compare_group)
  so the superadmin can see/manage grouping; `对比分组` is also editable in the 新增产品 form.
- **Verified** (no LLM): `尚裕終身壽險 vs 尚悅人生壽險計劃` → `[PRD-0005, PRD-0001]`;
  `危疾優越版 與 標準版` → `[PRD-0002, PRD-0003]`; `product_ids=['PRD-0002','PRD-0005']` → `[PRD-0002]`
  (cross-category dropped). No worker restart needed (qa runs in the web process).
- **Group-name normalization (2026-10-16)**: `catalog.json` compare_group set to category-style
  English — 危疾 `PRD-0002/3/4` → **`Critical Illness`** (was `PrimeHealthPro`); 儲蓄 `PRD-0006/0007`
  → **`Savings`** (were null); 人壽 `PRD-0001/0005` keep `WholeLife`. `kb/extract.py` prompt now asks
  for a category-style English `compare_group` (Critical Illness / Whole Life / Savings / Annuity…).
  Verified `富饒萬家 vs 環宇盈活` → `[PRD-0006, PRD-0007]`.
- **RAG page UI tweaks**: `<大白話版>` result box `width:100%`, and **assistant bubbles are now full
  width** (`.row.assistant .bubble { flex:1 1 auto; width:100%; max-width:100% }`); added a **清空**
  button next to 解釋 in the 術語大白話 box (`clearPlain()`).
  - ⚠️ **Gotcha (2026-10-16)**: the "未生成（點「生成」試試）" box stayed narrow/centered even after the
    above. Root cause = the chat empty-state rule `.chat { .empty { max-width:560px; margin:auto } }`
    ALSO matched `.plain-body.empty` (the placeholder carries the `empty` class) → 560px box centered.
    Content state had no `empty` class so it was full width. Fix: scope it to a direct child —
    `.chat { > .empty { … } }`. Verified with headless Chromium (bubble 1429 → plain-body 1401 full width).

---

## 10. AI 计划书生成 (proposal) — 集成 record-02 — 2026-10-16

Ported the standalone `refer-02-hk-porposal-make` app (natural-language → YF Life proposal PDF
via Playwright) into hkins. New rule: **only `internal` users may generate proposals**; channels
can sign up/verify but cannot.

**Roles / access**
- Global role **`internal`** (`Role.key='internal'`, `tenant=null`) — `manage.py init_internal_role`.
  Superadmin grants it on the console **内部用户** page. `role_info` carries it to the frontend;
  `InternalPermission` (`is_internal`) gates the API; `is_superuser` also passes.
- Router guard (`web/src/router/index.ts`) + sidebar (`layout/tenant/index.vue`): internal users get
  a **计划书生成** item; an internal user **without a tenant** lands on `/proposal` (not `/signup/pending`);
  channel sidebar items are hidden when the user has no tenant.

**Backend app `dvadmin/proposal`**
- Models: **`InsurerPortal`** (name/code/driver/base_url/account/password/enabled/sort/remark;
  password write-only) and **`ProposalJob`** (user/portal/text/params/create_pdf/status/logs/pdf_path/
  pdf_name/error/started_at/finished_at). Migration `proposal.0001_initial`.
- Endpoints: superadmin `GET/POST/PUT/DELETE /api/proposal/admin/portals/`,
  `GET/POST /api/proposal/admin/internal-users/`; internal `GET /api/proposal/portals/` (enabled
  companies, no secrets), `GET/POST /api/proposal/jobs/`, `GET /api/proposal/jobs/{id}/`,
  `GET /api/proposal/jobs/{id}/pdf/`.
- **Engine ported** to `dvadmin/proposal/engine/` (config/llm_input/locator/p2_page2/p3_full/portal/
  verify/pdf_postprocess + rules.yaml). Flat imports → package-relative; `engine/config.py` reads
  Django settings/env + `backend/proposal_data/` (artifacts/profile/pdf) instead of `.env`;
  `Portal` is credential-aware (`creds={base,account,password}`, per insurer) and
  `run_web(..., portal_creds=...)`.
- `runner.run_proposal()` = `parse_case(text)` → `run_web` with the chosen portal's creds.
- **Celery** `dvadmin.proposal.run_proposal` on a **dedicated `proposal` queue, concurrency 1**
  (`views.jobs` uses `apply_async(queue="proposal")`); logs streamed into `ProposalJob.logs`
  (throttled flush), PDF copied to `proposal_data/pdf/`.

**Frontend**
- Console: `views/admin/portals` (保险公司门户 CRUD — add YF/AIA logins here) and
  `views/admin/internalUsers` (内部用户 toggle). Routes + console menu + i18n.
- Internal workspace: `views/system/proposal/index.vue` (+ `api.ts`) — company select + NL textarea +
  仅演练 switch + status/logs (poll) + PDF download (fetch+blob+JWT) + history. Menu row `/proposal`
  seeded by `manage.py init_proposal_menu` (grants the route to the `internal` role) + sidebar item.

**Config (conf/env.py)**: `DEEPSEEK_*` (parse), `VLLM_*` (Qwen3-VL verify), switches
`PROPOSAL_CREATE_PDF/POSTPROCESS_PDF/VLLM_VERIFY/VLLM_MASK_NAMES/HEADLESS`, `WITHDRAW_STEP`,
optional `PROPOSAL_DATA_DIR`. Deps added: `playwright==1.61.0`, `pymupdf==1.28.2`, `PyYAML==6.0.3`.

**Deploy (server)**: `python -m playwright install chromium` + `playwright install-deps chromium`
(root) + `fonts-noto-cjk` (else CJK screenshots break the VL verify); run the **proposal worker**:
`celery -A application worker -Q proposal -c 1 -l info`. Single shared YF login (portal row) used by
all internal users; add more insurers as `InsurerPortal` rows later (`driver` = yf/aia/other).

**Verified**: portal CRUD, internal grant/revoke gates access live, `/proposal` in zmc's `web_router`,
job POST → `queued` (test job cleaned up; proposal worker registered the task, browser cache
`chromium-1234` present). **Not yet done**: real end-to-end portal run, AIA/OTP driver, password
encryption at rest, superadmin toggles for the behaviour switches via system_config.

### 10.1 Proposal fixes + drill-mode test (2026-10-17)
- **Async logging fix**: the engine runs inside `asyncio.run`, and writing `ProposalJob.logs` from
  the log callback hit Django `SynchronousOnlyOperation`. Moved DB log flushing to a **background
  thread** (`queue.Queue` + `_log_thread` + `close_old_connections`); the async loop only enqueues
  strings. Portal creds are extracted to a plain dict **before** entering async (no lazy DB).
- **Chromium build**: hkins venv `playwright==1.61.0` needs `chromium(-headless-shell)-1228`; the
  cache only had `1234` (standalone app version). Ran `./venv/bin/python -m playwright install chromium`
  → installed 1228. (On the server, run this in the hkins venv + `install-deps` + `fonts-noto-cjk`.)
- **Sidebar order**: for internal users the **计划书生成** item now sits **right after 首页** (was first);
  internal user without a tenant still gets only 计划书生成.
- **Drill test (SUCCESS)**: job #4 as `zmc@med160.com`, portal YF (`9975901`), text "陈先生 40岁 …
  尚悦人生 特级 保额50万美元 20年缴" → parse `LD 特級計劃 20年 保額500,000 級別 居住國家A - 特級優越`
  → headless login + fill page1/product/plan/sum-insured → **Qwen3-VL verify ok (confidence 1.0,
  names masked)** → advanced to 保單建議書設定 → **stopped before 建立** (`CREATE_PDF=False`), no PDF.
  Whole run ~90s. Confirms the ported engine + per-portal creds + Celery queue + VL verify all work.

### 10.2 Non-drill test — real proposal + PDF (2026-10-17)
- Job **#5** as `zmc@med160.com`, portal YF, `CREATE_PDF=True`: parse → login → fill → VL verify ok
  → **clicked 建立** (real proposal created in the portal) → downloaded PDF (raw `万通建议书_LD_500000.pdf`
  625,154 B) → then failed on a **missed flat import** `from pdf_postprocess import process_pdf`.
- Fix: `p3_full.create_and_download` → `from .pdf_postprocess import process_pdf` (the only missed engine
  import; scanned all engine files). Postprocess then ran: `{'pages': 9, 'footer_edits': 8,
  'number_removals': 9}` → `..._edited.pdf` 648,037 B (9 pages).
- Completed job #5 with the real PDF (`pdf_path/pdf_name`, status succeeded) and verified the
  download endpoint over HTTP: `200`, `application/pdf`, `Content-Disposition: attachment`, 648 KB,
  valid PDF (`PDF document, version 1.4, 9 page(s)`). Added `as_attachment=True` to `job_pdf`.
- Restarted the **proposal worker** so future runs use the fixed import. (Raw PDFs land in
  `proposal_data/`, the per-job copy in `proposal_data/pdf/<job_id>_<name>`.)

---

## 11. 保险图文卡 (refer-03) — 集成进度 2026-10-17

**需求**: 渠道用户上传计划书 PDF → 生成 9-12 张小红书图文卡 (llm 风格)；超管/内部用户可编辑模板；
数字来自 PDF，用户只改文案；存储用腾讯 COS (可配置)。

**已完成 (后端, 已实测)**
- 技能包 vendored 到 `dvadmin/cards/skill/` (scripts/products/assets/schemas/references, ~4.8MB)。
- 依赖: `pdfplumber`, `Pillow`, `jsonschema` (playwright/pypdfium2/cos SDK 已有)。
- `dvadmin/cards`: `CardJob` 模型(迁移已应用)、`pipeline`(extract_proposal→extract_templated→
  build_templated_cards→render_llm)、`llm_writer`(改为读环境变量)、`cos`(CARD_COS_* 回退 COS_*，Timeout 120s)、
  Celery `dvadmin.cards.run_card_job`(独立 **cards** 队列，-c 1)。
- 接口: `POST /api/cards/detect/`(识别+提取+可编辑字段)、`POST/GET /api/cards/jobs/`、
  `GET .../{id}/`、`.../{id}/zip/`、`.../{id}/card/{idx}/`、admin `GET /api/cards/admin/products/`、
  `GET/PUT /api/cards/admin/products/<pid>/{template|parser}/`(jsonschema 校验)。
- 权限: 生成 = 渠道(有 tenant)+内部；模板编辑 = 内部(含超管)。
- **实测**: PHPE PDF → detect `ci-lite`(12 卡)；生成 → 12 PNG + 1.23MB zip，COS 上传成功(超时调 120s)。
- 配置: `conf/env.py` 新增 `CARD_COS_*` + 可选 `CARD_DATA_DIR`。

**已完成 (前端)**
- 渠道页 `views/system/cards/index.vue`(+`api.ts`): 上传 PDF→识别→按卡分字段改文案→生成→预览网格+ZIP+历史。
- `/cards` 菜单 + 授权(internal + 租户三职级，MENU_BASE_PATHS)；侧边栏「保险图文卡」置于「AI 知识库」下方；
  i18n `tenantLayout.menu.cards`。已验证 tprice/zmc 的 web_router 均含 `/cards`。

**待完成**
1. **完整模板编辑器** (port `TemplateEditor.vue` 930 行) → 页面 `/cardTemplates`，内部用户(租户布局) + 超管(控制台)。
2. 超管控制台入口: `/admin/cards`(生成) + `/admin/cardTemplates`(编辑) —— 复用共享组件。
3. `/cardTemplates` 菜单行 + internal 授权；超管静态路由。
4. 单卡实时预览接口 (`/api/cards/admin/preview`) + 素材(封面)上传。
5. 部署: cards 队列 worker (`celery ... -Q cards -c 1`) + fonts-noto-cjk(已有)。

### 11.1 图文卡进度 + 提速 (2026-10-17)
- **实测耗时** (ci-lite 12 卡): 解析 2s · 提取 1s · **LLM 文案 21s** · **渲染 25s** · 打包 1s ≈ **54s**。
  之前 178s 的主因是 **同步上传 COS**（12 PNG + zip，本沙箱慢）。修复：
  - 本地 zip 就绪即标记 `succeeded`（用户立刻可下载），**COS 归档拆到独立 `cards-io` 队列**
    （`dvadmin.cards.upload_assets`，worker `-Q cards-io -c 2`），不再占用出图 worker。
- **进度**：`CardJob.progress`(0-100，迁移 0002) + 阶段日志 `[5/20/30/72/94/100%]` + 每张
  `rendered xx.png` 实时输出（subprocess 逐行流式写入 job.logs）+ 时间戳。前端加 `el-progress` 进度条。
- **常驻 workers**：`-Q cards -c 1`(出图) + `-Q cards-io -c 2`(COS 归档) + `-Q proposal` + 默认队列。
- 后续可再优化：LLM 文案换更快模型/缓存（21s）、Playwright 渲染复用 warm browser（25s）。
- ⚠️ **Frontend gotcha (2026-10-17)**: `@click="download"` passes the PointerEvent as the first
  arg → `download(row)` received the event, `j.id` was undefined → `/jobs/undefined/zip/` 404.
  Fixed to `@click="download()"` in both `cards/index.vue` and `proposal/index.vue` (history
  buttons pass `download(row)` explicitly, so they were fine). Same pitfall as refer-03 memory §6.4.

### 11.2 字体 (2026-10-17)
- 卡片中文变方块 = 本沙箱 **没有任何 CJK 字体** (renderer CSS 已含 "Noto Sans/Serif CJK SC")。
  无 root 安装法: `apt-get download fonts-noto-cjk` → `dpkg-deb -x` → 复制 `*.ttc` 到
  `~/.local/share/fonts/noto-cjk/` → `fc-cache -f`。已装 Noto Sans/Serif CJK SC (Regular/Bold)。
  服务器(有 root): `apt-get install -y fonts-noto-cjk fonts-noto-cjk-extra && fc-cache -f -v`。
  安装后需**重启 cards worker** (新 Chromium 进程才会用新字体)。旧任务(#1-#3)仍是方块, 重新生成即可。

### 11.3 模板编辑器 + 超管入口 + 预览/素材 (2026-10-17)
- **后端**: `/api/cards/admin/products/` 现返回 `template`+`parser`+`card_count`; 新增
  `POST /api/cards/admin/preview/`(单卡 HTML, 走 `preview.build_preview` → `render_llm.build_card_html`)、
  `POST /api/cards/admin/upload-asset/`(存 skill/assets, 返回 `assets/xxx`)、
  `GET /api/cards/admin/asset/?path=`(鉴权读取)。权限: 内部/超管。
- **前端**: `views/system/cardTemplates/index.vue`(+`api.ts`) = 完整编辑器: 产品选择、文案/LLM 定位、
  封面/页脚(上传+预览)、逐卡 title/subtitle/kicker + bound_data 字符串/数组编辑、parser JSON 编辑、
  **iframe 实时预览**(800ms 防抖)、保存模板/parser。深色风格, 与现有布局一致。
- **入口**: 内部用户侧边栏「卡片模板」(`/cardTemplates`, 在计划书生成之后, 菜单已授权 internal);
  超管控制台新增 **`/admin/cards`**(复用渠道生成页) + **`/admin/cardTemplates`**(复用编辑器),
  通过 wrapper 页面 import 同一组件, 避免重复。`init_card_menu` 已创建 /cards + /cardTemplates。
- **验证**: 预演返回 html(1.3MB, 封面 base64 内联); 素材上传/读取 200; zmc 有 /cards+/cardTemplates,
  渠道只有 /cards; 前端全部编译 200。
- **部署清单 (cards)**: ① `pip install pdfplumber Pillow jsonschema` + `playwright install chromium` +
  `install-deps` + `fonts-noto-cjk`; ② workers: `-Q cards -c 1`(出图) 与 `-Q cards-io -c 2`(COS 归档);
  ③ COS 配置 `CARD_COS_*`(可回退 `COS_*`); ④ 重新生成旧卡片以应用新字体。

### 11.4 新增卡片产品: AI 草稿 → 调整 → 验证 → 发布 (2026-10-17)
正式新增产品的流程(方案 B, 替代"让 AI 直接写文件"):
1. 超管/内部 → 卡片模板 → **「+ 新建模板」**;
2. 填产品代号(小写)、选**参考产品**, 上传**样例计划书 PDF**(必填) + **产品手册**(建议);
3. AI 生成草稿 → 自动进入编辑器调整;
4. **验证** → **发布**。发布后渠道「保险图文卡 → 支持的产品」即出现。

**后端**
- `dvadmin/cards/ai_draft.py`:
  - `generate_draft(pid, base_pid, proposal, brochure)`: 用 `extract_proposal.py` 取 3 个 md + pypdfium2 读手册 →
    LLM(litellm, **JSON mode** `response_format=json_object`, max_tokens 8000) → 输出 **parser(全量) + template 差异**
    → 后端把差异**合并到参考模板**(不改 role/layout/styles) → jsonschema 校验(**失败自动重试一次**) →
    写入 `products/<pid>/` 并在 `_draft.json` 标记 + 保存 `_sample.pdf`。
  - `validate_draft(pid)`: 用草稿 parser 对样例 PDF 跑 `extract_templated` + `build_templated_cards`(禁用 LLM),
    返回关键字段(保额/保费/年期/计划名)、`missing`、`card_count`、`ok`。
  - `publish_draft(pid)`: 强制校验通过 → 删除 `_draft.json` / `_sample.pdf`。
- 接口: `POST /api/cards/admin/products/ai-draft/`(multipart: product_id/base_pid/proposal/brochure)、
  `.../<pid>/validate/`、`.../<pid>/publish/` (内部/超管)。
- `pipeline.list_products(include_drafts=False)`: 草稿默认**不出现在渠道目录**; 管理端用 `include_drafts=True` 并返回 `draft` 标记。
- 说明: 之前 parser 的 `plan_row` 被 AI 输出成字符串导致 schema 失败 → 现在 prompt 内嵌 parser/template **schema** + JSON mode + 校验重试。

**前端** (`views/system/cardTemplates/index.vue`): 顶部「+ 新建模板」弹窗; 草稿产品在 select 标注「（草稿）」,
选中后显示 **草稿·未发布** 徽标 + **验证 / 发布** 按钮; 发布后重新加载并刷新目录。

**实测**: `ci-test`(参考 ci-lite + PHPE 计划书 + PHPE 手册) → AI 生成 ~22s → 验证通过(12 卡, 字段齐全)
→ 发布 → 渠道目录可见; 测试草稿已删除。注意: AI 草稿仍需人工核对 parser 规则与数字, 发布前的验证是强制门槛。
- **「编辑模板」入口 (2026-10-17)**: 卡片模板页工具栏新增按钮，点开为可搜索的产品列表(含草稿/已发布状态)，
  点击某行即载入编辑器（`openEdit` → `pid` + `onSelect`）。与「+ 新建模板」并列；原下拉选择仍保留。
- **产品代号重命名 (2026-10-17)**: 卡片模板 → 产品文案面板新增「产品代号」输入 + 「重命名」。
  后端 `POST /api/cards/admin/products/<pid>/rename/` {new_id}: 校验格式(字母/数字/_/-，2-41，字母数字开头)
  → 重命名 `products/<pid>` 目录 → 同步 template/parser 的 `product` 与模板 `omit_when` 引用。
  历史 `CardJob.product` 保留旧代号(不影响已生成产物); 仅影响卡片产品, 不影响 RAG/计划书产品。

### 11.5 保险公司字段 (CardCompany) — 2026-10-17
- 新增模型 **`CardCompany`** (code 唯一 / name / sort / enabled / remark)，`manage.py init_card_companies`
  初始化 YF / AIA 并把现有产品按 `meta.brand` 归类写入 **`template.meta.company`**（YF/AIA）。迁移 0003。
- 关系: `meta.company` = 公司代号(用于归档/筛选)，`meta.brand` 保留为**卡片页脚品牌文案**。
- 接口: `GET/POST/PUT/DELETE /api/cards/admin/companies/`(内部/超管)；`admin_products` 返回
  `company`(代号)+`company_name`；渠道 `product_catalog` 的 `company` 改为注册表显示名并附 `company_code`。
- 前端卡片模板: 「封面图与页脚」面板新增 **保险公司** 下拉(选择后自动填充 brand) + **管理公司** 弹窗
  (列表/新增代号+名称+排序/删除)；产品下拉显示为 `公司 · 产品名（代号）`。
- AI 新建模板弹窗增加**可选保险公司**，草稿生成时写入 `template.meta.company`。
- 现有归类: `aia → AIA`，其余(pwl/joy/ci-*/bis) → `YF`。
- ⚠️ 保存模板报 `Additional properties are not allowed ('company')` → `template.schema.json` 的
  `meta` 是 `additionalProperties:false`。已在 `meta.properties` 加 **`company`**(string)。修复后保存 200。
- ⚠️ 草稿产品预览报「未知产品」→ `admin_preview` 用了 `pipeline.list_products()`(仅已发布)。已改为
  `include_drafts=True`（管理端预览允许草稿）。验证: 草稿 `ci-test` 预览返回 2000。

### 11.6 手动指定产品(覆盖自动识别) — 2026-10-18
- 问题: 新产品若 parser 与某已发布产品相同(如 ci-test 复制自 ci-lite)，`extract_proposal` 自动识别会
  命中字母序靠前的 ci-lite，导致无法测试新产品。
- 解决: 渠道「保险图文卡」生成区新增 **产品下拉**(识别后默认=识别结果，可手动改)，`POST /jobs` 按所选产品生成。
- 内部/超管可用**草稿产品**: `GET /api/cards/products/?include_drafts=1`(仅 internal 生效)；
  `POST /jobs` 对 internal 允许草稿产品。渠道仅限已发布。
- 说明: 手动覆盖适合"结构相近"的新产品测试; 结构差异大时字段编辑区仍按识别结果，需谨慎。
- 现状: `ci-test` 已被用户"发布"(无 `_draft.json`); `aia` 已被重命名为 `GF`。
- **完全切换产品 (2026-10-18)**: 之前改下拉只换了"生成用"的产品，界面仍显示识别结果。现在
  `POST /api/cards/detect/` 接受可选 `product`：传了就用该产品的 parser 重新提取(草稿仅内部可用)；
  前端产品下拉 `@change` 会重新识别，产品标识/卡片字段随所选产品刷新。显示也改为所选产品的名称+代号。

### 11.7 公司分组 + 独立公司管理页 (2026-10-18)
- 「保险图文卡 → 支持的产品」弹窗改为**按公司分组**显示(每组一个小表, 保留公司筛选 + 搜索 + 计数)。
- 新增独立页 **`/companies` 保险公司管理**(列表/新增/编辑/删除; 代号唯一, 编辑时代号不可改)：
  - 前端 `views/system/companies/index.vue`(+api); 超管控制台 wrapper `views/admin/companies/index.vue`。
  - 菜单: 内部侧边栏「保险公司」(在卡片模板之后) + 超管控制台「保险公司」; `init_card_menu` 已创建
    `/companies` 菜单并授权 internal; 路由 `/admin/companies`(静态)。
- 已验证: zmc web_router 含 /cards、/cardTemplates、/companies; 前端全部编译 200。

### 11.8 多公司视觉：PRU 主题 + 封面布局 (L1/L2 已做, L3 TODO) — 2026-12-09
**背景**: 所有产品共用 `yf-cream` + 同一个 `hero` 楔形布局, 视觉太「单一」。为 PRU HK「信守明天 TRST」扩展。
- **L1 主题 (已做, 纯数据)**: `skill/assets/llm-themes.json` 新增 `pru-red` (品牌红 `#ED1A2D`, 深绿封面带
  `#0E3B2E`); `render_llm.theme_css` 白名单加 `cover-band`; 渠道生成页主题下拉 + 卡片模板编辑器新增主题选择。
  - 主题优先级: 生成时手选 `--theme` > 模板 `meta.theme` > `yf-cream` (`render_cards` 已支持回退);
    生成页主题下拉默认空 = 跟随模板。`views.py` 的 `theme` 默认也改为空字符串。
- **L2 封面布局 (已做, 小改代码)**: `template.meta.cover_layout = "pru"` 时 `render_llm.render_hero` 走
  `render_hero_pru()`: 深绿品牌带 + PRUDENTIAL 字标 + 期数徽标 + 大标题 (可多行) + 红色重点条 + 底部实拍图,
  隐藏页脚品牌条、页码移到图片右下角。`build_templated_cards` 把 `meta.cover_layout` 透传到 `cards.json`;
  `template.schema.json` 的 `meta` 加 `cover_layout`; 卡片模板编辑器新增「主题 / 封面布局」下拉。
  - 封面卡可用 bound_data 字段: `brand_en` / `brand_zh` / `badge` / `eyebrow` / `title_lines`(list) / `ribbon` / `hero_image`。
- **用法**: 新建 `trst` 模板 (参考 `bis`) 后, 在卡片模板编辑器选主题「保诚 红」+ 封面布局「PRU 深绿品牌带封面」,
  再填上面 bound_data；预览确认后验证/发布。
- **L3 TODO (公司级设计系统, 未做)**:
  - 目标: `company` (CardCompany.code) → `(theme, cover_layout)` 映射, 所有同公司产品自动继承, 不再逐产品手选。
  - 方案: 在 CardCompany 增加 `theme` / `cover_layout` 字段 (迁移 + 序列化器 + 管理页下拉);
    生成/预览时若模板未显式设置, 则回退到 `company` 的默认值 (`build_templated_cards` / `preview.py` 各一处)。
  - 同时把 `ai_draft.generate_draft` 生成草稿时自动写入 `meta.company`(已支持) → 并带出该公司默认 theme/cover_layout。
  - 注意: `template.schema.json` 的 `meta` 是 `additionalProperties:false`, 新增字段需同步 schema。
  - 验收: 选 PRU → 新草稿自动 `pru-red` + `pru` 封面; YF/AIA 产品维持原样。

### 11.9 PRU 信守明天(TRST) 建议书提取 + trst 产品 (2026-12-09, 已端到端验证)
**背景**: PRU「銷售說明文件」版式与 YF/GF 不同——摘要/受保人资料在 P3，现金价值表 P4「退保價值之説明摘要」，
情景表 P6/P7「不同投資回報下的說明」。原 `extract_proposal.py` 只认 YF/GF 关键字，PRU 会 FAIL。
- **提取适配 (`extract_proposal.py`)**: 新增 `_is_pru_proposal` 检测；`extract_pru_years` / `extract_pru_scenario`
  用 pdfplumber words 的 y 坐标重新聚合成行（`lines` 策略会把多个保单年并成一格且丢年度列）。首页信息对 PRU
  改取第 [1,3] 页。仅命中 PRU 时启用，不影响其它公司。`--detect-only` 对 PRU 多读前 5 页（计划名在 P3），
  否则只读封面会返回 unknown。
- **产品定义（新增）**: `products/trst/{parser.json,template.json}` — 6 列现金价值 + 9/10 列情景表列映射；
  保留 `@ANB NN歲` 年龄行（IRR 用）。模板 `theme=pru-red`、`cover_layout=pru`、`company=PRU`，10 张 llm 卡。
- **小修 (`card_lib.py`)**: `normalize_period` 去掉 `@ANB` 前缀（`@ANB 56歲` → `56岁`）；柱图按金额升序，
  避免「保单年度/岁数」混排挑点导致图上出现假下跌。对本来单调的其它产品是无操作。
- **`init_card_companies`**: SEED / `_infer` 新增 `PRU`。
- **验证**: `refer-09-pdf/trst-proposal.pdf` → 3 个 md + data.json（12 cash / 6 death / 11 scen 行）+
  10 张卡（pru-red 主题 + PRU 深绿封面），letter/essay 在无 DeepSeek 时为空但布局正常；老产品
  （bis/joy/pwl/ci-lite）`--detect-only` 回归正常；`validate_templates.py` 全产品通过。
- **注意**: 只支持原生带文字 PDF；营销册 `trst.pdf` 会被识别为 trst 但没有演示表 → 走「请上传计划书」提示。

### 11.10 部署到服务器 (PRU/trst 这次改动) — 2026-12-09
**改动性质**: 新增 `products/trst/`（纯数据，自动被发现）+ 改 `extract_proposal.py`/`card_lib.py`
（cards 技能脚本）+ `init_card_companies.py`。**无新 pip 依赖、无数据库迁移、无前端改动**（产品下拉通过
`/api/cards/products/` 自动出现 trst）。
在生产机（`/opt/hkins`，venv `/opt/hkins/venv`，user `hkins`）执行：
```bash
cd /opt/hkins && git pull            # 或 rsync 这 4 处改动: products/trst/、3 个 .py
cd /opt/hkins/backend
# 1) 校验产品定义 (可选但建议)
../venv/bin/python dvadmin/cards/skill/scripts/validate_templates.py
# 2) 种入 PRU 公司字典 (幂等; 不跑也能用, 产品会回退显示 brand)
../venv/bin/python manage.py init_card_companies
# 3) 重启 web + cards workers: card_lib/build_templated_cards 被 web 进程内 import,
#    必须重启才吃到新代码; cards 队列跑出图 pipeline 也一并重启最稳。
sudo systemctl restart hkins-web hkins-worker@cards hkins-worker@cards-io
```
**冒烟**:
```bash
# 产品目录应含 trst / company_code=PRU
curl -s https://<域名>/api/cards/products/ -H "Authorization: Bearer <token>" | grep trst
# 建议书识别为 trst (需 token)
#   POST /api/cards/detect/  form: file=<trst-proposal.pdf>  → product=trst, card_count=10
```
**回滚**: `git checkout -- backend/dvadmin/cards/skill/scripts/...` 并删 `products/trst/`，再 `restart` 上述服务。
**注意**: `extract_proposal.py` 是子进程调用、无需重启即可生效；但 web/cards worker 里的 `card_lib` 改动需重启。
不需要 `collectstatic`、不需要 `npm run build`。

### 11.11 修复 AI 草稿生成报 `Expecting value: line 1 column 1` — 2026-12-09
**现象**: 卡片模板 → AI 生成草稿 报 `AI 生成失败: Expecting value: line 1 column 1 (char 0)`。
**根因**: 配置的 `deepseek-flash` 是**推理型**模型，token 先花在 `reasoning_content`；`max_tokens=8000`
对「schema+参考模板+3 段 md」这么大的提示词不够，`content` 返回空串且 `finish_reason=length`。
旧代码在 content 为空时回退用 `reasoning_content`（思维链）去 `json.loads` → 报 char 0。
**修复 (`ai_draft._llm_json`)**: 不再用 reasoning_content 当答案；`content` 为空/被截断时按
`max_tokens ×2` 逐级放大重试（8000→16000→32000，最多 3 档）。已实测：小预算返回空、放大后返回合法 JSON。

**后续 (2026-12-09, 生产 500 internal error)**: 放大重试反而是灾难——推理模型在大提示词下单次 >180s，
把 gunicorn worker 拖到超时 SIGKILL（日志：`httpx … recv` 卡住 → `handle_abort` → `SystemExit:1`
→ `Worker … SIGKILL! Perhaps out of memory?`，请求 `POST /api/cards/admin/products/ai-draft/` 500）。
**最终修复**: `_draft_model()` 对草稿生成**改用非推理模型 `deepseek-chat`**（base 含 deepseek 且模型名含
`flash`/`reason` 时自动切换；可用 `CARDS_DRAFT_MODEL` 覆盖）；单次调用加 `timeout`（默认 150s < gunicorn
180s，超时立即抛出→返回清晰文案而不是被 SIGKILL）。实测 `deepseek-chat` 同任务 ~1.4s 返回合法 JSON。
**部署**: 仅重启 web（`sudo systemctl restart hkins-web`）即可；无迁移/前端改动。若仍超时，再考虑把 AI 草稿
改成 Celery 异步任务（`cards` 队列）。

### 11.12 AI 草稿沿用参考产品样式 / 删除草稿 — 2026-12-09
**现象**: AI 生成的新产品（PRU 计划书）预览却是 YF/AIA 的楔形封面 + 旧文案（如 AIA 的 `环宇盈活 / GlobalFlexi`），
产品还被归到 AIA 公司下。
**根因**: `generate_draft(company_code=...)` 收了这个参数却**没用**；`_merge_template` 只合并 AI 返回的
`meta.brand/footer`，`theme/cover_layout/company` 继续沿用参考模板；AI 也没输出 `plan_short/english_name` 等。
**修复 (`ai_draft.py`, commit 8ce155e)**: 新增 `_COMPANY_PRESETS`（PRU→`pru-red`+`pru`，AIA→`aia-red`，
YF→`yf-cream`）+ `_infer_company`（从计划书/手册/参考品牌关键字推断，PRU 关键字含 保誠/PRUDENTIAL/信守明天/TRST）；
`_apply_company_design` 在 `_merge_template` 之后覆盖 `company/brand/theme/cover_layout`；prompt 要求 copy 必须写
`plan_short/english_name/variant`，避免旧文案残留。未选公司也能自动识别。
**删除草稿**: 产品无 DB、就是一个目录 `backend/dvadmin/cards/skill/products/<pid>/`，没有“删除”按钮；
`rm -rf products/pru-trst` 即从目录消失（下次请求 `/api/cards/products/` 即刷新，无需重启）。要 UI 删除按钮需另加接口+前端。
**部署**: push 后 server `git pull` + `sudo systemctl restart hkins-web`（此改动仅后端）。

### 11.13 PRU IRR 偏高 / ANB 年龄修正 — 2026-12-09
**现象**: PRU（`refer-09-pdf/1.pdf`，40 岁）IRR 卡：56岁 4.92%、96岁 6.76%（超过 6.5%）；年龄显示为 ANB。
**两个根因**:
1. **缴费假设错**: PRU 说明书 p8 明确「年缴模式但**投保时一笔过缴交共五年保费**」，即演示现金价值按 **t0 单笔
   总保费** 计算。旧代码按「每年缴 10,000 共 5 年」→ IRR 偏高（56→6.76）。
2. **ANB 年龄**: PRU 年龄是「翌年岁 ANB」，ANB 96 = 实际 95、ANB 40 = 实际 39；展示/节点应用实际年龄。
**修复（PRU 专属，其它公司不变）**:
- `parser.schema.json` 新增 `age_basis`(actual|ANB) 与 `irr_premium_mode`(annual|lump_sum)；`products/trst/parser.json`
  设 `ANB` + `lump_sum`。
- `extract_templated.py`: `age_basis=ANB` 时 `info.age=ANB-1`（原值留 `age_anb`），并把两配置写进 info。
- `card_lib.irr_pills`: `ANB` 时节点标签/`n` 用 `ANB-1`；`lump_sum` 用 `_irr_single`（t0 投入 `premium_total`）。
- 实测 1.pdf：55岁(ANB56) 4.31%、65岁 5.66%、75岁 5.95%、85岁 6.24%、95岁(ANB96) **6.52%**、100岁 6.63%；
  年龄显示 39（实际）。YF `bis` 回归 age=45、annual、IRR 6.00/6.50 不变。
**部署**: push→server `git pull` + `restart hkins-web`；无迁移/前端改动。注意：hero 大字优先取「100岁 IRR」，
PRU 100岁满期含较高终期红利=6.63%（>6.5），如需用 95岁 6.52% 作主数字要改 `render_irr` 选 pill 规则。
- **当前状态 (2026-12-09)**: commit `3cdd3d1`（该修正，**未 push**）；`8ce155e`（AI 草稿按公司套设计）已推。
- **待办/待定**: ① hero 大字是否改为 95岁 6.52%（当前仍 100岁 6.63%）；② `pru-trst`（AIA 下坏草稿）需 `rm -rf` 删目录；③ 删除草稿可考虑加正式 UI 删除接口。

---

## 12. 基金播报 (refer-04 集成) — 2026-10-18

**目标**: 复用现有港股基金 PocketBase(只读); 渠道在各自页面定义**飞书群**; 系统把每日基金榜单推送给
**全部渠道飞书群**。

**数据源**: 远程 PocketBase `https://hkfundpb.favor100.site`(v0.39, admin 认证走 `_superusers`)。
配置在 `conf/env.py`: `HKFUND_PB_URL / HKFUND_PB_EMAIL / HKFUND_PB_PASSWORD / HKFUND_APP_HOMEPAGE`。
集合: `fund_snapshots`(绩效榜 EG, 22k 行) / `fund_snapshots_volume`(销量榜 VOL)。

**后端 `dvadmin/funds`**(迁移已应用; 已验证真实 PB)
- `pb.py`: PB admin token + `get_records`(只读)。
- `schedule.py`: 移植 daily_feishu 的**每日排期**(周一~周日 + 按 ISO 周轮换主题 W4/W52/W162/YTD_CUM)、
  `latest_lot_number` / `fetch_funds` / `collect_day_funds` / `fmt_fund_block` / `build_message_from_funds` /
  `send_message`。
- 模型: **`ChannelFeishuGroup`**(tenant / name / webhook_url / enabled / remark) — 渠道自建飞书群;
  **`FundBroadcast`**(触发人 / weekday / lot / content / total|ok|fail / status / logs) — 推送历史。
- 接口(挂 `/api/funds/`):
  - 渠道(tenant 用户): `GET/POST /groups/`, `PUT/DELETE /groups/<id>/`(仅本租户; webhook 必须
    `https://open.feishu.cn/` 开头)。
  - 内部/超管: `GET /schedule/`(当日预览: 榜单 + 汇总文案)、`GET/POST /broadcasts/`(历史 / 立即推送)、
    `GET /broadcasts/<id>/`、`GET /qveris-credits/`(Qveris key 余额，见 §13.7)。
- Celery: `dvadmin.funds.broadcast`(**独立 `funds` 队列, -c 1**)→ 读 PB → 生成汇总文案 → **逐个发送**到
  所有启用渠道群(节流 0.35s/群)→ 记录 ok/fail/logs。

**实测**: 周日 → 近3年最佳/最差 Top 8-10(6 只)汇总文案正常; 渠道群增删查正常。

**待完成**
1. 前端: 渠道页 **基金播报**(管理飞书群) + 超管控制台 **基金推送**(预览/立即推送/历史) + 菜单/路由。
2. 每日定时(celery beat / cron)自动推送(默认 08:30 Asia/Shanghai)。
3. (可选 Phase 2) 单基金 **QVeris 分析卡片**(重、耗配额): 现仅推**汇总文案**。

### 12.1 基金播报排期调整 (2026-10-18)
- 用户反馈每日全发信息过载 → 改为:
  - **周一** 本周销量 Top 1-5；**周二** Top 6-10（VOL / 1week）
  - **周三** 年初以来(YTD_CUM) 最佳+最差 Top 1-3（6 只）
  - **周四** 年初以来 最佳+最差 Top 4-7（8 只）
  - **周五** 年初以来 最佳+最差 Top 8-10（6 只）
  - **周六/周日 不推送**
- `schedule.build_schedule` / `weekday_desc` 已更新(不再用 4 周主题轮换); `schedule_preview` 增加 `send_today`(weekday<5) 与 `?weekday=` 预览;
  `POST /broadcasts/` 周末拒绝; 任务使用 `FundBroadcast.weekday`。
- 新增 `manage.py funds_daily`(默认今天, 周末跳过; `--weekday/--force` 测试) 入队 `funds` 队列。
  **服务器 cron**: `30 8 * * 1-5 cd <backend> && ../venv/bin/python manage.py funds_daily`。
- 实测(真实 PB): Mon/Tue VOL 5 只; Wed/Thu/Fri YTD 6/8/6 只; Sat/Sun send_today=false、funds=0。

### 12.2 基金播报前端 (2026-10-18)
- 渠道页 **`/funds` 「基金播报」**(`views/system/funds/`): 管理飞书群(群名/Webhook/启用/备注; Webhook 必须
  `open.feishu.cn`); 菜单 `/funds` 已授权租户角色(MENU_BASE_PATHS += /funds, init_fund_menu + init_tenant_menus),
  侧边栏「基金播报」在「保险图文卡」之后(有 tenant 的用户可见)。
- 超管控制台 **`/admin/funds` 「基金推送」**(`views/admin/funds/`): 当日预览(星期/批次/只数/目标群数 + 汇总文案)、
  **立即推送**(周末禁用/后端拒绝)、推送历史 + 详情(内容/失败日志); 路由 + 控制台菜单 + i18n 已加。
- **重启 funds worker 才生效**: 改 schedule.py/tasks.py 后必须重启 `-Q funds` worker(本次实测: 旧 worker 仍用旧
  排期→已重启)。已实测新排期: weekday=0 → 周一「本周销售量 Top 1-5」内容正确; 历史记录成功(0 群时 ok 0/0)。
- 部署(cron 方案 A): worker `celery -A application worker -Q funds -c 1`; cron `30 8 * * 1-5` 跑 `manage.py funds_daily`。

### 12.3 新闻播报 + 新闻源 (refer-05 集成) — 2026-10-18
- **新闻源**: 模型 **`NewsSource`**(name / kind=builtin|rss / value=键名或RSS地址 / keywords / limit / enabled / sort);
  `manage.py init_news_sources` 默认种入 华尔街见闻/36氪/腾讯/Hacker News。超管控制台 **新闻源** 页增删改。
  **加新闻源 = 填一个 RSS 地址**(无需改代码); 内置源直接选键名。
- **抓取**: vendored `dvadmin/funds/news_fetch/{fetch_news.py,rss_parser.py}`(bs4); builtin 用子进程
  `fetch_news.py --source KEY --limit N --no-save` 取 JSON; RSS 用 `rss_parser.fetch_rss_feed`。多源去重。
- **简报**: DeepSeek(litellm, json_object) 生成 `{title, summary}`，summary 为【美股】【A股】【三件事】【一句话】
  结构(与你 refer-05 截图一致)，只用新闻事实、不编造。
- **发送**: 飞书**互动卡片**(header 蓝 + lark_md 简报 + note 来源/时间)，**无 PNG 卡片/按钮**; 发到**全部渠道启用飞书群**
  (复用 `ChannelFeishuGroup`)，`dvadmin.funds.broadcast_news` 在独立 **news** 队列。
- **接口**(`/api/funds/`): `GET/POST /news-sources/`、`PUT/DELETE /news-sources/<id>/`、
  `GET /news/preview/`(抓取+AI, 10-30s)、`GET/POST /news/broadcasts/`、`GET /news/broadcasts/<id>/`。
- **记录**: `FundBroadcast` 增加 `kind(fund|news)` / `edition` / `title`; 基金历史只筛 kind=fund。
- **前端**: 超管控制台 **新闻推送**(生成预览 / 立即推送 / 历史+详情) + **新闻源**(CRUD); 路由 `/admin/news`、
  `/admin/newsSources` + 菜单 + i18n。渠道「飞书群播报」页继续管理共用飞书群。
- **命令/排期**: `manage.py news_daily --edition morning|afternoon`。cron(Asia/Shanghai):
  `45 8 * * *` morning、`45 15 * * *` afternoon; 基金 `30 8 * * 1-5 funds_daily`。
- **实测**: 4 源抓 45 条 → DeepSeek 生成标题「AI 杠杆叙事进入信用验证期」+ 简报 → 推送成功(0 群时 0/0)。
- 依赖: `beautifulsoup4`(已加 requirements)。worker: 新增 `-Q news -c 1`(与 funds/proposal/cards 并列)。

## 13. Session summary — 2026-10-16 → 10-18 (refer-02/03/04/05 全部并入)

把 4 个独立小应用并进 hkins（每个都跑通真实数据）：

| 应用 | 章节 | 能力 | 谁可用 |
|---|---|---|---|
| refer-02 计划书生成 | §10 | 自然语言→YF 门户自动出单(Playwright)+PDF | **仅 internal/超管** |
| refer-03 保险图文卡 | §11 | 计划书 PDF→AI 生成文案→渲染 9-12 张卡片 | 渠道 + internal |
| refer-04 基金播报 | §12 | 港股基金 PocketBase→每日榜单→飞书群 | 渠道(收) / internal(推) |
| refer-05 新闻播报 | §12.3 | 新闻源→AI 简报→飞书群 | 渠道(收) / internal(推) |

**新增 Django app**: `dvadmin/rag`(§9.15, KB) · `dvadmin/proposal`(§10) · `dvadmin/cards`(§11) · `dvadmin/funds`(§12)。
**关键模型**: InsurerPortal/ProposalJob · CardJob/CardCompany · ChannelFeishuGroup/FundBroadcast/NewsSource · internal 角色。
**Celery 队列**(每个独立 worker): `proposal` · `cards`(出图) + `cards-io`(COS 归档) · `funds` · `news` · 默认。

**当前运行态(本沙箱)**: backend `:8000`(ASGI/runserver) · frontend `:8080`(vite) ·
Postgres/Redis 走 Docker(`dvadmin-pg`→:5433 postgres/DVADMIN3、`dvadmin-redis`→:6379 需 `CONFIG SET requirepass DVADMIN3`) ·
Celery workers: `-Q proposal/cards/cards-io/funds/news` + 默认队列 · venv `hkins/venv`(Python3.12) · chromium-1228 + Noto CJK 已装。

**部署(腾讯 SG / Ubuntu)要点**:
- 依赖: `req_nodb.txt` + `psycopg2-binary` + `pageindex litellm playwright pymupdf PyYAML pdfplumber Pillow jsonschema beautifulsoup4`。
- 常驻进程: 上述 4 类 celery worker(systemd/supervisor 守护) + 前端构建或 vite。
- cron(Asia/Shanghai): `30 8 * * 1-5` funds_daily · `45 8 * * *` news_daily --edition morning · `45 15 * * *` news_daily --edition afternoon。
- 字体: `fonts-noto-cjk`(卡片/截图); Chromium: `playwright install chromium` + `install-deps`。

**踩过的坑(都已在对应章节记录)**:
- 改 `tasks.py/schedule.py/skills 脚本` 后 **必须重启对应 worker** 才生效(§12.2)。
- 前端 `@click="fn"` 会把事件当参数传入 → 用 `@click="fn()"`(§11.1)。
- 草稿产品在 admin 预览/生成需 `include_drafts`(§11.4/11.6)；模板 schema `additionalProperties:false` 新增字段要同步 schema(§11.5)。
- Django 异步(Playwright loop)里写 ORM 会 `SynchronousOnlyOperation` → 日志走后台线程(§10.1)。
- Vite 日志里的报错可能是**编辑中途的旧日志**，以当前 curl 200 为准。

**MEMORY 文件本身**: 含真实密钥引用(`conf/env.py`、门户密码在 DB) — 上线前务必迁移到环境变量/加密。

### 13.1 超管概览页改版 (2026-10-18)
- 原「概览」是模板遗留(LINE Bot / 试用·正式客户 / env 配置 / 房源 AI 模型)，已按 hkins 重做：
- 后端 `tenant/dashboard.py DashboardStatView` 扩展返回: 渠道总数/启用/待审核、内部用户、知识库产品、卡片产品(含草稿)、
  保险公司、渠道飞书群、基金/新闻推送次数、新闻源、计划书任务/今日、门户数、`last_fund`/`last_news`(状态/成功数/时间)。
- 前端 `views/admin/dashboard/index.vue` 重写: 10 张统计卡 + **飞书群播报**(基金/新闻最近状态 + 去推送) + **快捷入口**
  (知识库/图文卡/卡片模板/公司/基金/新闻/新闻源/门户/内部用户/渠道审核)；移除 env 配置、房源 AI 配置、旧 LINE 指标。
- 已验证: 接口返回全部新字段; 页面编译 200。

### 13.2 概览页恢复「环境配置 + AI 模型」(2026-10-18)
- 需求: 把 13.1 移除的两个面板加回来，但显示 hkins 真实配置(不是模板的 LINE/Omise)。
- 后端 `tenant/dashboard.py EnvConfigView` 重写，返回 `[{group, items:[{key,label,value}]}]`，分组:
  数据库 / Redis·队列 / 对象存储(COS) / 邮件(SMTP) /
  **AI 模型**(`DEEPSEEK_BASE|MODEL|API_KEY`、`VLLM_BASE|MODEL|API_KEY`、`PI_BASE_URL|PI_CHAT_MODEL|PI_API_KEY`) /
  前端(`FRONTEND_BASE`) / 其他(`APP_NAME`、`HKFUND_PB_URL`)。
- 密钥经 `_mask()` 脱敏(前4****后4)；空值显示「（空）」。接口: `GET /api/tenant/admin/env/`(超管)。
- 前端 `views/admin/dashboard/index.vue`: 环境配置面板过滤掉「AI 模型」组，其余 3 栏网格展示；
  AI 模型面板按前缀拆成 3 张卡: DeepSeek(简报/文案/解析) · 视觉模型(提交前截图核对) · RAG 知识库(PageIndex)。
- 已验证: 接口 code 2000 且 9 组数据/密钥已脱敏；dashboard 组件编译 200。
- 视觉验证(Playwright): 4 个 panel 均渲染 — 飞书群播报 / 快捷入口 / 环境配置(6 组: 数据库、Redis·队列、COS、SMTP、前端、其他) /
  AI 模型(3 卡: DeepSeek、视觉模型、RAG)。
- 注: 本沙箱 superadmin 的密码已被改过，不再等于 MEMORY §5 记录的 `admin123456`；
  做 UI 验证时可用 `RefreshToken.for_user()` 直签 access token 写入 localStorage 绕过登录。

### 13.3 隐藏遗留菜单 房源管理 / LineBot (2026-10-18)
- 两个自定义布局的侧栏菜单都是硬编码数组(不是动态路由):
  - `layout/console/index.vue`: 移除 `/admin/linebot`(LineBot 管理)。
  - `layout/tenant/index.vue`: 移除 `/property`(房源管理) 与 `/linebot`(LineBot)。
- 路由本身仍保留(直接访问 URL 可用)，只是不再出现在侧栏。
- 已验证(Playwright): 超管侧栏 = 概览…新闻源·今日消息·Superadmin·个人中心，无 LineBot；
  渠道侧栏 = 首页·AI 知识库·保险图文卡·飞书群播报·提醒日历·组织架构·群发信息·群文档·变更记录·个人中心，无房源/LineBot。
- 注意: 渠道首页 `views/system/home/index.vue` 仍有跳转 `/property` 的按钮(工作台遗留)，未在本次处理范围。

### 13.4 移除「今日消息」+ 修复「新闻推送」图标 (2026-10-18)
- 「今日消息」(`/admin/today`) 是遗留的 LINE 房源提醒监控页(`/api/notify/today/`，按渠道/房源/Line群/状态)，
  与已隐藏的房源/LineBot 强相关 → 从超管侧栏移除。路由/视图文件暂保留，直接访问 URL 仍可用。
- 「新闻推送」图标空白原因: 侧栏用的 `ele-News` **在 `@element-plus/icons-vue` 中不存在**(只有 `Notification` 等)，
  `<component :is>` 找不到组件就不渲染。改为 `ele-Notification`，共 3 处:
  `layout/console/index.vue` 新闻推送、`views/admin/dashboard/index.vue` 新闻播报面板 + 快捷入口。
- 小技巧: 校验图标名可 `node -e` 载入 icons-vue，对所有 `icon: 'ele-X'` / `<ele-X>` 检查 `k in icons`。
- 已验证(Playwright): 超管侧栏不再有今日消息，新闻推送项含 1 个 svg 图标；两文件编译 200。

### 13.5 超管侧栏再调整 (2026-10-18)
- 新顺序: 概览 · 渠道管理 · 渠道审核 · 知识库管理 · **保险公司系统** · **保险图文卡** ·
  **图文卡-模板** · **图文卡-公司** · 新闻源 · 新闻推送 · 基金推送 · Superadmin · 内部用户 · 个人中心。
- 重命名(仅显示文案, i18n `i18n/pages/consoleLayout/{zh-cn,en}.ts`):
  `portals` 保险公司门户→**保险公司系统** · `cardTemplates` 卡片模板→**图文卡-模板** ·
  `companies` 保险公司→**图文卡-公司** (en: Insurer Systems / Card Templates / Card Companies)。
- 移动: `cards` 在 `cardTemplates` 之前；`internalUsers` 移到 Superadmin 之后、个人中心之前；
  推送三项改为 新闻源→新闻推送→基金推送。
- 已验证(Playwright): 侧栏 14 项顺序与命名全部正确；编译 200。

### 13.6 超管概览页细节打磨 (2026-10-18)
- **快捷入口**与侧栏命名/顺序对齐: 渠道审核 · 知识库管理 · 保险公司系统 · 保险图文卡 · 图文卡-模板 ·
  图文卡-公司 · 新闻源 · 新闻推送 · 基金推送 · 内部用户 (旧名 卡片模板/保险公司/保险公司门户 已清理)。
- **统计卡网格**改为固定 5 列(1920 下两行各 5 个，无空位)；响应式 1400→4 列、1100→3、800→2、520→1。
- **飞书群播报**: `total=0` 时不再显示「成功 0/0」，改为「未配置飞书群 · 最近一次 <时间>」。
- 侧栏 `保险公司系统` 图标改 `ele-Connection`(与「图文卡-公司」的 OfficeBuilding 区分)；
  中文 `superadmin` 文案 `Superadmin` → **超级管理** (en 仍为 Superadmin)。
- 已验证(Playwright): 侧栏/快捷入口文案一致，grid 1920=5 列、1280=4 列，播报文案正确；编译 200。
- (2026-10-19) 概览面板「飞书群播报」改名 **「飞书群推送」**；底部说明改指向渠道页「基金播报」（渠道侧栏 i18n 仍是「飞书群播报」，未改）。

### 13.7 Qveris API 额度展示 (2026-10-18)
- 数据源: PocketBase `https://hkfundpb.favor100.site` 的 **`qveris_keys`** 集合(12 个 key:
  `key_env` / `login_name` / `api_key` / `masked_key` / `remain_credit`)。基金分析用 qveris.ai，
  key 用尽需更换；**`remain_credit` 仅在上次分析任务后更新**。
- 后端: `pb.get_qveris_keys()`(只返回 masked_key + 余额，按余额升序) +
  `GET /api/funds/qveris-credits/`(`InternalPermission`)；`django.core.cache` 缓存 **300s**，
  `?refresh=1` 强制刷新；返回 `{fetched_at,count,total,lowest,items}`。
- 前端:
  - 超管概览新增 **「Qveris API 额度」** 面板: 状态 tag(正常/偏低 <150/紧张 <50) + 合计 + key 数 + 最低 + 更新于。
  - 超管 **基金推送** 页顶部新增明细表: 登录名 / Env 变量 / 脱敏 Key / 剩余额度 / 状态(按余额升序) + 刷新按钮。
  - 渠道端不展示额度(渠道只管理自己的飞书群)。
- 验证: 接口 code 2000，total 8152.64 / 12 keys / 最低 521.98；缓存命中时间戳一致，refresh 更新；
  UI 两处均渲染正常。
- 小坑: 本项目 `USE_TZ=False`，不要用 `timezone.localtime()`(无参会因 naive datetime 报错)，用 `datetime.now()`。
- 位置: 概览页面板置于最后(飞书群播报 → 快捷入口 → env → AI 模型 → **Qveris**)；
  基金推送页也置于最后(推送预览 → 推送历史 → **Qveris**)。

### 13.8 新闻卡片: 文字版/详细版 HTML 上传 COS (2026-10-19)
- 需求: 去除「查看资讯大图」，保留 **「📄 阅读文字版」「📋 阅读详细版」** 两个按钮(来自 refer-05 卡片设计)。
- COS: `dvadmin/cards/cos.py` 增加 prefix 覆盖参数与 `public_url(full_key)`
  (优先 `COS_PUBLIC_BASE`，否则 `https://<bucket>.cos.<region>.myqcloud.com/<key>`)。
  桶 `pronotify-1304214433` 已验证 **公共读**。
- 配置(`conf/env.py`): `NEWS_COS_PREFIX='news/'`、可选 `COS_PUBLIC_BASE=''`(CDN/CNAME)。
- `dvadmin/funds/news.py` 新增:
  - `render_brief_html(...)` 文字版 = 标题 + 摘要分段。
  - `render_report_html(...)` 详细版 = 摘要 + 按来源分组的全部条目(标题/时间/摘要/原文链接)。
  - `publish_html(...)` 上传 `news/<date>/<edition>/{brief,report}.html`，返回公开 URL。
  - `build_card(..., brief_url, report_url)` 追加 action 块(仅这两个按钮；无图片按钮)。
  - 所有外部文本经 `html.escape`、链接仅允许 http(s) → 防 XSS。
- `tasks.py broadcast_news`: 生成简报后渲染→上传→带 URL 建卡片；上传失败仅告警，卡片照发(无按钮)。
- 前端 `views/admin/news/index.vue` 顶部提示更新(说明两个按钮 + COS)。
- 实测(2026-10-19): 真机跑通 `news_broadcasts` #6 → **3/3 群成功**，两张 HTML 均 200 可匿名访问:
  `.../news/2026-10-19/manual/brief.html`、`.../report.html`。
- 注意: 改动后**重启 `-Q news` worker** 才生效(已重启)；`env.py` 改动需重启后端。
- refer-05 独立小应用未改(仍是 3 按钮版)；如需同步可另做。

### 13.9 新闻文字版改为“详细 brief” + 修复 Feishu 下载 (2026-10-19)
- (1) **打开即下载 → 直接阅读**: COS 上传时显式设置
  `ContentType='text/html; charset=utf-8'` + `ContentDisposition='inline'`
  (`cards/cos.py upload_bytes/upload_file` 新增 `disposition` 参数)。
  已确认响应头 `Content-Disposition: inline`；若 Feishu/浏览器仍缓存旧响应，重新点一次或换新 URL。
- (2) **文字版不再是飞书摘要的复制**: `news._BRIEF_PROMPT` 改为一次 LLM 调用同时产出
  `{title, summary, brief_md}`，其中 `brief_md` 为 1200-1600 字详细 markdown:
  一句话定调 → 一、隔夜美股与全球宏观 → 二、A股/港股/国内财经 → 三、加密/其他 →
  📌 关键数字表 → ⚠️ 风险点 → 🎯 Takeaway（每条要点带来源链接）。`max_tokens=4000`。
- 新增依赖 **`markdown==3.11.1`**（已写入 `req_nodb.txt`），`render_brief_html` 用
  `extensions=["extra","tables","fenced_code","sane_lists","nl2br"]` 渲染；渲染前把 `<` 转义，
  防止新闻标题注入原生 HTML。若 LLM 未给 `brief_md`，自动退化为摘要分段页。
- 详细版(report.html) 保持: 摘要 + 按来源分组的全部条目(标题/时间/摘要/原文链接)。
- 实测(2026-10-19 #7): 3/3 群成功；brief.html 8,128B，含 `一、隔夜美股…`/关键数字表/风险点/Takeaway；
  两个 HTML 均为 `text/html; charset=utf-8 | inline`。
- 改动部署注意: 需重启 `-Q news` worker（已重启）；新环境需 `pip install markdown`。

### 13.10 关键坑: 腾讯 COS 默认域名对 HTML 强制下载 (2026-10-19)
- 现象: 飞书卡片点「阅读文字版/详细版」→ 浏览器直接**下载**而不是打开。
- 根因: 腾讯 COS **默认域名**(`<bucket>.cos.<region>.myqcloud.com` 及 `cos-website` 站点域名)
  对 HTML 类对象返回 `x-cos-force-download: true` + `Content-Disposition: attachment`，
  **无视**对象上的 `Content-Disposition: inline`。实测: 无扩展名+text/html、.html+text/plain、
  .xhtml、.htm 全部强制下载。开启静态网站托管也无效。→ 只有**自定义域名/CNAME** 才不受限。
- 解决方案(已实现, 默认方案B):
  - 方案A(推荐生产): 给桶绑定自定义域名(如 `files.favor100.site` CNAME→COS)，
    把域名填到 `COS_PUBLIC_BASE`，则按钮直连 COS(走 CDN，最省后端)。
  - 方案B(默认，开箱即用): 新增 `NEWS_HTML_BASE`，由后端公开端点直出 HTML:
    `GET /api/funds/news/html/<date>/<edition>/<brief|report>` (无需登录, `text/html; charset=utf-8` + `inline`)。
    实现: `views.news_html` 先读本地 `NEWS_DATA_DIR`(默认 `backend/news_data/<date>/<edition>/*.html`)，
    没有则回源 COS 下载；`news.publish_html` 现在**本地存一份 + 上传 COS 归档**，
    URL 逻辑: 有 `COS_PUBLIC_BASE` → 直连 COS；否则用 `NEWS_HTML_BASE` 拼后端端点。
  - `COS_PUBLIC_BASE=''` + `NEWS_HTML_BASE='http://127.0.0.1:8000'`(生产改成经 nginx 反代 /api 的公网域名)。
  - 端点做路径白名单(正则校验 date/edition, kind∈brief|report)，避免任意对象读取。
- 实测(#8): 3/3 群成功；两个端点 GET 200 / `text/html; charset=utf-8` / `inline`；
  Chromium 打开为页面而非下载；worker 日志输出 `[NEWS] html links: ...`。

### 13.11 文字版排版对齐原版 + 来源子项修复 (2026-10-19)
- 排版: `news._HTML_CSS` 改为**照搬 refer-05 `md_brief._HTML_TEMPLATE` 的 CSS**
  (h1 32px/300 + 3px 蓝下框线；h2 左侧 4px 蓝竖条；blockquote 灰底蓝左条；
  `ul ul li` 子项 = 13px 斜体灰 → 用于「来源」行；表格/`hr`/`.meta`/`.footer` 同原版)。
- 「来源」渲染修复: 新增 `news._fix_list_indent(md)`，在 markdown 渲染前把列表缩进
  归一化为 **4 空格/级**（LLM 常只给 2 空格，`sane_lists` 会当成同级 → 变成平铺 `• 来源`），
  并在同一条要点内**按来源名去重**（忽略 URL），避免重复「来源: 华尔街见闻 × N」。
- prompt 同步收紧: 来源子项必须 4 空格缩进、`- 来源: [来源名](url)`、多个来源各占一行、必须带链接。
- 实测(2026-10-19 手动代本次，未再群发): 来源行 33→18，无相邻重复；页面样式与原版一致
  (h2 竖条 / blockquote / 斜体灰来源子项)；Chromium 截图核对通过。
- 备注: 当日 `news/2026-10-19/manual/{brief,report}` 已用新代码重渲染覆盖(仅本地+COS 归档，未发群)。

### 13.12 修: 加新闻源后预览报 JSONDecodeError (2026-10-19)
- 现象: 新增 MarketWatch RSS(`feeds.content.dowjones.io/public/rss/mw_topstories`) 后点「生成新闻简报」→
  `生成新闻简报失败: Expecting value: line 1 column 1 (char 0)`。
- 根因: 之前一次 LLM 调用同时产出 `title+summary+brief_md`(max_tokens=4000)，加了第 5 个源后
  输出变长，deepseek-flash 返回**空内容** → `json.loads("")` 报该错(日志有 `[NEWS] LLM returned empty content`)。
- 修复: `synthesize` 拆成**两次调用** —
  1) `_SUMMARY_PROMPT` 出 `{title,summary}`(max_tokens=2000，稳定)；
  2) `_BRIEF_MD_PROMPT` 单独出 `{brief_md}`(max_tokens=4000)。
  第 2 步失败只 `logger.warning` 并把 `brief_md` 置空(文字版页面退化为摘要分段)，**预览/推送不再失败**。
- `_llm_json` 增加空响应检测 + `finish_reason/usage` 日志，便于排查。
- 实测: 5 源(45 条) 预览 code 2000，title「AI 交易动荡与内需分化并存」，brief_md ~3.9k 字。
- 改动后需**重启 `-Q news` worker**(已重启)。RSS 源显示名取的是 feed 自带标题(此处为 `Dowjones`)。

### 13.13 基金推送: 漂亮汇总卡 + 单基金深度分析卡 (2026-10-19)
- **(A) 汇总消息改成飞书卡片**(原来纯文本 `~~~~~~~~~` 分隔):
  `schedule.build_fund_card(lot, weekday, funds)` — header(`template=turquoise`)`【今日基金榜单 · <lot>】<weekday> <desc>` +
  每只基金一个 `div`(**标题，名次** / 产品名 / 回报率) + note「更多基金信息请访问 <首页>」；
  `schedule.send_card()` 发送。`build_message_from_funds()` 文本仅存 DB `content`。实测 #11 → 3/3 群。
- **(B) 单基金深度分析**(移植 refer-04): 新文件
  - `dvadmin/funds/holdings.py` — 抓基金 factsheet PDF(pdfplumber) → DeepSeek 抽 Top N 持仓(带 hash 缓存)。实测: Barings Korea 10 条持仓正确。
  - `dvadmin/funds/analysis.py` — `qveris_analyze()`(qveris 0.8.0 Agent + DeepSeek，`PB qveris_keys` 取余额最高的 key)、
    `render_report_html()`(Swiss 风格)、`publish_report()`(本地 `backend/fund_reports/<lot>/…` + COS `reports/` 归档)、
    `build_analysis_card()`(turquoise header + 「查看完整分析」「基金简报」两按钮 + note)。
  - 报告 HTML 经后端公开端点 `GET /api/funds/report/<lot>/<name>` 直出(同 §13.10，COS 默认域名强制下载)。
- 触发: `POST /api/funds/analysis/`(内部/超管) → `FundBroadcast(kind="analysis")` → Celery 队列 **`fund-analysis`**
  (`tasks.broadcast_fund_analysis`)，每只基金间隔 `FUND_ANALYSIS_INTERVAL`(默认 20s) 避免 QVeris 429；
  单只失败只记 logs，不影响其它。`kind` 字段 8→16(迁移 `0003`)。
- 前端 `views/admin/funds/index.vue`: 新增 **「生成分析卡片」** 按钮 + **深度分析历史** 表格；
  `api.ts` 加 `createFundAnalysis/listFundAnalysis`。
- 新增依赖: `qveris==0.8.0`(已写入 req_nodb.txt)；`markdown` 已在 §13.9 装。
- 新增 Celery worker: **`-Q fund-analysis -c 1`**(启动方式同其它: `setsid ../venv/bin/celery -A application worker -Q fund-analysis -c 1 -l info > /tmp/hkins_fund_analysis_worker.log 2>&1 < /dev/null &`)。
- 实测: 单基金全链路 ~65s，产出 3.5k 字分析(含实时行情/新闻引用)，报告 11.7k HTML 可匿名 200/inline；
  QVeris 消耗 1 次额度(PB `remain_credit` 由对方进程更新，我们只读)。
- 备注: 分析正文开头可能有 agent 的中间叙述(如「我先获取…」)；后续可在 `qveris_analyze` 后清洗。
- **踩坑**: 改完 `schedule.py/tasks.py` 一定要**重启 `-Q funds` worker**，否则群里还是旧纯文本格式
  (本次现象: 卡片改完仍收到 `~~~~~` 文本)。重启后 worker 日志会打印 `[FUNDS] summary card broadcast <id>: x/y ok` 作为确认。
- **踩坑2**: `-Q fund-analysis` worker 必须在 `tasks.broadcast_fund_analysis` **定义之后**启动，否则 Worker 注册表里
  没有该任务(启动日志的任务清单可核对 `dvadmin.funds.analyze_funds`)，任务会一直 queued/或点击无记录。
- 实测(job #15, 周一 5 只 × 3 群): `succeeded`，**15/15**，耗时约 8 分钟(每只约 65s + 20s 间隔)。
- `qveris_analyze` 之后加了 `_strip_preamble()`: 去掉正文开头 agent 的中间叙述(如「我先获取…」)，
  从第一个 markdown 标题/引用行开始。

### 13.14 AI 提示词可在后台配置 (2026-10-19)
- 新增模型 `AiPrompt`(表 `dvadmin_ai_prompt`, 迁移 `0004`) + `dvadmin/funds/prompts.py`:
  `PROMPT_META` 注册表 + `get_prompt(key, default)`(DB 非空覆盖，否则用代码默认值)。
- 可配置项(4 个):
  `fund_analysis.system`(QVeris 主提示词)、`fund_analysis.live_data`(实时数据 system prompt)、
  `news.summary`(飞书摘要, 需保留 `{news_json}`)、`news.brief_md`(详细文字版, 需保留 `{news_json}`/`{date}`)。
- `analysis.qveris_analyze()` 与 `news.synthesize()` 改为运行时从 DB 读取提示词 → **改完下次运行即生效，无需重启 worker**。
- 接口(内部/超管): `GET /api/funds/prompts/`、`PUT /api/funds/prompts/<key>/`、`POST /api/funds/prompts/<key>/reset/`。
- 前端新增页 `views/admin/prompts/index.vue`(`/admin/prompts`, 侧栏「AI 提示词」，在「基金推送」之后):
  每条提示词一个卡片(textarea + 保存 + 恢复默认，标签 自定义/默认)。
- 已验证: 4 条提示词加载正常；PUT 后 `get_prompt` 立即返回自定义值，reset 后回默认；侧栏/页面渲染正常。
- 设计取舍: 放在**独立页面**而不是 概览(dashboard) —— 长文本编辑不适合塞在概览里。

### 13.15 自动化推送: 系统 cron + systemd workers (2026-10-19)
- 原理: **cron 只负责“入队”**(跑 `manage.py` 命令 → Celery `apply_async`)，真正发送靠**常驻 Celery worker**。
  所以生产必须把 worker 做成 **systemd 服务**(不是终端里 `setsid` 手动跑)。
- 管理命令(都是“建 `FundBroadcast` 记录 + 入队”，周末自动跳过):
  - `funds_daily [--weekday N] [--force]` → 队列 `funds`(汇总卡)。
  - `funds_analysis [--weekday N] [--force]` → 队列 `fund-analysis`(逐只深度分析卡，**本次新增**)。
  - `news_daily --edition morning|afternoon` → 队列 `news`。
- systemd 模板 `/etc/systemd/system/hkins-worker@.service`(`%i` = 队列名):
  ```
  [Unit] Description=hkins celery worker (%i)  After=network.target redis-server.service
  [Service]
  User=hkins
  WorkingDirectory=/opt/hkins/backend
  Environment=DJANGO_SETTINGS_MODULE=application.settings
  ExecStart=/opt/hkins/venv/bin/celery -A application worker -Q %i -c 1 -l info
  Restart=always  RestartSec=5
  [Install] WantedBy=multi-user.target
  ```
  启用: `systemctl enable --now hkins-worker@funds hkins-worker@news hkins-worker@fund-analysis
  hkins-worker@cards hkins-worker@cards-io hkins-worker@proposal`(cards-io 要 `-c 2`，可单独写 unit)。
- crontab(`crontab -e`; 时区用 `CRON_TZ=Asia/Hong_Kong` 或 `timedatectl set-timezone Asia/Hong_Kong`):
  ```
  CRON_TZ=Asia/Hong_Kong
  30 8  * * 1-5  cd /opt/hkins/backend && /opt/hkins/venv/bin/python manage.py funds_daily     >> /var/log/hkins/cron.log 2>&1
  45 8  * * *    cd /opt/hkins/backend && /opt/hkins/venv/bin/python manage.py news_daily --edition morning   >> /var/log/hkins/cron.log 2>&1
  45 8  * * 1-5  cd /opt/hkins/backend && /opt/hkins/venv/bin/python manage.py funds_analysis  >> /var/log/hkins/cron.log 2>&1
  45 15 * * *    cd /opt/hkins/backend && /opt/hkins/venv/bin/python manage.py news_daily --edition afternoon >> /var/log/hkins/cron.log 2>&1
  ```
  (`manage.py` 自带 `DJANGO_SETTINGS_MODULE` 默认值，无需再 export；cron 环境极简，务必用绝对路径。)
- 可选: `flock -n /tmp/hkins-funds.lock ...` 防重叠；深度分析较慢(5 只≈8 分钟)，避免与下一个 job 撞。
- Celery Beat 也可(替代 cron)，但本项目沿用 cron 更直观。
- **文件已生成**: `hkins/deploy/`
  - `deploy/install.sh`(root 运行: 渲染/安装 systemd + `/etc/cron.d/hkins`，启用 funds/news/fund-analysis/cards/cards-io/proposal + web)
  - `deploy/systemd/hkins-worker@.service`(模板, `%i`=队列; `CONCURRENCY` 可由 `/etc/hkins/worker-<queue>.env` 覆盖)
  - `deploy/systemd/hkins-web.service`(gunicorn 127.0.0.1:8000)
  - `deploy/cron/hkins.cron`(08:30 funds_daily / 08:45 funds_analysis / 08:45+15:45 news_daily)
  - `deploy/scripts/run_manage.sh`、`deploy/README.md`(安装/测试/nginx/时区/踩坑)
  - 用法: `cd /opt/hkins/deploy && sudo APP_DIR=/opt/hkins APP_USER=hkins ./install.sh`

### 13.16 内部/渠道用户界面清理 (2026-10-19)
- **侧栏**(`layout/tenant/index.vue`)移除 hkins 无关项: `提醒日历 / 组织架构 / 群发信息 / 群文档 / 变更记录`
  (路由仍在，只是不显示)；删除 `isTenantManager`。
  现在:
  - 渠道用户: 首页 · AI 知识库 · 保险图文卡 · 飞书群推送 · 个人中心
  - 内部用户: 首页 · AI 知识库 · 计划书生成 · 图文卡-模板 · 图文卡-公司 · 保险图文卡 · 飞书群推送 · 个人中心
- **文案对齐超管**: `tenantLayout` i18n: `飞书群播报→飞书群推送`、`卡片模板→图文卡-模板`、`保险公司→图文卡-公司`
  (en: Fund Broadcast / Card Templates / Card Companies)。
- **重写工作台** `views/system/home/index.vue`: 删掉房源统计、未来3天提醒、30天到期、Google 日历、
  落款签名、推荐码/链接、最近更新房源等全部遗留块；改为「工作台」欢迎语 + 快捷入口卡片
  (AI 知识库 / [内部: 计划书生成·图文卡-模板·图文卡-公司] / 保险图文卡 / 飞书群推送 / 个人中心) + 提示。
- 验证(Playwright): 内部用户(`zmc@med160.com`, tenant_manager+internal) 与渠道用户(`tprice@163.com`) 侧栏/快捷卡均正确；
  `home`/`tenant` 编译 200。
- 说明: `/calendar`、`/org`、`/broadcast`、`/groupdoc`、`/changelog` 仅隐藏，直达 URL 仍可用。
- 补充: **`组织架构`(`/org`) 已恢复**，仅对 `tenant_manager` 显示(渠道经理需要它创建员工账号)，
  不论是否 internal；侧栏位置在「飞书群推送」之后，工作台也加了对应快捷卡。

### 13.17 飞书群推送: 仅渠道经理可用 (2026-10-19)
- `tenantLayout` 侧栏: **`/funds` 与 `/org` 都只在 `tenant_manager` 时显示**(渠道普通员工看不到)。
  工作台快捷卡同样按角色: 员工只有 AI 知识库 / 保险图文卡 / 个人中心。
- 后端: `funds/views.py` 用新的 **`ChannelManagerPermission`** 保护 `groups` / `group_detail`
  (渠道群的新增/编辑/删除/查询): `is_superuser` 或拥有 `tenant_manager` 角色且属于某渠道; 否则返回
  `code=4000 需要渠道管理员(tenant_manager)`。`tenant_emp` 已实测被拒绝。
- 文案: 渠道页标题 `基金播报` → **`飞书群列表`**；hint 里误显示的 `**…**` 改为 `<b>` 加粗。
- 验证(Playwright): 员工侧栏无飞书群推送、经理有；页面标题正确；API: manager/superadmin=2000，tenant_emp=4000。

### 13.18 AI 文件分析(docai): 移植 refer-06 (2026-10-20)
- 需求: 内部/渠道用户上传 **PDF 或图片**，后端用 **QVeris + DeepSeek** 分析，
  生成 HTML 报告并**发送到指定邮箱**；超管在控制台配置哪些角色可用。
- 后端新 app **`dvadmin/docai/`**:
  - `models.py`: `DocAiSetting`(单例开关 allow_internal/manager/member) + `DocAiJob`
    (kind/filename/file_path/email/status/step/prompt/content_text/analysis/report_html/error/duration_ms)；
    迁移 **`docai/0001_initial`** 已应用。
  - `permissions.py`: `access_info(user)` → `{allowed,reason,tier}`；超管始终允许；
    internal / tenant_manager / 有 tenant_id 的成员分别受开关控制；`DocAiPermission` 用于上传/历史接口。
  - `services.py`: `detect_kind`(魔数)、`extract_pdf_text`(PyMuPDF，上限 6 万字)、
    `extract_image_markdown`(PIL 压缩到最长边 1568 + Qwen3-VL 转 Markdown，VLLM_* 配置)、
    `render_report_html`(自包含 CSS，正文 markdown + 原文折叠块) 、`send_report_email`(Django SMTP，
    支持逗号/分号分隔多个收件人)。
  - `tasks.py`: Celery **`dvadmin.docai.run`**，队列 **`docai`**；流程
    解析文件 → 可选抽取基金持仓(`funds.holdings.extract_top_holdings`) → `qveris_run`
    → 渲染 HTML → 发邮件；每步更新 `step`，失败写 `error`。
  - `views.py` + `urls.py`：
    `GET /api/docai/access/`(登录即可)、`GET|PUT /api/docai/settings/`(仅超管)、
    `POST /api/docai/analyze/`(multipart: file + email)、`GET /api/docai/jobs/`(普通用户只看自己，超管看全部)、
    `GET /api/docai/jobs/<id>/`、`GET /api/docai/jobs/<id>/report/`(HTML 直出，支持 `?token=<JWT>`)。
    文件上限 30MB，只接受 PDF/PNG/JPEG/GIF/WebP/BMP，存 `backend/docai_data/<job_id>/`。
  - `management/commands/init_docai_menu.py`: 幂等创建 `/docai` 菜单(组件 `system/docai/index`，id=38)
    并授权给 internal + tenant_manager/supervisor/emp(按租户各一份)。
- **QVeris runner 重构**: `funds/analysis.py` 新增 **`qveris_run(info, prompt, system_prompt, model, temperature)`**，
  基金分析和 docai 共用；`qveris_analyze` 改为调用它。仍从 PB `qveris_keys` 取 key、DeepSeek 做 LLM、`_strip_preamble` 清洗。
- **提示词可配置**(`funds/prompts.py` 新增 3 个 key，共 7 个)：
  `docai.pdf` / `docai.image` / `docai.live_data`；后台「AI 提示词」页修改后**下次任务生效，无需重启 worker**。
- 前端:
  - 新页面 `web/src/views/system/docai/index.vue`(`/docai`) + `api.ts`: 拖拽上传、收件邮箱、
    开始分析、2.5s 轮询当前任务、成功后可「查看报告」(带 token 新窗口)、最近 50 条历史。
  - `layout/tenant/index.vue`: `getDocAiAccess()` 成功才显示侧栏「AI 文件分析」；
    工作台 `views/system/home/index.vue` 同步显示快捷卡。
  - 超管控制台 `views/admin/dashboard/index.vue`: 新增「AI 文件分析权限」面板(3 个开关 + 保存)，
    `dashboard/api.ts` 增加 get/updateDocAiSettings。
   - i18n: `tenantLayout.menu.docai` 中/英文案已加。
   - 超管控制台也加入口: 路由 **`/admin/docai`**(复用 `system/docai/index.vue`) +
     `layout/console/index.vue` 侧栏「AI 文件分析」(在「AI 提示词」之前) +
     `consoleLayout.menu.docai` 中/英 i18n。
- 配置: `conf/env.py` `DOCAI_DATA_DIR=''`(默认 `backend/docai_data`)、`DOCAI_MAX_MB=30`；
  复用 `SMTP_*` 与 `VLLM_*`。新增 Celery worker: **`-Q docai -c 1`**
  (`setsid ../venv/bin/celery -A application worker -Q docai -c 1 -l info > /tmp/hkins_docai_worker.log 2>&1 < /dev/null &`)。
- 实测(2026-10-20):
  - 权限 API: superadmin=superadmin / zmc(internal) / tprice(manager) / wanglimin(member) 均 `allowed=true`；
    关闭 allow_member 后 member 立即变 `allowed=false`，恢复后正常；非超管 PUT 返回 400。
  - PDF 任务 #1: 69.7s，content 330 字，analysis 6.4k 字(引用实时行情/新闻)，HTML 12.5k，邮件发送成功。
  - 图片任务 #2: 61.6s(含 Qwen3-VL 识别 ~10s)，analysis 3.8k 字，HTML 8.1k，邮件发送成功。
  - `GET /api/docai/jobs/<id>/report/` 带 token → 200 `text/html; charset=utf-8` + `inline`；无 token → 401。
  - Playwright: 渠道经理/成员侧栏与 `/docai` 页正常(上传/邮箱/历史)；超管 `/admin/dashboard` 权限面板正常。
- 备注:
   - 超管直接访问 `/docai` 仍会被路由守卫重定向到 `/admin/dashboard`(既有设计，非 bug)；
     超管请使用控制台侧栏 **`/admin/docai`** 入口(已加)或直接访问该 URL。
   - 渠道用户入口: 登录后左侧栏 **「AI 文件分析」**(在「AI 知识库」下面)；若看不到，
     确认后台「AI 文件分析权限」对应角色开关已开，并 **Ctrl+Shift+R** 强制刷新。
  - 图片识别走 SiliconFlow Qwen3-VL；PDF 会额外调用一次 DeepSeek 抽持仓(失败不影响主流程)。
  - 一次分析约消耗 **1 QVeris credit**；本次 PDF+图片共用 2。
  - 生产部署: `deploy/install.sh` 的 `QUEUES` 已加 **`docai`**，README 已更新；线上执行
    `sudo APP_DIR=/opt/hkins APP_USER=hkins ./deploy/install.sh`(或单独
    `systemctl enable --now hkins-worker@docai`)后才会处理上传任务。
    首次上线还需 `../venv/bin/python manage.py migrate` 与
    `../venv/bin/python manage.py init_docai_menu`(建菜单/角色授权，幂等)。

### 13.19 AI 文件分析: 前端可自定义 Prompt (2026-10-20)
- 需求: 对齐 refer-06 小应用 —— 上传页提供可折叠「分析 Prompt 设置」，用户可改 PDF/图片两段提示词，
  提交时随文件发送；「恢复默认」回到后台配置的默认值。
- 后端:
  - `GET /api/docai/prompts/`(`DocAiPermission`) 返回当前生效默认值
    `{prompt_pdf, prompt_image}` = DB `AiPrompt` 覆盖值(无则代码默认)。
  - `POST /api/docai/analyze/` 新增表单字段 `prompt_pdf` / `prompt_image`(各截断 12000 字)；
    按后端 `detect_kind()` 选中对应内容写入 `DocAiJob.prompt`。
  - `tasks.run_docai`: **优先用 `job.prompt`**，为空才回退 `prompts.get_prompt("docai.pdf|image")`；
    不再用默认值覆盖用户输入。
- 前端 `views/system/docai/index.vue` + `api.ts`:
  - 上传卡片内新增 `<details class="prompts">`：PDF/图片两个 textarea(加载时预填默认值) +
    「恢复默认」+ 提示「留空使用后台默认；PDF 用左侧，图片用右侧」。
  - `analyzeDoc(file, email, promptPdf, promptImage)` 追加两个 FormData 字段。
  - 进入页面并行调用 `access` + `prompts` + `jobs`；权限不足时不请求 prompts。
- 实测(2026-10-20):
  - `GET /api/docai/prompts/` 经 runserver 返回 200，默认 PDF 228 字 / 图片 227 字。
  - Playwright: 展开后两个 textarea 均有预填值(228/227)，无页面错误。
  - 自定义 Prompt 任务 #4: 79 字提示词("只输出三行…")，7.7s 完成，
    输出严格为三行(基金名/风险/销售建议)，`job.prompt` 保存且未被 worker 覆盖；邮件已发。
   - 任务 #3 为未重启 worker 时的旧代码结果(被默认提示词覆盖)，#4 为修复后验证。
 - **关键坑**: 改 `docai/tasks.py` 后必须重启 **`-Q docai` worker**，否则仍会用旧逻辑覆盖 `job.prompt`。
   重启命令见 §13.18（`pkill` 时注意 `-f` 会匹配到当前 shell 自身，建议按 PID 或 `systemctl restart`）。

### 13.20 WSL 崩溃恢复 + docai 两处修复 (2026-10-20)
- **崩溃后恢复**（WSL 重启导致全部进程消失）: `docker start dvadmin-pg dvadmin-redis` →
  `docker exec dvadmin-redis redis-cli CONFIG SET requirepass DVADMIN3`（密码是 runtime 的）→
  backend `:8000`、Vite `:8080`、8 个 Celery worker 全部重启：
  `default / proposal / cards / cards-io(-c 2) / funds / fund-analysis / news / docai`。
  日志: `/tmp/hkins_backend.log`、`/tmp/hkins_frontend.log`、`/tmp/hkins_<queue>_worker.log`。
  健康检查: 登录接口 200、前端 200、PG `pg_isready` OK、Redis `PONG`。
- **修复 1 — 上传 PDF 报「请选择要上传的 PDF 或图片」**:
  前端 `views/system/docai/api.ts` 的 `analyzeDoc()` 没传 `Content-Type`，`utils/service.ts` 默认
  `application/json` → axios 把 `FormData` 转成 JSON，后端 `request.FILES` 为空。补上
  `headers: { 'Content-Type': 'multipart/form-data' }`（与 cards/KB 上传一致）+ `timeout: 120000`。
  验证: 用 JWT + curl multipart POST → 后端已能读到文件并返回内容校验错误（非「请选择」）。
- **修复 2 — 「查看报告」跳到超管首页**: `openReport()` 用相对路径 `/api/docai/jobs/...`，
  在开发环境命中的是 **Vite `:8080`**（SPA fallback → `/admin/dashboard`），不是后端。
  改为 `window.open(getBaseURL(...))`（新增 `getBaseURL` import）。已验证
  `http://127.0.0.1:8000/api/docai/jobs/5/report/?token=...` → 200 `text/html; charset=utf-8`。
- **现状提示**: 当前 `docai/index.vue` 实际是**单份通用 Prompt**（`prompt` 字段），
  与 §13.19 描述的「PDF/图片两个 textarea」不一致；后端 `analyze` 同时兼容 `prompt` 与
  `prompt_pdf`/`prompt_image`，所以功能可用，但 §13.19 的前端双输入框可能未落盘/被回退，
  下次动这块时需先核对。

### 13.21 部署前最终测试 + 生产配置修复 (2026-10-20)
**测试结果（全部通过）**
- 后端: `manage.py check` 无问题；用 `env_server.py` 跑 `check --deploy` **0 warning**；
  `makemigrations --check` → No changes；`showmigrations` 无未应用；`pip check` 无冲突。
- 前端: `npm run build` 成功（1m47s，dist ~13MB，`<title>DayBetter</title>`，无 `127.0.0.1:8000` 残留）。
- `collectstatic --noinput` → 134 files / 141 total；WhiteNoise 正常。
- 生产 Gunicorn 实测(8010, 临时 env_server): `/api/captcha/` 200、`/static/...` 200、
  无 `X-Forwarded-Proto` → 301 到 https、伪造 Host → 400。
- API 冒烟 ~30 个接口（superadmin/internal/manager）全部符合预期；权限拒绝正常
  （渠道访问 `/api/rag/admin/*` = 4000）。
- UI 冒烟 Playwright：超管 14 页 + 渠道经理 7 页 + 内部用户 9 页全部 OK，
  0 console error、0 个 `/api/` 4xx/5xx。
- 功能链路: RAG `/chat/` 真实 LLM 回答正常；cards `/detect/` 真实 PDF 识别成功；
  新闻/基金公开 HTML 200；docai「查看报告」点击后弹窗为
  `http://127.0.0.1:8000/api/docai/jobs/6/report/...`（contentType text/html）。
- 验证了注册校验、无效 token、飞书 webhook 校验、渠道越权等负向用例。
- 未做（避免副作用）: 真实计划书门户出单、真实基金/新闻群发、真实邮件发送、登录验证码人工过题。
  这些在此前会话均已验证过。

**修复的部署阻断项**
1. **`web/.env.production`**: `VITE_API_URL '/api'` → **`'/'`**。请求路径本身已带 `/api/`，
   原值会让所有请求变成 `/api/api/...`（生产必 404）。
2. **`conf/env_server.py` 严重过期**（缺 RAG/cards/proposal/funds/news/docai/QVeris 等 40+ key，
   按 README 复制会导致 AttributeError）。已重新由 `env.py` 全量生成并加生产覆盖：
   `DEBUG=False`、`CORS_ORIGIN_ALLOW_ALL=False`、`PUBLIC_BASE`（= `FRONTEND_BASE`/`NEWS_HTML_BASE`）、
   `ALLOWED_HOSTS`/`DJANGO_SECRET_KEY` 支持环境变量、`SECURE_SSL_REDIRECT`/secure cookies/HSTS。
3. **`application/settings.py`**: `SECRET_KEY` 支持 `DJANGO_SECRET_KEY` 环境变量；
   新增 `STATIC_ROOT=backend/staticfiles`（否则 `collectstatic` 无法运行）；
   `CORS_ORIGIN_ALLOW_ALL` 可被 env 覆盖；`CELERY_TASK_DEFAULT_QUEUE='default'`；
   `MIGRATION_MODULES={'django_celery_results': None}`（该包无迁移，消除 makemigrations 噪音）。
4. **Celery default 队列没人消费**: RAG 建索引用 `ingest_product.delay()`（默认队列）。
   现默认队列为 `default`，`deploy/install.sh` QUEUES 增加 `default`；本地已起
   `-Q default` worker（`active_queues` 确认 8 个队列都在线）。
5. **systemd worker nodename** 加 `-n hkins-%i@%h`，避免 8 个 worker 同名导致 inspect 重复回复。
6. **生产登录安全**: `env_server.py` `LOGIN_NO_CAPTCHA_AUTH=False`（关闭免验证码 `/api/token/`）；
   `/apiLogin/` 在 `DEBUG=False` 时直接返回不可用（模板遗留的 Swagger 登录）。
7. **requirements.txt** 补 `markdown==3.11.1`、`qveris==0.8.0`（req_nodb 已有）。
8. `deploy/README.md` 更新: 生产 env 说明、`collectstatic`、`PUBLIC_BASE/ALLOWED_HOSTS/DJANGO_SECRET_KEY`、
   nginx 样例（必须 `X-Forwarded-Proto`、`proxy_read_timeout 300s`）、default worker、
   以及**不要复制** `proposal_data/.browser_profile`（含门户登录态）/`docai_data` 等运行数据。

**上线前仍需人工处理**
- 改 `PUBLIC_BASE` / `ALLOWED_HOSTS` 为真实域名；确认 HTTPS 后再开 HSTS（否则先注释那 5 行）。
- 轮换并改为环境变量: SMTP/COS/DeepSeek/VLLM/PI/HKFUND/QVeris/数据库/Redis 密码
  （`conf/env.py` 仍为明文）。
- 服务器安装: `playwright install chromium` + `install-deps`、`fonts-noto-cjk`；
  cards/proposal/docai 相关 worker 必须常驻。
- 首次部署: `migrate` → `collectstatic` → `init_docai_menu`（幂等）→ 前端 `npm run build`。
- 不要使用根目录 `docker-compose.yml`（模板遗留 MySQL 配置）。
- 真实业务数据（基金群、新闻源、门户账号、AI 提示词）仍在当前 dev DB，上线需迁移/重建。
- **部署文档已生成**: `deploy/DEPLOY_PLAN.md`（中文逐步部署） + `deploy/GO_LIVE_CHECKLIST.md`
  （上线勾选清单）；`deploy/README.md` 顶部已加入口。
- **最终部署目标（2026-10-20 确认）**: 目录 **`/home/hkai/app`**，运行用户 **`hkai`**，
  域名 **`hkai.favor100.site`**，gunicorn **`127.0.0.1:8010`**（8000 已被 pronotify 占用；
  `install.sh` 支持 `WEB_PORT`，默认 8010）。与 pronotify 共用同一套 Docker PG/Redis：
  PostgreSQL 库名 **`hkins`**（独立 user，端口 5433，不能覆盖 pronotify 库）；
  Redis **DB 5（cache）/ 6（broker）/ 7（result）**（pronotify 已占用 db3）。
  Redis 实测 `maxmemory=0`、`maxmemory-policy=noeviction`、`appendonly=no` → 可安全共用，
  但重启会丢未消费任务。nginx 需能进入 `/home/hkai`（`chmod o+x /home/hkai`）。

### 13.22 首屏体积优化 (2026-10-21)
**改动**
- `main.ts`: 移除未使用的 `vxe-table` 全局注册/样式、`e-icon-picker` 全套导入/插件、
  `font-awesome` 重复 CSS；`fastCrud` 改为按需加载 (`plugin/fastCrud/index.ts` + `setFastCrudApp`)。
- `router/index.ts`: 进入 `/system` `/celery` `/template` 前 `await ensureFastCrud()`。
- `i18n/index.ts`: 移除 fast-crud locale 静态导入；`settings.ts` 在加载时
  `mergeLocaleMessage('en'|'zh-cn'|'zh-tw', fsLocale)`，避免首屏拉入 fast-crud。
- `utils/tools.ts`: `errorLog` 从 `@fast-crud/fast-crud` 的 `uiContext` 改为 Element Plus `ElMessage`，
  切断 `utils/service.ts -> tools.ts -> fast-crud` 的静态依赖。
- `vite.config.ts`: 移除 vxe optimizeDeps/manualChunks；移除 fastcrud manualChunks
  (否则 Vite preload helper 会把 fastcrud 塞进入口 chunk)。
**实测 (gzip)**
- 首屏 JS ~1.06MB → **~630KB**；首屏 CSS ~322KB → **~78KB**；合计 ~1.38MB → **~708KB (-49%)**。
- `vxe` (-183KB JS/-21KB CSS)、`e-icon-picker` (-~180KB)、`fastcrud` (-235KB)
  不再进入首屏；`echarts/jsoneditor` 仍是按需 chunk。
**部署**
- 仅前端改动，后端无需 migrate；`web/.npmrc` 已设 `legacy-peer-deps=true`；
  重新 `npm ci --legacy-peer-deps && npm run build`，发布 `dist` 并 reload nginx。
  (`npm install` 不加参数会因 eslint@9 / @typescript-eslint@5 peer 冲突失败。)
- nginx 需开 gzip/brotli 与 `/assets/` 长缓存 (见 `deploy/README.md`)。

### 13.23 登录页 CLS + Poppins 自托管 (2026-10-21)
- **CLS**: `views/system/login/index.vue` 的 Account/ChangePwd/ForgotPwd/ResetPwdToken
  由 `defineAsyncComponent` 改为静态 import；登录卡片不再异步长高。两个 logo 补
  `width="663" height="193"`（原图 663×193）。本地 Playwright 实测 CLS 0.042→**0.0087**
  （线上报告 0.108）；生产 `vite preview` 实测 **CLS 0**、FCP 744ms，无 console error。
- **Poppins**: 自托管 latin/latin-ext 400/500/600/700 共 8 个 woff2 (~64KB) 到
  `src/assets/fonts/poppins/`，`font-display: optional`；`index.html` 删除 Google Fonts
  `<link>`/preconnect，改为 preload 400/600 (~16KB)；`main.ts` 引入 `poppins.css`。
  线上 Network 应无 `fonts.googleapis.com`/`fonts.gstatic.com`，只有
  `/assets/poppins-latin-*.woff2`。`optional` 表示首次慢时先用系统字体、二次缓存后 Poppins，
  以此保证 CLS=0；不要随意改回 `swap`。
- **线上实测 (2026-10-21)**: JS/CSS 仍无 `Content-Encoding`，即 nginx gzip 未生效；
  首屏原始传输 ~2.4MB（entry 611KB、elem 975KB、elem-icons 171KB、CSS 469KB）。
  必须加 `gzip on` + `gzip_types text/css application/javascript application/json
  image/svg+xml application/wasm;`，否则 3MB 页面重量不会明显下降。
- TTFB 1.435s 不是 Django 渲染：`index.html` 是 nginx 静态文件 (1619B, last-modified,
  server nginx/1.24.0)，本地 navigation responseStart ~69ms / curl 0.36-0.42s；
  先用 `curl` 连测 3 次区分 DNS/TLS/链路，若源站快则考虑 CDN，不要加后端渲染。
- **Ubuntu 部署命令**:
  ```bash
  cd /home/hkai/app/web
  sudo -u hkai cp -a dist dist.bak.$(date +%F-%H%M)
  sudo chown -R hkai:hkai /home/hkai/app/web
  sudo -u hkai bash -lc 'cd /home/hkai/app/web && npm ci --legacy-peer-deps && npm run build'
  grep -c "fonts.googleapis" dist/index.html   # expect 0
  grep -E "fastcrud|vxe|e-icon" dist/index.html && echo BAD || echo OK
  sudo nginx -t && sudo systemctl reload nginx
  ```
  验证 gzip:
  ```bash
  ENTRY=$(basename $(ls /home/hkai/app/web/dist/assets/index.*.js | head -1))
  curl -sSI -H 'Accept-Encoding: gzip' https://hkai.favor100.site/assets/$ENTRY \
    | grep -iE 'content-encoding|content-length'
  ```
- 回滚: 恢复 `web/dist.bak.YYYY-MM-DD-HHMM` 为 `dist`，`chown hkai:hkai`，reload nginx。

### 13.24 新闻/基金重复推送排查 (2026-10-22)
**现象**: 线上 `hkai.favor100.site` 新闻/基金一天出现两组记录。例如 2026-10-22:
- 00:33/00:35/00:40 (泰国时间) = 01:33/01:35/01:40 (服务器 UTC+8)
- 07:30/07:45/14:45 (泰国时间) = 08:30/08:45/15:45 (服务器 UTC+8)

**原因**: 服务器上有两套 cron 同时跑:
1. `deploy/install.sh:58` 安装的 `/etc/cron.d/hkins`:
   `30 8 funds_daily` / `45 8 news_daily morning` / `45 8 funds_analysis` / `45 15 news_daily afternoon`
   (日志 `/var/log/hkins/cron.log`)。
2. root 自定义脚本 (`/home/hkai/app/*.sh`)，1:30 左右跑新闻/基金 (日志 `tmp/*.log`)。
`/etc/cron.d/hkins` 不会出现在 `crontab -l`，所以只看 root crontab 会误以为没有系统 cron。
15:45 的那条新闻 (#17) 就是 `/etc/cron.d/hkins` 的 `45 15` afternoon 行，不是 App 内置调度器。

**代码事实**:
- 新闻/基金没有 App 内置 cron。只有 `dvadmin/notify/scheduler.py` 是内置调度器，负责每日提醒，不负责 news/funds。
- 新闻/基金只有 3 个入口: `manage.py news_daily|funds_daily|funds_analysis`、HTTP「立即推送」按钮、或 django_celery_beat 的 PeriodicTask。
- `FundBroadcast.user_id IS NULL` = 管理命令/cron；非空 = 后台手动推送。排查时先查该字段。
- 前端 `views/admin/news/index.vue` 的「每天 08:45 / 15:45 自动推送（cron）」只是提示文案。

**当前处理 (2026-10-22)**:
- 用户已注释 `/etc/cron.d/hkins`。
- root crontab 现在:
  ```cron
  09 10 * * * /home/aia_rate/run_script.sh          # 与 hkins 无关
  30 16 * * 1-5 /home/hkai/app/funds_1.sh
  40 16 * * 1-5 /home/hkai/app/funds_2.sh
  45 07 * * *   /home/hkai/app/news_1.sh
  45 18 * * *   /home/hkai/app/news_2.sh
  ```
- 服务器 UTC+8，泰国 UTC+7，所以泰国时间 = 服务器时间 -1h:
  funds 15:30/15:40 (Mon-Fri)，news 06:45/17:45 (daily)。
- 每个脚本每天/每个工作日只跑一次；但 news 仍是每天两期，funds 仍是两个任务（汇总 + 深度分析）。
- 仍需确认其他用户 crontab (`hkai`/`ubuntu`) 和 Celery beat 无重复；脚本建议加
  `cd /home/hkai/app/backend` 并使用 `/home/hkai/app/venv/bin/python`，尽量以 `hkai` 运行避免 root 日志。
- 可选未实施: 在三个 management command 增加「当天同 kind/edition 已 queued/running/succeeded 则跳过」的幂等保护。

### 13.25 新闻文字版 LLM 可靠性增强 (2026-10-23)
- **现象**: 2026-10-23 morning「阅读文字版」= 飞书摘要。检查线上
  `/api/funds/news/html/2026-10-23/morning/brief` = 3.7KB、无 `<h2>`，确认是
  `render_brief_html` 的 fallback 分支；不是 13.9 的旧 bug 回归。
- **原因**: `news.synthesize()` 第二次 LLM 调用(brief_md)失败/为空 → 按设计退化为摘要页。
  两次调用用**同一个** `DEEPSEEK_API_KEY` / `DEEPSEEK_MODEL=deepseek-flash` /
  `DEEPSEEK_BASE=https://api.deepseek.com`；summary 成功说明 key/model 本身有效。
  常见失败: JSON 被截断/非法、429 TPM、DB `news.brief_md` override 花括号非法、超时/空响应。
- **代码改动**:
  - `news.py` 新增 `_BRIEF_MD_PLAIN_PROMPT`、`_llm_text()`、`_validate_brief_prompt()`、
    `_extract_brief_md()`、`_short_exc()`、`_generate_brief()`。
  - `synthesize()`: summary 后 `time.sleep(NEWS_LLM_CALL_DELAY)`；验证 DB override
    (`{news_json}` + `{date}` + `format()` 可执行)，非法则 warning 并回退默认提示词。
  - brief 三次尝试: ① 全量 JSON `NEWS_BRIEF_MAX_TOKENS=6000` → ② 精简 JSON
    (前 30 条/18k chars) `NEWS_BRIEF_RETRY_MAX_TOKENS=18000` → ③ 纯 markdown
    (不经过 JSON) `max_tokens=6000`。
  - 返回 `brief_error`；`tasks.broadcast_news` 写入 `FundBroadcast.logs` (`[BRIEF] ...`)，
    后台「查看」可见失败原因。
  - fallback 页面顶部显示「⚠️ 详细文字版生成失败，以下为摘要版。」，不再静默。
  - `conf/env.py` + `conf/env_server.py` 新增:
    `NEWS_LLM_CALL_DELAY=2`、`NEWS_BRIEF_MAX_TOKENS=6000`、
    `NEWS_BRIEF_RETRY_MAX_TOKENS=18000`。
- **注意**: 18000 是请求上限；若 DeepSeek 模型拒绝该 max_tokens，尝试③会用 6000 纯 markdown
  兜底。若仍被拒，把 `NEWS_BRIEF_RETRY_MAX_TOKENS` 调到模型支持值(如 8192/6000)。
- **部署**: 需同步 `backend/dvadmin/funds/news.py`、`tasks.py`、`conf/env.py`/`env_server.py`，
  然后重启 `-Q news` worker: `sudo systemctl restart hkins-worker@news`。改 env 后也要重启
  web/worker 进程。验证: 下一条新闻推送后查看 `FundBroadcast.logs` 和 brief.html 是否含 `<h2>`。
- **诊断命令**:
  ```bash
  journalctl -u hkins-worker@news --since today --no-pager \
    | grep -iE "\[NEWS\]|brief_md|attempt[123]|fallback|429|timeout|json"
  ```
- **2026-10-23 18:10 线上安全测试(不发送飞书)**: 用 `news.collect + news.synthesize` 实测
  `title=AI抛售与A股反攻并存`、`brief_md_len=4581`、`brief_error=` 空；
  第一次 LLM 调用约 6s，第二次约 17s。说明 key/model 正常，补丁后的 brief 调用成功；
  首次 6000 token 即成功，未用到 18000 重试。上线后只需确认下一期 brief.html 含 `<h2>`。
- **2026-10-23 18:16 线上验证**: 手动推送 #25 `3/3` 成功；`/api/funds/news/html/2026-10-23/manual/brief/`
  为 **10.8KB、6 个 `<h2>`、无 fallback 提示**，端到端补丁生效。
  同日 morning/afternoon 仍是补丁前的旧 fallback 页，下一次定时推送会生成详细版。
- **nginx 504**: 预览同步调用 >30s，原 `/api/ proxy_read_timeout 30s` 导致「网关超时」；
  改为 `proxy_read_timeout 300s; proxy_send_timeout 300s;` 后预览正常。


## 14. Session log — 2026-11-17 (Git repo + 生产部署 + 品牌/Favicon)

### 14.1 Git 仓库：初始化与 .gitignore
- 项目目录 `hkins/` 初始化为独立 git 仓库，远程 `https://github.com/wangliminsz/hkai.git`，主分支 `main`。
- 提交记录：
  - `26ebf53` first commit（清理后 **1,069** 个文件；初始 `git add .` 曾暂存 38,128 个，含 venv/node_modules）
  - `5ae0c4e` track Django settings.py (reads secrets from conf/env.py)
  - `a7f5911` add favicon to brand settings and default brand Hongkong HK
- 根 `.gitignore` 增加了这些排除项（不要提交）：
  - `venv/`、`ENV/`、`env/`、`node_modules/`、`dist/`、`web/public/version-build`
  - `__pycache__/`、`*.py[cod]`、`*.so`
  - `*.sqlite3*`、`db.sqlite3`、`*.log`、`/backend/logs/`
  - `/backend/{card_data,proposal_data,docai_data,rag_data,news_data,fund_reports,staticfiles,media}/`
  - `backend/proposal_data/.browser_profile/`（含保险公司门户登录态）
  - `*.zip`、Playwright 产物、`MEMORY.md`、`refer-memory/`
  - `backend/conf/env.py`、`backend/conf/env_server.py`、`backend/conf/gcal_service_account.json`
  - 证书/密钥类：`*.pem/*.key/*.p12/*.pfx/*.jks/*.keystore/*credentials*.json/*secret*.json`
  - `opencode.json`、本地 `.env`/`.env.local*`；`.env.development` 和 `.env.production` 仍跟踪
- **重要修正**：`backend/application/settings.py` 之前被 `.gitignore` 掉，导致新服务器 clone 后 Django 无法启动；
  已移除忽略并提交（该文件不含硬编码密钥，密钥全部来自 `conf/env.py`）。
- `git push` 从当前 WSL 到 GitHub 经常 `SSL connection timeout`，重试后会成功；必要时在本机/服务器端执行 push。

### 14.2 服务器部署（/home/hkai/app）与 Nginx 500/400/301 排查
- 服务器用 `git clone https://github.com/wangliminsz/hkai.git app`，目录 `/home/hkai/app`；后端 gunicorn `127.0.0.1:8010`，systemd `hkins-web.service`，Nginx 反代 `/api/`。
- **Nginx 500** 通常不是静态文件缺失，而是上游 Django/gunicorn 报错；先看：
  ```bash
  sudo systemctl status hkins-web --no-pager
  sudo journalctl -u hkins-web -n 120 --no-pager
  sudo tail -120 /var/log/nginx/error.log
  curl -i http://127.0.0.1:8010/api/
  ```
- 常见现象与原因：
  - `400 Bad Request`：`ALLOWED_HOSTS` 不含请求域名；直连 `127.0.0.1:8010` 时 Host 是 `127.0.0.1`，属正常，用
    `curl -H "Host: hkai.favor100.site"` 测试。
  - `301 Moved Permanently` 到 https：`SECURE_SSL_REDIRECT=True`，正常；测试时加 `-H "X-Forwarded-Proto: https"`。
  - `UserWarning: No directory at: /home/hkai/app/backend/staticfiles/`：执行
    `./venv/bin/python backend/manage.py collectstatic --noinput`，并 `chmod -R a+rX backend/staticfiles`。
- 生产 `conf/env.py`（服务器手动维护，不入 git）关键值：
  - `DEBUG=False`
  - `ALLOWED_HOSTS` 默认 `hkai.favor100.site`（可加 `127.0.0.1,localhost` 方便本机 curl）
  - `PUBLIC_BASE/FRONTEND_BASE/NEWS_HTML_BASE = https://hkai.favor100.site`
  - Nginx `location /api/` 必须带 `proxy_set_header Host $host;` 和 `X-Forwarded-Proto $scheme;`
- 权限：`sudo chmod o+x /home/hkai`；`chmod -R a+rX web/dist backend/staticfiles`。
- 前端构建：`cd /home/hkai/app/web && npm ci --legacy-peer-deps && npm run build`；`web/.env.production` 必须 `VITE_API_URL='/'`。

### 14.3 运行时品牌（system_config）与多 worker 缓存回退
- 品牌数据源（超管「品牌设置」可改）：
  - `login.site_title` → 名称（浏览器标题、侧栏）
  - `login.site_logo` → Logo
  - `login.site_favicon` → 新增 Favicon（本次）
  - 前端 fallback：`web/src/config/brand.ts` 的 `VITE_APP_TITLE` / `VITE_APP_LOGO` / `VITE_APP_FAVICON`
- **故障**：后台改品牌后立即生效，但刷新页面回退到 `DayBetter`。
  - 原因不是数据库迁移；是 `DISPATCH_DB_TYPE` 未配置 → `dispatch.py` 默认 `memory`，
    `urls.py` 启动时每个 gunicorn worker 各自 `init_system_config()`，3 个 worker 三份内存缓存；
    保存只刷新处理该请求的 worker，刷新页面落到其他 worker 就返回旧值。
  - 临时验证/修复：`sudo systemctl restart hkins-web` 后正常（所有 worker 重新从 DB 加载）。
  - 长期修复（已提交 `a7f5911`）：`InitSettingsViewSet.get()` 每次请求都
    `dispatch.refresh_system_config()` 再从 DB 读取；品牌/Logo/Favicon 保存后刷新不再回退，无需重启。
- 检查 DB 是否写入：
  ```bash
  sudo -u hkai ./venv/bin/python backend/manage.py shell -c "
  from dvadmin.system.models import SystemConfig
  for r in SystemConfig.objects.filter(key__in=['site_title','site_logo','site_favicon','web_title']).select_related('parent'):
      print((r.parent.key if r.parent else '-'), r.key, repr(r.value))
  "
  ```

### 14.4 默认品牌改为 Hongkong HK
- 默认值（无 DB 自定义品牌时）改为 `Hongkong HK`：
  - `backend/conf/env.example.py`：`APP_NAME = 'Hongkong HK'`
  - 本地/服务器 `backend/conf/env.py`、`env_server.py`：`APP_NAME = 'Hongkong HK'`
    （**这两个文件不入 git，服务器需手动改**）
  - `backend/dvadmin/system/branding.py`：`default_title()` fallback `Hongkong HK`
  - `web/src/config/brand.ts`：`APP_TITLE` fallback `Hongkong HK`，新增 `APP_FAVICON`
  - `web/src/stores/themeConfig.ts`：`globalTitle/globalViceTitle = 'Hongkong HK'`
  - `web/.env.development` / `.env.production`：`VITE_APP_TITLE='Hongkong HK'`、`VITE_APP_FAVICON='/favicon.ico'`
  - `web/src/i18n/pages/consoleLayout/{zh-cn,en}.ts`、`tenantLayout/{zh-cn,en}.ts`：底部文案改为
    `Hongkong HK 管理控制台 / Admin Console / 渠道工作台 / Channel Console`
- 注意：若 DB 里已有 `login.site_title` 自定义值，会优先于默认值显示；要回默认需在品牌设置里清空标题并保存。

### 14.5 Favicon 并入品牌设置（方案 C，已实现）
- 后端 `backend/dvadmin/system/branding.py`：
  - 新增 `FAVICON_KEY = "login.site_favicon"`，`get_brand_settings()` 返回 `favicon/default_favicon`
  - `save_brand_settings(..., favicon=None, reset_favicon=False)`
  - 支持 data URL / `http(s)://` / 站内路径；`_DATA_URL_RE` 支持 `x-icon`、`vnd.microsoft.icon`、`ico`、`icon`
  - 限制 `MAX_FAVICON_CHARS=900_000`（约 600KB 原图）
- 后端 `backend/dvadmin/system/views/user.py`：`brand_settings/save` 透传 `favicon`、`reset_favicon`，日志记录自定义状态。
- 前端：
  - `web/src/stores/brand.ts`：新增 `favicon` computed、`defaultFavicon`，`apply()` 写入 `login.site_favicon`
  - `web/src/utils/other.ts`：`useFavicon()` 优先 `brand.favicon`，其次兼容旧 `base.web_favicon`；
    data URL 不加 `?t=`，普通 URL 加时间戳破缓存
  - `web/src/App.vue`：`brandStore.refresh()` 后调用 `useTitle()+useFavicon()`；并 watch `brandStore.favicon`
  - `web/src/views/admin/superadmin/index.vue`：品牌设置新增「网站图标 Favicon」上传/预览/撤销，≤600KB，
    accept `image/png,image/jpeg,image/gif,image/webp,image/svg+xml,image/x-icon,.ico`
  - 保存 payload：`{ title, logo?, favicon? }`；恢复默认：`{ title:'', reset_logo:true, reset_favicon:true }`
- 默认 favicon 文件仍是 `web/public/favicon.ico`（旧 DVAdmin 图标）；未上传自定义 favicon 时回退到它。
- 本地 `npm run build` 已通过（约 1m36s）；仅有 chunk >1500KB 的既有警告。

### 14.6 本次上线步骤（品牌/Favicon 变更）
```bash
cd /home/hkai/app
git pull                         # 应包含 a7f5911

# 服务器手动改（不入 git）
nano backend/conf/env.py         # APP_NAME = 'Hongkong HK'

cd web
npm run build
sudo chown -R hkai:hkai dist
sudo chmod -R a+rX dist
cd ..
sudo systemctl restart hkins-web
sudo systemctl reload nginx
```
- 浏览器 `Ctrl+Shift+R` 强刷；登录超管 → **超级管理 → 品牌设置** → 上传 Favicon → 保存。
- 验证：
  ```bash
  curl -s https://hkai.favor100.site/api/init/settings/ | grep -o '"login.site_favicon":"[^"]*"'
  ```
  保存后该值应为 data URL 或图片 URL；浏览器标签页图标应立即更新，刷新后保持。
- 本次品牌/favicon 改动**不需要数据库迁移**；`login.site_favicon` 行会在首次保存时自动创建。

---

## 15. Session log — 2026-11-18 (登录标题 + 计划书下载/产品清单 + 知识库文件下载)

> 本次改动均在本地完成，**未提交、未 push**；部署前需先 commit + push，再在服务器 pull。

### 15.1 登录页标题改为「港险 AI 智慧系统」
- 4 个语言文件统一改为 `signInText: '港险 AI 智慧系统'`：
  - `web/src/i18n/pages/login/zh-cn.ts:45`
  - `web/src/i18n/pages/login/zh-tw.ts:45`
  - `web/src/i18n/pages/login/en.ts:6`
  - `web/src/i18n/pages/login/th.ts:45`
- `web/.env` 原本已有 `VITE_SIGN_IN_TEXT = '港险 AI 智慧系统'`；`SIGN_IN_TEXT` 优先于 i18n：
  `web/src/views/system/login/index.vue:62`。
- 重新构建前端后登录页显示新标题；不需要后端改动。

### 15.2 计划书「查看」按钮移除
- `web/src/views/system/proposal/index.vue` 删除历史表格中的「查看」按钮及 `view()`。
- 原逻辑：点击后 `GET /api/proposal/jobs/{id}/` 把任务日志加载到页面上方卡片；因为卡片在历史表上方，
  用户容易误以为“没反应”。现在只保留「下载」（仅成功且有 PDF 时显示）。

### 15.3 Meta Muse 下载 PDF 修复（Blob → 后端直出链接）
**问题**：旧前端 `fetch` 二进制 → `Blob` → `URL.createObjectURL` → 临时 `<a>`；
普通浏览器可用，但 Muse 浏览器通道抓不到真实下载（无真实 `href`）。

**改法**：
- `backend/dvadmin/proposal/views.py`
  - 新增 `_download_url(job)`：用 Django `signing` 生成 24h 签名 token，返回
    `/api/proposal/jobs/{id}/pdf/?token=...`；`_serialize_job()` 增加 `download_url`。
  - `job_pdf` 支持 `?token=`（也兼容 JWT Authorization 头）；手动校验：
    签名有效、`job_id` 匹配、用户存在、`is_internal(user)`、任务属于该用户。
  - 用 `FileResponse(as_attachment=True)` 直出 PDF；Django 自动生成
    `Content-Disposition: attachment; filename*=utf-8''...`（中文文件名正常）。
  - 增加 `Cache-Control: private, no-store`、`X-Content-Type-Options: nosniff`。
- `web/src/views/system/proposal/api.ts`
  - 删除旧 `downloadPdf()`（fetch + Blob）。
- `web/src/views/system/proposal/index.vue`
  - 下载按钮改为真实 `<a href>`（Element Plus `el-button tag="a"`），
    `href = getBaseURL(job.download_url)`，带 `download` 属性；普通浏览器和 Muse 都可直接抓文件。

**验收**：普通浏览器点击下载应落盘；Muse 点一次应能抓到文件并发回。
`manage.py check` 通过（本地 PostgreSQL 5433 未启动的 warning 可忽略）；`npm run build` 通过。

### 15.4 计划书占位文字 + 可生成计划书清单
- `web/src/views/system/proposal/index.vue` 的 `EXAMPLE_PROMPT` 改为：
  `Mr.VIP，男性，40 岁，非吸烟者，投保尚裕寿险，保额 100 万美元，缴费期 20 年，居住地中国大陆`
  （文本框 placeholder 和「复制示例」共用该常量）。
- 新增 `GET /api/proposal/products/`：读取 `backend/dvadmin/proposal/engine/rules.yaml` 的 `products`，
  返回产品代码、名称、类别、档位/缴费期；无需数据库迁移。
  - `backend/dvadmin/proposal/views.py::product_options`
  - `backend/dvadmin/proposal/urls.py`
  - `web/src/views/system/proposal/api.ts::getProducts`
  - `web/src/views/system/proposal/index.vue` 页面新增「可生成计划书」卡片，自动列出全部支持产品/缴费期。
- 当前 `rules.yaml` 支持：
  - 尚裕終身壽險 PWL（5/10/20 年、一次过缴付）
  - 尚悅人生壽險計劃 LD（特選/特級，各 5/10/20 年）
  - 萬通危疾加護保（優越版）PHPS /（標準版）PHP（各 10/15/20/25 年）
  - 萬通危疾加護保險計劃（輕悅版）PHPE（10/15/20 年）
  - 富饒萬家儲蓄保險計劃 BIS（2/5/10 年）
- `rules.yaml` 以后新增/修改产品，前端列表自动跟随，无需再改前端。

### 15.5 知识库产品文件下载
- 需求：在「AI 知識庫」选中产品后，如果该产品有后台文件（brochure / contract），页面上直接列出并可下载。
- `backend/dvadmin/rag/views.py`
  - `products` 返回每个产品的 `documents`：`doc_type`、`title`、`file`、`download_url`。
  - 新增 `document(request, product_id, doc_type)`：
    - 支持 JWT 头或 1h 短期签名 `?token=`（`_doc_download_url`，salt `rag.product.document`）；
    - 校验 `product_id/doc_type` 与签名一致；防止路径越界（`resolve().relative_to(product_dir)`）；
    - `FileResponse(as_attachment=True)` 直接下载，中文文件名正常。
- `backend/dvadmin/rag/urls.py` 新增：
  `GET /api/rag/products/<product_id>/documents/<doc_type>/`
- `web/src/views/system/rag/index.vue`
  - 产品选择器下方新增「產品文件」栏；仅当 `selected.documents.length > 0` 时显示；
  - 每个文件是真实 `<a href>`，标签显示「產品介紹 / 合約條款」+ 文件标题；
  - 使用 `getBaseURL(d.download_url)`，与计划书下载同样不经过 Blob。
- 验证：`manage.py check` 通过；`npm run build` 通过。

### 15.6 本次上线步骤（Ubuntu /home/hkai/app）
> 本次无数据库迁移、无 nginx 配置变更、无 Celery 任务改动；只需更新代码、重启 web、重建前端。

```bash
# 0) 本机：先提交并 push（本次尚未提交）
cd /path/to/vue_django_hk/hkins
git add backend/dvadmin/proposal/views.py backend/dvadmin/proposal/urls.py \
        backend/dvadmin/rag/views.py backend/dvadmin/rag/urls.py \
        web/src/views/system/proposal/api.ts \
        web/src/views/system/proposal/index.vue \
        web/src/views/system/rag/index.vue
git commit -m "feat: proposal download/catalog and RAG doc downloads"
git push

# 1) 服务器：拉代码
cd /home/hkai/app
git pull

# 2) 后端：重启 gunicorn（无需 migrate / collectstatic）
sudo systemctl restart hkins-web
sudo systemctl status hkins-web --no-pager

# 3) 前端：重新构建并修正权限
cd /home/hkai/app/web
npm ci --legacy-peer-deps   # 仅依赖有变化时需要；本次可不跑
npm run build
sudo chown -R hkai:hkai dist
sudo chmod -R a+rX dist
cd /home/hkai/app

# 4) 可选：nginx 未改配置，一般不需要 reload
# sudo nginx -t && sudo systemctl reload nginx
```

验证清单：
1. 登录页标题显示「港险 AI 智慧系统」（浏览器 `Ctrl+Shift+R` 强刷）。
2. 「计划书生成」：
   - 占位文字为 Mr.VIP 示例；
   - 「可生成计划书」卡片列出 6 个产品及缴费期；
   - 历史中成功任务点击「下载」直接落盘；Muse 点一次能抓到 PDF。
3. 「AI 知識庫」：
   - 选中有文件的产品后，标题下方出现「產品文件」；
   - 点击「產品介紹 / 合約條款」直接下载 PDF。
4. 若下载仍异常，检查：
   ```bash
   sudo journalctl -u hkins-web -n 120 --no-pager
   sudo tail -120 /var/log/nginx/error.log
   curl -I https://hkai.favor100.site/api/rag/products/
   ```
   注意 `/api/proposal/*` 与 `/api/rag/*` 均需登录；直连 gunicorn 时 Host 可能触发 ALLOWED_HOSTS 400。

## 16. Session log — 2026-11-19 (基金推送 #113 factsheet 403 修复)

### 16.1 问题
- 基金推送 `#113`（基金深度分析）单只基金失败：
  `[FAIL] Manulife Global Fund - Taiwan Equity Fund (USD) AA: HTTPError: 403 Client Error:
  Forbidden for url: https://www.fsmglobal.hk/admin/buy/factsheet/ch/factsheetHKMAL012.pdf`
- 同类问题曾在 `#80/#84` 出现，根因相同：下载 factsheet PDF 时没有带浏览器请求头。

### 16.2 根因确认
- 直接 curl 该 PDF：
  - 无 Header → `403`
  - 只加浏览器 `User-Agent` → `200`
  - `User-Agent + Referer` → `200`
- fsmglobal 有反爬/防盗链，至少要求正常浏览器 UA。

### 16.3 修复
- `hkins/backend/dvadmin/funds/holdings.py`
  - 新增 `_PDF_HEADERS`：浏览器 UA、`Accept: application/pdf...`、`Accept-Language`、
    `Origin` / `Referer`（`https://www.fsmglobal.hk/`）。
  - `fetch_pdf()` 改为 `requests.get(url, headers=_PDF_HEADERS, timeout=timeout)`。
- 该 PDF 只在 Celery 深度分析任务 `broadcast_fund_analysis` 中使用：
  `tasks.py:140 -> holdings.fetch_pdf(fund["fund_sheet"])`。
- 提交：`78000b7 fix: send browser headers when fetching fund factsheet PDFs`
  （本机 push 超时，用户手动 push）。

### 16.4 上线 / 重启
- 本次只改 `holdings.py`，由 `fund-analysis` 队列执行；**不需要**重启 gunicorn、不需要 migrate。
- 服务器：

```bash
cd /home/hkai/app
git pull
sudo systemctl restart hkins-worker@fund-analysis
sudo systemctl status hkins-worker@fund-analysis --no-pager
journalctl -u hkins-worker@fund-analysis -n 50 --no-pager
```

- 验证：重新触发基金深度分析，确认此前 403 的 Manulife factsheet 可正常下载并继续生成分析卡片。
- 备注：`refer-04-hk-fsm-fund/fetch_data_friday-ok/daily_feishu.py::fetch_pdf_bytes`
  仍是裸 `requests.get`，若以后还运行该旧脚本，需要同步加同样的 Header。

## 17. Session log — 2026-11-23 (QVeris 渠道 Key 池 / 多租户配额隔离 Phase 1)

### 17.1 目标与规则
- 原来所有渠道共用超管的 QVeris Key，无法控额度。
- 改为：**每个渠道用自己的 Key 池**（轮换免费额度）；**全局任务用平台池**；渠道无 Key **直接拒绝，不回退平台**。
- Phase 1 只落 QVeris；DeepSeek / 视觉 / RAG 的单 Key per 渠道留到 Phase 2。
- 判断规则统一按**触发用户的 `tenant_id`**：有值 → 渠道池；`None` → 平台池。

### 17.2 新增 app / 模型
- 新 app `backend/dvadmin/aikeys/`，已注册到 `INSTALLED_APPS` 和 `/api/aikeys/`。
- 模型 `ApiKey`（表 `dvadmin_ai_key`）：
  - `provider`（qveris / deepseek / vllm / pageindex）、`tenant`（null=平台池）、`name`
  - `api_key_enc`（Fernet 加密）、`key_mask`、`base_url`、`model`、`extra`
  - `priority`、`is_active`、`remain_credit`、`last_checked_at`、`last_used_at`、`expires_at`
  - `used_count`、`fail_count`、`last_error`、`remark`
- 只有 QVeris 允许多 Key；其他 provider 在 API 层 upsert，保证每 tenant+provider 一条有效记录。
- `crypto.py`：Fernet 加解密 + 掩码；`AI_KEY_ENCRYPTION_KEY` 缺失时回退 `SECRET_KEY`（仅开发）。
- `resolver.py`：按 `tenant_id` 取池；默认 `AI_KEY_STRATEGY=lru`（最久未用优先），也支持 `random` / `highest_credit`；
  过滤停用/过期/余额 0；402/401/403 停用，429 保持启用；空池抛 `NoAvailableKey`。
- `services.py`：QVeris ledger 查余额（`page_size=1, summary=False`，递归累加 `balance_after` 里的 `remaining`）。
- `tasks.py`：`dvadmin.aikeys.sync_qveris_credits`。
- API：`/api/aikeys/keys/`、`/keys/<id>/`、`/keys/<id>/test/`、`/credits/`、`/overview/`。
- 权限：渠道 manager 管自己的；渠道成员只读；internal 可读全部但不能写；超管可管平台/全部；接口只回 mask。

### 17.3 调用点改造
- `funds/analysis.py::qveris_run/qveris_analyze` 增加 `tenant_id`：
  - 从 DB 池取 QVeris Key，失败自动换下一个；
  - 删除 `os.environ.setdefault("OPENAI_API_KEY", ...)` 全局副作用；
  - 推理 DeepSeek Key 显式通过 `OpenAIConfig(OPENAI_API_KEY=..., OPENAI_BASE_URL=...)` 传入；
  - 只对 `QverisApiError` / `QverisCredentialError` 换 Key；其他错误直接抛，不污染 Key 统计。
- `docai/models.py::DocAiJob` 新增 `tenant`；`docai/views.py` 创建任务时写入 `request.user.tenant_id`；
  `docai/tasks.py` 用 `job.tenant_id` 取渠道池。
- `funds/tasks.py::broadcast_fund_analysis` 是全局任务 → 平台池（`tenant=None`）。
- `funds/views.py::qveris_credits` 改读 DB；`funds/pb.py` 删除 `get_qveris_keys/get_qveris_api_key`，PB 仅保留基金数据。
- `conf/env.py`：`QVERIS_API_KEY` 标记废弃（运行时不再使用）。

### 17.4 前端
- `web/src/api/aikeys.ts`。
- `web/src/views/system/funds/QverisKeyPool.vue`：渠道「基金播报」页内的 Key 池
  （新增/编辑/测试/删除、余额、掩码、状态、LRU 提示）。
- 超管「基金推送」页加入**平台 QVeris Key 池**；原额度表改为显示渠道/名称/供应商/余额。
- 无写权限时隐藏操作按钮。

### 17.5 环境变量 / 迁移
- 新增 env（`conf/env.example.py` 有模板）：
  - `AI_KEY_ENCRYPTION_KEY`：Fernet key。本机已生成并写入 `backend/conf/env.py`（gitignored；不在 MEMORY 记录明文）。
    生产必须显式设置且所有节点一致，丢失/更换会导致已存 Key 无法解密。
  - `AI_KEY_STRATEGY='lru'`、`AI_KEY_BALANCE_TTL=900`。
- 迁移：`aikeys.0001_initial`、`docai.0002_docaijob_tenant` 已实际应用。
- 项目 `.gitignore` 默认忽略 `**/migrations/*.py`；本次已在 `backend/.gitignore` 加例外：
  `!dvadmin/aikeys/migrations/*.py`、`!dvadmin/docai/migrations/*.py`，并把 aikeys 迁移 + docai 0001/0002 加入 git。

### 17.6 导入与实测 (2026-11-23)
- PB `hkfundpb.favor100.site` 本机不可达（DNS 正常、443 超时、代理端口未开）。
- 使用 `refer-04-hk-fsm-fund/fs_vue_fastapi-ok/backend/.env` 的同源兜底 Key（`QVERIS_API_KEY_01..12`）。
- 新增命令：
  - `import_qveris_keys_from_env --env-file ...`（本次实际使用）
  - `import_qveris_keys_from_pb`（PB 恢复后补导，按 Key 去重）
  - `sync_qveris_credits [--platform-only|--tenant-code]`
- 实际结果：12 个 Key 全部导入平台池（`tenant=null`），全部 active。
- 余额（ledger）：12/12 成功，合计 **5162.92**，最低 402.78，最高 466.33。
- API 验证：`/api/aikeys/credits/?tenant_id=platform` 与 `/api/funds/qveris-credits/` 均 count=12、total=5162.92；
  `/api/aikeys/keys/` 只回掩码。
- 渠道无 Key：`当前渠道未配置可用的 QVeris Key，请先在 AI 配置中添加`（不回退平台）。
- LRU：`QVeris 01` 用过一次后，下一个候选为 `QVeris 02`。
- 端到端：`qveris_run` 实测返回「成功」（DeepSeek + QVeris Agent 链路 OK）。
- 测试：`python manage.py test dvadmin.aikeys` → **16 tests OK**。

### 17.7 本次修复的坑
1. `OpenAIConfig(api_key=...)` 被 pydantic 忽略（字段 alias 是 `OPENAI_API_KEY`）→ `Missing credentials`；改为别名传参。
2. QVeris 余额在 `balance_after` 的多层桶里（`welcome_bonus.remaining` 等）→ 递归累加所有 `remaining`。
3. `resolver.empty_message` 误用不存在的 `ApiKey.PROVIDER_CHOICES` → 改用模块级 `PROVIDER_CHOICES`。
4. `USE_TZ=False` 下 `timezone.localtime()` 报 naive datetime → 改 `datetime.now()`。
5. QVeris 非 Key 错误（如推理 LLM 未配置）不应把整池 Key 都标记失败 → 仅对 QVeris API/Credential 错误换 Key。
6. `zmc@med160.com` 同时有 `tenant_manager`(Zmc) + `internal`(平台) 双角色：
   原逻辑把 internal 当成“全平台只读”，渠道页显示了平台 12 个 Key 且无「新增 Key」。
   已修复：有 tenant 的用户默认 scope 为自己的渠道；`scope=tenant` 强制渠道；双角色可写自己渠道；
   平台池仍仅超管可写（internal 只读）。前端渠道组件显式传 `scope=tenant`。
   验证：该用户 `/api/aikeys/credits/` → count=0、can_write=true；`?tenant_id=platform` → count=12、can_write=false。

### 17.8 待办 / 注意
- Phase 2：DeepSeek / 视觉 / RAG 单 Key per 渠道，复用 `ApiKey` 表。
- 目前 QVeris 分析的推理 LLM 仍用全局 DeepSeek Key。
- 12 个 Key 来自 refer-04 `.env` 兜底；PB 恢复后建议再跑一次 `import_qveris_keys_from_pb` 校验/补差。
- 渠道必须自己配 Key 才能用 QVeris 功能；平台池为空时全局基金分析会失败。
- 余额定时刷新：可把 `sync_qveris_credits` 挂 cron 或 Celery beat。

## 18. Session log — 2026-11-23 (Phase 2: DeepSeek / 视觉 / RAG / 计划书 渠道 Key)

### 18.1 范围
- 完成：图文卡 DeepSeek、QVeris 推理 DeepSeek、AI 文件分析图片视觉、计划书 DeepSeek+视觉、RAG PageIndex。
- 新闻播报保持平台 Key（`funds/news.py` 未改）。
- 非 QVeris provider：每渠道 1 条（API upsert）；未配置时按开关回退平台或直接拒绝。

### 18.2 共享基础设施
- `aikeys/models.py`：
  - `provider` 常量：`deepseek` / `vllm` / `pageindex`；`DEFAULT_BASE_URLS` / `DEFAULT_MODELS`。
  - 新模型 `AiKeySetting`（表 `dvadmin_ai_key_setting`，单例 id=1）：`fallback_to_global`。
- `aikeys/resolver.py::get_single()`：
  - 渠道 Key → 优先；没配 → `AiKeySetting.fallback_to_global`（或显式 `fallback=`）决定回退平台/拒绝。
  - 平台 Key：先查 DB 平台行（tenant=null），没有则回退 `conf/env.py` 的 env Key。
  - 返回 `Credential(source="db"|"env", model=effective_model, base_url, extra)`。
- `aikeys/context.py` + `aikeys/middleware.py::TenantContextMiddleware`：
  - 请求自动设置当前 tenant；深层调用（Proposal/RAG）用 ContextVar 读取。
  - **2026-11-24 已废弃请求路径上下文**（JWT 认证时机问题，见 §19.5）；现在仅 Celery 任务使用。
- API：`GET/PATCH /api/aikeys/settings/`（内部可读，仅超管可改）。
- env 新增 `AI_KEY_FALLBACK_TO_GLOBAL=True`（DB 设置优先）。
- 迁移：`aikeys.0002_aikeysetting`。

### 18.3 调用点改造
- 图文卡：
  - `CardJob` 新增 `tenant`（`cards.0004_cardjob_tenant`），创建任务时写入。
  - `cards/pipeline.py::_env(tenant_id, cred)` / `_run(..., tenant_id, cred)`；
    `build_and_render(tenant_id=...)` 先用 `get_single(require=True)` 校验 strict，再把
    `DEEPSEEK_API_KEY/BASE/MODEL` 注入子进程；strict 无 Key 时清空 env 变量，防止子进程偷用平台 Key。
  - `cards/ai_draft.py::generate_draft/_llm_json` 按 tenant 解析 DeepSeek。
  - `cards/tasks.py::run_card_job` 传 `job.tenant_id`。
- QVeris 推理：`funds/analysis.py::qveris_run` 的 DeepSeek 改为 `get_single(tenant_id, "deepseek")`。
- AI 文件分析图片：`docai/services.py::extract_image_markdown(bytes, tenant_id=None)` 用渠道视觉 Key；
  `docai/tasks.py` 传 `job.tenant_id`。
- 计划书：
  - `ProposalJob` 新增 `tenant`（`proposal.0002_proposaljob_tenant`），创建时写入。
  - `proposal/tasks.py` 在调用 runner 前后 set/reset ContextVar。
  - `proposal/engine/llm_input.py` / `verify.py` 的 `_client()` 改为 `get_single(get_current_tenant_id(), "deepseek"/"vllm")`，返回 `(client, model)`。
- RAG：
  - `rag/kb/config.py` 的 `llm_credentials/chat_model/build_client` 改为 `get_single(..., "pageindex")`，使用 ContextVar。
    **2026-11-24 已改为显式 tenant_id（见 §19.3/§19.5）。**
  - `rag/tasks.py::ingest_product` 新增 `tenant_id` 参数并 set/reset context；
    `rag/views.py` 入队时传 `request.user.tenant_id`。
  - UI 只暴露一个 **RAG 模型**；保存时 `extra.index_model = model`，PageIndex 建索引与问答共用同一模型
    （底层仍兼容不同的 index_model，只是前端不再单独展示）。

### 18.4 前端
- 新组件 `web/src/views/system/funds/AiModelSettings.vue`：
  - DeepSeek / 视觉 / RAG 三张单 Key 卡片；Key 掩码、启用开关、编辑、Base/Model/Index Model。
  - `can_write` / `fallback_to_global` 来自 `/api/aikeys/credits/`。
  - `resolver.get_single()` 每次使用 DB Key 时更新 `last_used_at/used_count`，卡片显示“最近使用 / N 次”，便于确认渠道 Key 是否被使用。
- 渠道独立页 `web/src/views/system/aiKeys/index.vue`（路由 `/ai-keys`，菜单 AI Key，sort=2，manager-only）：
  - Tabs：**AI 模型**（默认，DeepSeek / 视觉 / RAG；未配置卡片内展示 Base/模型/Key 示例模板）/ **QVeris Key 池**；复用 `QverisKeyPool` + `AiModelSettings`。
  - 渠道首页「工作台」新增醒目的 **AI Key** 快捷卡（仅 tenant_manager 显示，primary 高亮）。
  - 从「飞书群推送」页移除 AI Key Tab，该页只保留飞书群列表。
  - 迁移/菜单：`MENU_MANAGER_ONLY_PATHS` 增加 `/ai-keys`；新增命令 `python manage.py init_ai_key_menu`；
    已对现有 3 个 `tenant_manager` 角色授权，并跑过 `init_tenant_menus`。
- 超管「首页 /admin/dashboard」顺序：统计卡片 → **快捷入口** → **AI Key（平台）** → 飞书群推送 → 环境配置 → AI 文件分析权限 → Qveris 额度汇总。
- 新增 **AI Key（平台）** 面板：
  - 「非 QVeris Key 回退策略」开关（仅超管可改）。
  - Tabs：AI 模型（scope=platform）/ QVeris Key 池（scope=platform）。
  - `backend/conf/env.py` 的 AI 默认值改为**折叠只读说明**（DB 平台 Key 优先）。
- 从超管「基金推送」页移除平台 AI 模型 Key、平台 QVeris Key 池、回退开关、只读 Qveris 额度表；该页只保留推送功能。
- `web/src/api/aikeys.ts` 新增 `getAiKeySettings` / `updateAiKeySettings`。
- 已 `npm run build` 通过。

### 18.5 数据库 / 迁移
- 已实际执行：`aikeys.0002_aikeysetting`、`cards.0004_cardjob_tenant`、`proposal.0002_proposaljob_tenant`。
- `backend/.gitignore` 新增例外：`!dvadmin/cards/migrations/*.py`、`!dvadmin/proposal/migrations/*.py`
  （加上 aikeys/docai 后，相关迁移文件进 git）。
- 新迁移依赖 `tenant` 统一用 `('tenant','__first__')`，避免依赖某个具体历史迁移。

### 18.6 验证 (2026-11-23)
- `python manage.py test dvadmin.aikeys` → **22 tests OK**。
- 单 Key resolver：渠道优先 / 回退平台 DB / 回退 env / strict 拒绝 / ContextVar 读取，全部通过。
- 真实账号 `zmc@med160.com`：
  - 新建 DeepSeek Key（scope=tenant）→ 2000，tenant=4，key_mask 正确；停用/删除正常，无残留。
  - `GET /api/aikeys/settings/` → 2000；超管 PATCH false → 2000；已恢复 true。
- 运行期检查：
  - `cards.pipeline._env(4)` 注入 DeepSeek Key。
  - `proposal.engine.llm_input._client()` / `verify._client()` 在 tenant context 下返回正确模型。
  - `rag.kb.config.build_client()` 可实例化。
  - `qveris_run` 端到端返回「成功」，本轮使用 `QVeris 02`（LRU 生效）。

### 18.7 注意 / 待办
- **Celery worker 需要重启**（RAG 任务签名新增 tenant_id；cards/proposal/docai 代码已变）。
- 新闻播报、基金 holdings 仍用平台 env/全局 Key（2026-11-24 已改为走平台 DB Key 并支持渠道 tenant，见 §19.4）。
- 平台 AI Key 默认仍读 env；超管可在「平台 AI 模型 Key」里写入 DB 覆盖 env。
- 渠道 Key 目前尚未替用户录入；需要各渠道在「AI 模型」Tab 里配置。
- 若关闭 `fallback_to_global`：渠道未配 DeepSeek/视觉/RAG 时，卡片/图片/计划书/RAG 会直接失败并给出明确提示。

## 19. Session log — 2026-11-24 (本地恢复 + 香港保险新闻源 + AI Key 租户隔离审计)

### 19.1 WSL 崩溃后本地恢复
- 容器：`docker start dvadmin-pg dvadmin-redis`；Redis 重新设置密码：
  `docker exec dvadmin-redis redis-cli CONFIG SET requirepass DVADMIN3`。
- Postgres 验证：`PGPASSWORD=DVADMIN3 psql -h 127.0.0.1 -p 5433 -U postgres -d hkins`。
- 启动：
  - 后端 `backend/venv/bin/python manage.py runserver 0.0.0.0:8000`
  - 前端 `web: npm run dev` → `http://127.0.0.1:8080`
  - Celery 队列：`default, proposal, cards, cards-io, funds, fund-analysis, news, docai`
- 日志：`/tmp/hkins_backend.log`、`/tmp/hkins_frontend.log`、`/tmp/hkins_<queue>_worker.log`。
- 平台 QVeris：应用启动时 12 个 active，ledger 合计约 5087.71（会浮动）；`fallback_to_global=false`。
- 账号租户：`cjy@med160.com → tenant 3 (Cjy)`、`zmc@med160.com → tenant 4 (Zmc)`、`tprice@163.com → tenant 2`；
  仅 Zmc 有渠道 QVeris Key（id 13/14），Cjy/其他渠道无 Key。

### 19.2 新闻源：香港保险 + 简报新增板块
- 新增 `NewsSource`（id 6）：
  - 名称 `香港保监局`，类型 `rss`，地址 `https://www.ia.org.hk/tc/rss/rss_news_tc.xml`
  - `limit=10`、`sort=5`、启用；实测解析 10 条（年度统计、新授权、论坛、征费咨询、联合执法等）。
  - 简体版把 `tc` 换成 `sc`；该 RSS 已用项目 `rss_parser` 验证可用。
- `funds/news.py` 提示词改动：
  - `_SUMMARY_PROMPT`：新增 **【香港保险】**，字数上限 700→800；优先引用「香港保监局」内容，最多 1–2 条。
  - `_BRIEF_MD_PROMPT` + `_BRIEF_MD_PLAIN_PROMPT`：新增 `## 三、香港保险动态`，原加密章节改为「四」；
    正文 800–1500→900–1700 字；无素材写「今日无重大消息」。
- 预览验证（未发飞书）：
  - 6 源 / 54 条；香港保监局 10 条全部进入 news JSON。
  - 摘要已出现【香港保险】；详细版 4,141 字，含 `## 三、香港保险动态`，`brief_error` 为空。
- 提示词暂无 DB 覆盖；以后若在后台「AI 提示词」编辑，DB 版本优先，必须保留 `{news_json}` / `{date}`。

### 19.3 发现并修复：RAG 渠道 Key 隔离失效
- 现象：Cjy（tenant 3）未配 pageindex Key、平台开关为「直接拒绝」，但 AI 知识库仍可用。
- 根因：`TenantContextMiddleware` 在 Django 中间件阶段读 `request.user.tenant_id`，
  但 API 用 DRF JWT，认证在视图内才完成 → 中间件看到 AnonymousUser → ContextVar=`None`
  → RAG 永远解析到**平台 pageindex Key**。
- 影响：不仅「直接拒绝」失效，**渠道自己的 RAG Key 也从未被使用**。
- 修复：RAG 全链路显式传 tenant，不再依赖请求上下文：
  - `rag/views.py`：chat / explain / chat-stream 传 `request.user.tenant_id`
  - `rag/kb/qa.py`：`prepare/answer/stream` 接收 `tenant_id` → `build_client(tenant_id)`
  - `rag/kb/explain.py`：`explain_plain(..., tenant_id)` → `llm_credentials/chat_model(tenant_id)`
- 实测：
  - Cjy `/api/rag/chat/` → `code:400 当前渠道未配置可用的 RAG 知识库 Key`
  - Cjy `/api/rag/chat/stream/` → `event: error` 同提示
  - superadmin → 成功，13.7s，5 条 citations

### 19.4 全量排查其它 AI Key 调用点
- **正常**：
  - 图文卡：`CardJob.tenant → task → pipeline`，strict 无 Key 直接失败；AI 草稿显式传 tenant。
  - AI 文件分析主链路：`job.tenant_id` 传 `extract_image_markdown` / `qveris_run`。
  - 计划书：`ProposalJob.tenant`，Celery task 内 set ContextVar，engine 显式读取；`asyncio.run` 不丢 ContextVar。
  - 基金深度分析：仅 internal/超管，平台级任务，`tenant=None` 属设计。
  - AI Key 管理接口：渠道仅读写自己；`fallback_to_global` 仅超管可改，无越权。
- **修复 1：DocAI 持仓提取绕过租户**：
  - `funds/holdings.py::extract_top_holdings` 原直接读 env `DEEPSEEK_API_KEY`，
    渠道没 Key 也可能用平台 env Key。
  - 改为 `_llm(tenant_id)` 走 resolver；`docai/tasks.py` 传 `job.tenant_id`；
    缓存 key 加入 tenant，避免跨渠道复用。
- **修复 2：新闻播报绕过平台 AI Key**：
  - `funds/news.py` 原只读 env `DEEPSEEK_API_KEY`，后台平台 AI Key 改了也不生效。
  - 新增 `_llm_cred()`，摘要/文字版改用平台 DB Key（当前 id 16），env 仅作 resolver 兜底。
  - 预览验证：HTTP 200，6 源 / 54 条，【香港保险】存在。
- Key 解析矩阵（`fallback_to_global=false`）：
  - platform：qveris/deepseek/vllm/pageindex 全 OK
  - Cjy(3)：全部 REJECT
  - Zmc(4)：qveris OK（id 13），deepseek/vllm/pageindex REJECT

### 19.5 上下文硬化：废弃 HTTP 请求路径的 tenant ContextVar
- 结论：**不加固中间件，改为显式传 tenant**。JWT 在视图内认证，中间件拿不到；
  提前解析 JWT 会重复认证，且流式/线程池下 ContextVar 仍可能丢。
- 改动：
  - `application/settings.py`：移除 `TenantContextMiddleware` 注册。
  - `aikeys/middleware.py`：标记已停用，防止重新注册。
  - `aikeys/context.py`：改为「仅 Celery 任务级上下文」。
  - `aikeys/resolver.py::get_single`：`use_context` 默认 `True → False`（需显式 opt-in）。
  - `rag/kb/config.py::_pageindex_credential`：不再读 ContextVar，只认显式 `tenant_id`。
  - `rag/kb/ingest.py::ingest/ingest_all` + `rag/tasks.py`：建索引显式传 `tenant_id`，移除 set/reset context。
- 验证：
  - 手动 `ctx=3` 时，默认 `get_single(None,...)` 仍走平台 Key 16；仅 `use_context=True` 才读上下文。
  - `manage.py check` OK；Cjy RAG 仍被正确拒绝。
- 仍保留：Proposal Celery 任务使用任务级 ContextVar（边界清晰、可靠）；如要 100% 无隐式状态，
  后续可把 tenant 一路显式传到 proposal runner/engine。

### 19.6 本次重启的 worker / 注意
- 已重启：`news`、`docai`、`fund-analysis`、`default`（RAG 建索引任务）。
- 修改 `funds/news.py` / `holdings.py` / `rag/tasks.py` 后，对应 worker 必须重启；web 由 runserver 自动 reload。
- 目前各队列均为「main + child」正常状态；`cards-io` 为 concurrency=2（3 个进程）。
- 新闻平台 Key 改为 DB Key 后，若 env 与 DB 平台 DeepSeek Key 不同，新闻行为会跟随 DB Key。
- 希望 Cjy 使用 RAG：需在「AI Key → Cjy 渠道」添加 pageindex Key，或把回退开关改为「回退平台」；
  当前「直接拒绝」下被拒绝是预期行为。

### 19.7 AI 文件分析：邮件附带 PDF 报告
- 需求：保持现有 HTML 邮件内容不变，同时把同样式的分析报告作为 PDF 附件发送，方便用户转发/存档。
- 实现：
  - `docai/services.py::render_report_pdf(html_body)`：用 Playwright Chromium 把现有 HTML 报告打印成 A4 PDF
    （`print_background=True`、页脚 `页码 / 总页数`、中文 Noto CJK 正常）。
  - 注入打印专用 CSS：`.fulltext` 取消 `max-height:520px/overflow:auto`，PDF 会输出完整原文而不是被截断；
    表格/代码块避免跨页断裂。
  - `docai/services.py::send_report_email(..., pdf_bytes, pdf_name)`：在 HTML alternative 之后
    `attach(pdf_name, pdf_bytes, "application/pdf")`。
  - `docai/tasks.py`：生成 HTML 后调用 PDF；PDF 失败只记 warning，**HTML 邮件仍会正常发送**；
    附件名 `<原文件名去扩展名>-AI分析报告.pdf`（过滤 `\\/:*?"<>|`）。
- 验证：
  - 样例报告 PDF：`%PDF-`、5 页、中文/表格/完整原文均可检索，约 145KB。
  - locmem 邮件测试：主题正常，附件 `application/pdf`，中英文文件名正常；收件人多地址正常。
- 部署注意：服务器需已安装 Chromium（`venv/bin/playwright install chromium`）；
  未安装时 PDF 会跳过并写日志，邮件正文不受影响。
- 已重启 `docai` worker；修改 `docai/services.py` 或 `docai/tasks.py` 后必须重启该 worker。

### 19.8 生产部署 — 2026-11-24（/home/hkai/app）
- 本地提交：
  - `a47b84a` feat: AI key tenant isolation, HK insurance news, DocAI PDF attachment
  - `36e29c9` chore: track all Django migrations for deployment
- 首次 `python3 manage.py migrate` 失败：
  `ValueError: Dependency on app with no migrations: tenant`
- 根因：`backend/.gitignore` 默认忽略 `**/migrations/*.py`，只给 aikeys/docai/cards/proposal 开了例外；
  用 `git pull` 部署时 `tenant/system/funds/notify/property` 的迁移文件不在服务器，而新迁移依赖
  `('tenant', '__first__')`，loader 直接报错。
- 修复：`backend/.gitignore` 追加 `!**/migrations/*.py`，把全部 41 个迁移文件纳入 git（commit `36e29c9`），
  服务器 `git pull` 后迁移文件齐全。以后 `git pull` 部署不再需要 tar/scp migrations。
- 服务器 `migrate` 实际应用：
  `aikeys.0001_initial`、`aikeys.0002_aikeysetting`、`cards.0004_cardjob_tenant`、
  `docai.0002_docaijob_tenant`、`proposal.0002_proposaljob_tenant`（其余 app 之前已有记录）。
- `collectstatic` 提示 `rest_framework/js/csrf.js` 重复路径 → 无害，可忽略。
- `manage.py check --deploy` → 0 issues。
- 菜单：
  - `init_ai_key_menu`：创建 `/ai-keys`（menu id=39），授权给 1 个 tenant_manager 角色。
  - `init_tenant_menus`：提示 `/home` 不存在并跳过，不影响本次部署。
- 生产环境仍需完成（部署时未做）：
  1. 前端 `npm ci --legacy-peer-deps && npm run build`（若上次部署早于 AI Key 前端）。
  2. 重启 `hkins-web` + 8 个 `hkins-worker@<queue>`。
  3. 加香港保监局 RSS 新闻源（本地 DB 有，生产需手动加）。
  4. 检查生产 `AiPrompt` 是否覆盖 `news.summary` / `news.brief_md`。
  5. 录入平台/渠道 AI Key，设置回退策略。
  6. 烟测 RAG 租户拒绝、新闻【香港保险】、DocAI 邮件 PDF 附件。
- **加密 Key**：生产 AI Key 表为空时，应在导入任何 Key 前先设置
  `AI_KEY_ENCRYPTION_KEY`；否则会回退 `SECRET_KEY`，以后再换独立加密 Key 将无法解密旧 Key。

### 19.9 生产导入 12 个 QVeris Key（平台池）
- 服务器 AI Key 表初始为空；不需要写新导入逻辑，已有管理命令：
  `python3 manage.py import_qveris_keys_from_env --env-file /tmp/hkins_qveris.env`
  - 默认导入平台池（`tenant=None`），按 Key 去重，只输出掩码；支持 `--dry-run` / `--tenant-code`。
- 已验证来源：`refer-04-hk-fsm-fund/fs_vue_fastapi-ok/backend/.env` 中的
  `QVERIS_API_KEY_01..12` 与本地 DB 平台池 12 个 Key **完全一致**（仅比对，不记录明文）。
- 推荐流程：
  1. 本地从 DB 导出最小 env（只含 `QVERIS_API_KEY_01..12`，权限 600，不打印 Key）：
     `/tmp/hkins_qveris.env`
  2. `scp` 到服务器 `/tmp/`，`chmod 600`。
  3. 确认 `AI_KEY_ENCRYPTION_KEY` 已设置（见 19.8）。
  4. `import_qveris_keys_from_env --dry-run` → 正式导入。
  5. `sync_qveris_credits --platform-only` 刷新余额；失败不影响导入。
  6. 验证 `ApiKey.objects.filter(provider='qveris', tenant__isnull=True).count() == 12`。
  7. `shred -u` 删除服务器与本地临时 env 文件。
- 未把任何 QVeris 明文 Key 写入 MEMORY/git。

---

## 20. Session log — 2026-11-26 (DocAI 邮件/下载增强 + 计划书 page 4 与提取搜索修复)

### 20.1 AI 文件分析：图片邮件收不到 + 原文件/PDF 下载
- 现象：PDF 报告邮件正常；图片分析的邮件阿里云「已发送」有，但 qq/163/企业邮箱都收不到。
- 排查：收件人解析/发信代码没有丢地址；原实现把 3~4 个收件人放在同一封 `To:`，
  图片报告更像营销内容，容易被当成群发/拦截。
- 改动（commit `3024252`、`0a42214`）：
  - `docai/services.py::send_report_email` 改为**每个收件人单独一封**，逐地址记录成功/失败；全部失败才抛错。
  - 邮件同时附：报告 PDF + 上传的原始文件（原文件 >20MB 时跳过原文件，只发报告 PDF）。
  - 新增 `GET /api/docai/jobs/<id>/pdf/`（下载报告 PDF）。
  - 新增 `GET /api/docai/jobs/<id>/original/`（下载原始上传文件）。
  - PC `web/src/views/system/docai/index.vue`：新增 `下载 PDF`；历史「类型」标签和文件名可点击下载原文件。
  - 手机 `web_mobile/src/views/DocAi.vue` + `api/docai.ts`：新增 `下载 PDF` / 历史 `PDF` 按钮。
- 结果：用户重启 `hkins-worker@docai` 后，图片邮件 3 个收件人均收到。
- 部署：改 docai/views/urls 后重启 `hkins-web` + `hkins-worker@docai`；PC/手机前端重新构建。

### 20.2 计划书生成：SynchronousOnlyOperation
- 现象：`RuntimeError: 输入解析失败: ... You cannot call this from an async context - use a thread or sync_to_async`。
- 根因：`runner._run` 已在 `asyncio.run` 里，却直接调用同步 `parse_case()`；AI Key resolver 会查 Django ORM。
  视觉核对 `verify_summary()` 也有同样问题。
- 修复（commit `ebf125e`）：
  - `runner.py`：`await asyncio.to_thread(parse_case, text)`。
  - `p3_full.vision_gate`：`await asyncio.to_thread(verify_summary, shot, case_for_verify)`。
  - `asyncio.to_thread` 会复制 contextvars，tenant_id 不丢。
- 部署：重启 `hkins-worker@proposal`。

### 20.3 第 4 页「新增更改項目」一直找不到
- 现象：page 4 仍在计算，按钮显示 `載入中`；旧逻辑只等约 30s，且 `get_by_role("button", name="載入中")` 未匹配。
- 修复（commit `b62f1e3`）：
  - 新增 `_p4_loading()`：用 DOM 判断**可见**的 `載入中` 按钮。
  - `_open_change_modal()` 改为 deadline 循环，默认最长 **180s**；按钮出现即点击，点后最多等 30s 让「更改項目」下拉出现。
  - `_goto_page4()` 返回第 4 页时也按加载状态轮询（之前只等 3s，容易误判 detached）。
  - 可通过 `conf/env.py` 覆盖：`PROPOSAL_PAGE4_TIMEOUT = '300'`（默认 180，字符串会被转 int）。
    - 服务器 `refer-08-env-from-server/env.py` 目前没有该项，不配也能用默认值。

### 20.4 「提取最大值」搜索：上限 100,000 / 步长 5,000
- 现象：2 年缴、每年 1 万的 BIS，总保费约 20,000，却从 100,000 开始探测；
  且 5,000 以下测不到 → `未能找到任何可行的提取金额（5,000 也失败）`。
- 修复（commit `d768d38`）：
  - 上限改为**总保费**：`amount × period`；`lump/一次过` 按 1 年；仅无法计算时才用 100,000。
  - 步长自适应：`COARSE = min(requested, max(500, min(5000, requested//20)))`；
    小计划自动精修到 `COARSE//5`（最低 100）。
  - 不再把结果向下取整到 `WITHDRAW_STEP`；初始可行直接返回 requested；找不到时用更细步长兜底。
- 用户实测：同一 BIS 单可正常生成，最终提取约 4,600/年（以保單年度 20→50，当时还未修“至保单结束”）。

### 20.5 「至保单结束」被默认成 50
- 现象：输入「自保单20年起，至保单结束，每年提取最大值」，日志却是「由 20 至 50」。
- 根因：非数字的“保单结束”无法解析，`_build_case` 回退默认 `to=50`。
- 修复（commit `3dcffc9`）：
  - `Case` 新增 `withdraw_to_end`；正则识别 `至保单结束/保單結束/保障期满/至期满/保单期满` 等简繁写法。
  - `_build_case`：识别后不再套用 50，写入 `withdraw_to_end=True`。
  - `fill_withdrawal`：`withdraw_to_end` 时选择「至」下拉的**最后一个可见选项**
    （40 岁客户 / 120 岁满期 → 第 80 年），并打印实际选中值（如 `『至』选择最后一项: 80`）。
  - 进度/最终日志显示「至 保單結束」。
  - PC 示例提示词改为：`自保单 20 年起，至保单结束，每年提取最大值`。
- **注意（年龄写法）**：引擎不会自动把年龄换算成保单年度，只按 `withdraw_basis` 切换「保單年度/年齡」。
  - 推荐：`自保单 20 年起，至保单结束` → 选 保單年度 20 + 最后一项 80。
  - 若写 `由60岁起，至120岁` → 选 年齡 60 + 精确 120；**如果年龄下拉没有 120 就会失败**。
    如要用年龄，写 `由60岁起，至保单结束`（选最后一个年龄项）。
  - “120 不存在时自动选最大项”的兜底**尚未实现**，等用户测试后再决定。

### 20.6 本次提交
- `3024252` feat: DocAI per-recipient email, attach original file, PDF download
- `0a42214` feat: DocAI original file download link in history
- `ebf125e` fix: run proposal parsing and vision verify outside asyncio loop
- `b62f1e3` fix: wait for page 4 loading before opening withdrawal modal
- `d768d38` fix: scale withdrawal max search cap and step to plan premium
- `3dcffc9` feat: honor '至保单结束' by selecting policy-end option

### 20.7 待验证 / 下一步
- 用户重测「至保单结束」：确认日志 `『至』选择最后一项: 80`，最终区间为年度 20→80。
- 如改用年龄写法，先确认年龄下拉是否有 120；没有就沿用年度写法，或加“超范围自动选最大项”兜底。
- 部署清单：`hkins-web` + `hkins-worker@docai` + `hkins-worker@proposal`；PC/手机前端重新构建。

---

## 21. Design decision — 2026-11-26 (渠道自有保险公司账号 + 计划书权限模型) [已按简化版实现]

> ⚠️ **2026-12-02 更新：已按“方案 1（渠道共享账号）”最小范围实现，见 §30。**
> 下文是当时的完整设计，其中**未实现**：per-channel fallback 开关、权限点矩阵、
> 主管/员工历史可见性、用量提醒、多账号池。以后不要再按完整版实施。
>
> 状态：**仅讨论定稿，尚未编码 / 未迁移 / 未提交**。实现前先看本节。
> 目标：渠道可配置自己的保险公司账号；按渠道开关决定是否允许回退平台账号；
> 同时控制“谁能生成计划书”和“主管能看哪个部门的历史”。

### 21.1 背景与开关语义
- 现状：`InsurerPortal` 是全局表，仅超管 CRUD；计划书页列出所有 enabled portal；
  所有渠道实际共用同一批保险公司账号（`ProposalJob.portal` 指向全局 portal）。
- 语义（对齐 AI Key 的 `fallback_to_global`）：
  - 渠道自有账号优先；
  - 没有自有 + `allow_platform_portal=ON` → 用平台账号；
  - `OFF` → 直接失败并提示“请先配置保险公司账号”。
- 内部用户 / 超管不受渠道开关限制，继续用平台账号。
- **决定：按渠道开关**（不是只做全局开关）；默认 ON 兼容现状，后续逐渠道关闭。

### 21.2 数据模型（建议）
- `InsurerPortal` 增加可空 `tenant`：NULL=平台账号；有值=渠道自有。
- `code` 从全局唯一改为 `(tenant, code)` 唯一。
- 密码必须像 `ApiKey` 一样加密存储、脱敏显示；UI **只写不读**
  （保存后只显示“已配置/掩码”），经理也只能替换不能查看明文；记录修改人与时间。
- `ProposalJob` 建议增加：
  - `dept_id`（创建时快照，用于部门历史可见性；可选 `dept_name` 便于展示）；
  - `credential_source`（own/platform）便于审计；portal 本身已有。
- 先按“一个渠道 + 一个保险公司一条账号”设计；以后需要多账号再放开。

### 21.3 权限与角色（不加 Clerk）
- 区分“岗位角色”和“能力权限”；不加第四个 Clerk 角色，用权限点 / 按人开关。
- 建议权限点：
  - `proposal.generate`（能否提交计划书）
  - `proposal.portal.manage`（管理本渠道保险公司账号）
  - `proposal.history.view_all`（看全公司历史）
  - `proposal.history.view_dept`（看本部门历史，含下级部门）
- 默认矩阵：
  - **经理**：generate + portal.manage + history.view_all
  - **主管**：generate + history.view_dept（本部门 + 下级；不能改账号）
  - **员工**：默认**无** generate，需经理逐人勾选“允许生成计划书”；历史只看自己
- 批量授权可增加功能角色“计划书操作员”（叠加角色，不是第四级）；
  最终判定仍以权限点为准，避免两套真相源。
- 能力字段必须挂在**渠道-用户关系**上（或通过租户角色授权），不要放全局 User，避免多租户串权。
- 前端隐藏菜单/按钮 + 后端 API 强校验（`create_job` 必须校验 `proposal.generate`）。

### 21.4 历史可见性
- “本部门”定义为**本部门 + 下级部门**（复用现有 Dept 树，如 `Users.recursion_all_dept`）。
- 推荐在 `ProposalJob` 创建时**快照 dept_id**，避免员工调岗后历史可见范围漂移；
  若接受“跟随当前部门”，也可查询时按 `job.user.dept_id`，但需明确该规则。
- 主管无部门：默认只看自己；跨部门时由经理临时授予 `history.view_all`。
- 内部/平台用户：不受渠道 dept 限制，按平台角色看自己的或全部平台任务。
- **列表、详情、下载必须共用同一个 `can_view_job(user, job)`**：
  - 现状 `jobs` / `job_detail` / `job_pdf` 都是 `user=request.user`；
  - 加部门/全公司可见后，若不改下载接口，主管能在列表看到下属记录但下载 404；
  - 签名下载 token 也要走同一权限判断，防止猜到 id 就能下。

### 21.5 并发与浏览器 profile 隔离（关键）
- `Portal` 使用**持久化 browser profile**，且 `login()` 发现已登录会跳过登录。
  多渠道共用同一个 `.browser_profile` 时，B 渠道任务可能复用 A 渠道会话 → **用错账号出单**。
- 上渠道自有账号前必须：
  1. 每个 portal（或每个 tenant）独立 profile 目录；
  2. 任务开始校验当前登录账号是否匹配，或强制重新登录/清理会话。
- 平台账号即使允许同时登录，也建议**按 portal 账号串行**（Redis 锁 / 按 portal 分队列），
  避免同一公司账号多人同时跑导致串单 / 会话互相影响。
- 当前 proposal worker 默认 `CONCURRENCY=1`，暂时天然串行；以后扩并发必须加锁。
  不同 portal 可并行。

### 21.6 上线顺序（建议）
1. 加 tenant 字段 + 密码加密 + 独立 profile + 权限点 / CRUD。
2. `allow_platform_portal` 默认 ON，保持现状。
3. 选一个渠道试点自有账号，验证 profile 隔离、串行、出单归属。
4. 再逐个渠道关闭平台回退。

### 21.7 已确认 / 待确认
- 已确认：按渠道开关；“user”=渠道（公司），由角色/权限控制谁能编辑；
  主管看本部门（含下级）而不是全公司。
- 待确认：门户登录是否有 OTP/验证码；平台账号出的建议书是否归属到平台代理；
  是否需要“按保险公司分别授权”（当前先按渠道统一）。

---

## 22. Design decision — 2026-11-26 (DocAI 员工权限改为渠道级覆盖 + 用量提醒) [已废弃]

> ⛔ **2026-12-02 废弃：本方案不再实施。** 需求最终定为「所有渠道用户（经理/主管/员工）统一开放」，
> 不按渠道/按人控制。实际实现见 §29；**以后不要再按 §22 去做渠道级覆盖或用量提醒。**

> 状态：讨论通过，**2026-11-26 22:10 决定今天不实现**（用户明天有会）。
> 下次会话按本节实施。方向与 §21 一致：能力按渠道/按人控制。

### 22.1 决定
- 允许渠道员工使用「AI 文件分析」，但**按渠道开放**，不全局一刀切。
- 把 `DocAiSetting.allow_member` 从“全局单例”改为“**全局默认值 + 渠道级覆盖**”。
- 增加**用量提醒**（QVeris 余额/使用量），先做可见/提醒，硬限额可后续加。

### 22.2 背景 / 理由
- DocAI 的 QVeris 用 `resolver.candidates(job.tenant_id, "qveris")`，只查渠道池，
  **不会回退平台 QVeris**；员工使用消耗渠道自己的额度，不花平台 QVeris。
- 但 DeepSeek / VLLM 仍走 `get_single()`，`fallback_to_global=ON` 时会回退平台；
  若要“谁用谁付费”，渠道需配置自己的 DeepSeek/VLLM，或对该渠道关闭回退。
- 额度属于渠道，决定权应给渠道经理：有的想省额度就关，有的想放开就开。

### 22.3 建议模型 / 权限
- 新增 `DocAiTenantSetting`（每渠道一条，tenant 唯一）：
  - `allow_manager`（默认 True）
  - `allow_supervisor`（可选；当前 supervisor 被算进 member，实施时决定是否独立）
  - `allow_member`（默认跟随全局；建议先 False，由渠道经理按需开）
  - `updated_by` / 更新时间，便于审计。
- `access_info(user)` 顺序：
  1. superadmin → 允许；
  2. internal → 全局 `allow_internal`；
  3. tenant_manager → 渠道设置（无则全局）；
  4. tenant_supervisor → 渠道设置（若独立）否则按 member；
  5. 其他 tenant 用户 → 渠道 `allow_member`（无则全局 `allow_member`）。
- API：
  - 超管可改全局默认（现有 `/api/docai/settings/`）；
  - 渠道经理可改**自己渠道**开关（新增接口，不能改别家、不能改全局）。
- 前端：
  - 超管「AI 文件分析设置」保留全局默认；
  - 渠道「设置」页加“允许员工使用 AI 文件分析”开关；
  - 无权限用户仍隐藏菜单/按钮，后端强校验。

### 22.4 用量提醒（先轻量）
- AI Key 页面已有 QVeris `remain_credit` / `used_count`；DocAI 页可显示本渠道本月分析次数。
- 提醒方式（先选一种）：
  - 低余额/低额度时在页面 banner 提示渠道经理；
  - 或复用通知/邮件给渠道经理（阈值如剩余 20%）。
- 可选（后续）：每渠道每日/每月次数上限、每用户频率限制。
- `sync_qveris_credits` 已有，可作为余额刷新来源。

### 22.5 实施清单（下次）
1. 模型 + 迁移：`DocAiTenantSetting`。
2. `docai/permissions.py::access_info` 接入渠道覆盖；新增/调整 settings API 权限。
3. 前端：超管全局默认 + 渠道经理渠道开关；无权限隐藏与提示。
4. 用量展示/提醒（先 banner/通知，不先做硬限额）。
5. 测试：manager 开/关、member 允许/拒绝、跨渠道隔离、superadmin/internal 不受影响。
6. 部署：migrate + 重启 `hkins-web`（+ `hkins-worker@docai` 如涉及）；前端重新构建。

### 22.6 注意
- 不要默认全局打开影响所有渠道；先给有自有 QVeris Key 的渠道开。
- 渠道没 QVeris Key 时员工会收到“当前渠道未配置可用的 QVeris Key”，不会误用平台 QVeris。
- 当前 DocAI 历史是“只看自己”，员工开放后不会看到别人的文件；主管看部门记录属后续（参考 §21.4）。

---

## 23. Session log — 2026-11-27（DocAI 邮件被反垃圾拦截 + 移动站 413）

### 23.1 症状 / 根因
- 用户用 `mark@miracleark.com.cn`（阿里企业邮）从「AI 文件分析」发报告给多人：
  `orders@miracleark.com.cn`（**同域**）收到；`1447397148@qq.com` / `zhangwei2506@163.com`
  / `zmc@med160.com` / `cjy@med160.com`（**外域**）都没收到。
- 发件端（阿里邮后台 / Outbox）全部显示“成功 / 已发送”——**那只表示已交给 SMTP，不等于投递成功**。
- 收件端（med160）日志：`"antispamInterceptionReason": "命中反垃圾内容检测"`、
  `"directions": "from-outside"`，结果“失败，已被反垃圾系统拦截”。→ **内容级**反垃圾，
  不是 SPF/DKIM/IP 问题。同域 `orders@` 走本地投递、不过外部过滤，所以能收到。
- 触发点（均为内容信号）：主题带随机文件名（`AI 分析报告 - mmexport1795705903862.jpg`）、
  附件名 `mmexport…jpg`、纯图片 + 极小正文、14 秒内相同内容连发 5 封且同一发信 IP。

### 23.2 修复（commit `8778408`，文件 `docai/services.py` + `docai/tasks.py`）
- **主题**改为固定干净文案：`AI 文件分析报告 · YYYY-MM-DD`（不再拼接原始文件名）。
- **附件重命名**：PDF → `AI分析报告-YYYYMMDD.pdf`；原件 → `分析原始文件.<ext>`
  （正文展示名用正则把 `mmexport\d+` 前缀换成“上传文件”）。
- `send_report_email(...)` 新增 `text_body` 参数，正文放真实纯文本
  （问候 + 分析全文截断 20000 字 + 免责说明），不再只有“请使用支持 HTML 的邮箱查看”。
- 仍保持“每个收件人单独一封”，避免多收件人被判定群发。

### 23.3 部署 / 复测
- 重启 docai worker 加载新代码：`sudo systemctl restart hkins-worker@docai.service`
  （worker 服务族：`hkins-worker@{default,docai,funds,fund-analysis,news,proposal,cards,cards-io}.service`）。
- 仍建议核对 `miracleark.com.cn` 的 **SPF / DKIM / DMARC**；内容修复无法弥补认证失败。
- 让收件人把 `mark@miracleark.com.cn` 加白；复测**只发 1 封**给 `cjy@med160.com`，看 `详情` 里的 SMTP 回执。

### 23.4 附：移动站上传 413
- `ai.favor100.site`（移动端）nginx server 块缺 `client_max_body_size`，默认 1M，上传报 413；
  `hkai.favor100.site` 有 `10M` 所以正常。
- 修复：在 `ai.favor100.site` 的 server 块加 `client_max_body_size 10M;`，
  然后 `sudo nginx -t && sudo systemctl reload nginx`。

---

## 24. Session log — 2026-11-28（移动端示例提示词 + 建议书第 2 页稳定性）

### 24.1 移动端点产品名 → 自动填入示例提示词（commit `8a9bd9e`）
- 文件：`web_mobile/src/views/Proposal.vue`。
- 与 PC 对齐：点击产品名调用 `buildExample(p)`，按产品/档位/年期生成提示词，
  填入「客户资料」textarea，滚动到输入框并 focus，方便继续修改。
- 组别储蓄险（`儲蓄|储蓄|年金`）用「每年保费 1 万美元」并追加提取说明；
  其他产品用「保额 100 万美元」。
- 产品名右侧显示「示例」提示；`npm run build` 已通过。

### 24.2 建议书 `#sumInsured` 偶发 timeout（commit `d96f731`）
- 症状：生成「尚悦人生（特選計劃）」时偶发
  `TimeoutError: Locator.wait_for: Timeout 5000ms exceeded ... #sumInsured hidden/disabled`；
  重跑 PC/移动端均成功 → **不是产品配置问题，而是门户计算慢造成的竞态**。
- 根因：选完计划后门户会在服务端重算第 2 页「計劃詳情」，期间 `#sumInsured`
  处于 hidden + disabled；原代码只等 `visible` 且固定 5s。
- 修复（`engine/config.py` + `engine/p2_page2.py`）：
  - 新增 `PAGE2_FIELD_TIMEOUT`（env：`PROPOSAL_PAGE2_TIMEOUT` / `PAGE2_FIELD_TIMEOUT`，默认 60s）。
  - `fill_sum_insured()` 轮询等待 **visible + enabled**，等待时打印日志；
    超时抛清晰 `StepError`（提示计划未选中或门户仍在计算）。
  - 填完后校验金额（容忍 `1,000,000.00` / 货币前缀），不一致即失败。
  - 顺手修复 standalone P2 runner 漏传 `select_category` 参数的问题。
- 注意：所有产品共用 `fill_sum_insured`，因此 PWL / LD / PHPS / PHP / PHPE / BIS
  全部受益；BIS 的「每年基本保費」也是同一个 `#sumInsured`。

### 24.3 下拉选项等待硬化（本次提交）
- 文件：`engine/p2_page2.py` + `engine/p3_full.py`。
- 问题：第 2 页原来用固定 sleep（1.2s / 1.5s / 1.8s / 0.6s）等 產品/計劃/級別
  下拉加载；门户慢时按钮已可点但选项还没渲染，仍可能选不到目标。
- 修复：
  - 新增 `_wait_for_options()`：等待 `[role='option']:visible` 出现；支持按 token
    等待目标项（例如 `LD1P20`、`居住國家A - 標準`），超时抛 `StepError` 并列出可见项。
  - `select_product` 等产品代码；`select_plan` 按 tier/period 的 `plan_tokens` 等；
    `select_level` 按 region 对应的 canonical 级别文案等。
  - 删除 `p3_full.run_web()` 与 P2 runner 中上述固定 sleep。
  - P2 runner 现在也按 `rules.field_enabled(product, "level")` 决定是否选级别，
    与主流程一致（LD/危疾/储蓄险会跳过）。
- 仍有固定短等待的地方：第 4 页现金提取编辑框 6–8s（`p3_full.py`），
  但进入第 4 页前已有 `PAGE4_LOAD_TIMEOUT`（默认 180s）兜底。

### 24.4 部署 / 验证
- 重启 proposal worker：`sudo systemctl restart hkins-worker@proposal.service`。
- 可选调参：`PAGE2_FIELD_TIMEOUT=90`（门户/网络特别慢时）。
- 已做：`python -m py_compile` 两个引擎文件、`_wait_usable` / `_wait_for_options`
  的 stub 单测；真实门户复测仍建议覆盖 LD 特選/特級 + BIS。

## 25. Session log — 2026-12-01 (香港保险新闻源：关键词过滤 + 险企官网/新闻稿)

### 25.1 RSS 源支持关键词过滤（commit `5f2b0f4`）
- `funds/news.py` 新增 `_filter_by_keywords()`：对 title + summary 做子串匹配，兼容中文
  （原 `filter_items` 用 `\b`，对 CJK 无效）。
- `collect()`：RSS 源配置了 `keywords` 时先取 `limit*3`，过滤后再截断；内置源逻辑不变。
- 用途：信报 `hkej` 等 RSSHub 源可只保留保险相关，建议繁体关键词：
  `保險,保監局,理賠,保費,年金`（与简体标题不互通）。

### 25.2 新增内置源：HKFI 保联
- 键名 `hkfi`，显示「香港保险业联会」，来源
  `https://www.hkfi.org.hk/zh-cn/media-release`（繁体把 `zh-cn` 换 `zh`）。
- 官网是 Framer 站点、没有 RSS；`fetch_hkfi()` 解析列表页 `h6`（标题 + `dd/mm/yyyy` 日期），
  向上找同时含标题与日期的祖先块，兼容桌面/平板/手机 SSR 重复节点（按 URL 去重）。
- 该源更新慢；内置源命中不足 5 条会触发 Smart Fill，混入非匹配项（带 ⚠️），
  所以 HKFI 建议「关键词」留空。

### 25.3 新增险企官网/新闻稿内置源（commit `0241990`）
| 键名 | 显示名 | 来源 | 解析方式 |
|---|---|---|---|
| `aia` | 友邦香港 | aia.com.hk media-centre/press-releases | 通用列表解析 |
| `prudential` | 保诚香港 | prudential.com.hk/tc/about-us/newsroom/ | 通用列表解析 |
| `axa` | AXA 安盛 | axa.com.hk/zh/news-room/{年} | 页面内嵌 JSON |
| `yflife` | 万通保险 | yflife.com/tc/blog/ | 博客，日期取图片路径 `YYYYMMDD` |
| `yflife_news` | 万通保险新闻稿 | yflife.com/sc/about-us/newsroom/ | `<a>` 文本前缀日期 + 标题 |

- AIA / 保诚共用 `_fetch_insurer_listing()`：服务端列表，向上找含日期的祖先块；
  支持 `YYYY年M月D日` 与 `DD-MM-YYYY`；按日期倒序、URL 去重。
- AXA：`fetch_axa()` 用正则提取 `formattedDate/url/publishDate/title`，抓当年+去年；
  站点偶发很慢，`timeout=40`。
- 万通 newsroom 是官方「新聞發佈」，比 blog 更适合当正式新闻源；blog 与 newsroom 两个源都保留，
  只想留官方新闻稿可在后台停用 `yflife`。
- 中文关键词过滤均可用（如 `--keyword 危疾` / `醫療`）。

### 25.4 未接入 / 部署
- **Manulife 宏利**：服务器请求返回 `403 Access Denied`（Akamai），需 Playwright 或找 API。
- **FWD 富卫**：列表 JS/接口动态渲染，HTML 无文章列表，需 Playwright 或找 API。
- 种子 `init_news_sources.py` 已加入 sort 6–11；DB 起来后执行：
  `./venv/bin/python backend/manage.py init_news_sources`。
- 生产部署：
  ```bash
  sudo -u hkai /home/hkai/app/venv/bin/python /home/hkai/app/backend/manage.py init_news_sources
  cd /home/hkai/app/web && npm ci && npm run build
  sudo systemctl restart hkins-web hkins-worker@news
  ```
  （前端下拉新增了 `aia/prudential/axa/yflife/yflife_news`，必须重建 dist。）
- 验证：各源 `fetch_news.py --source <key> --limit 5 --no-save` 均实测通过；
  `py_compile` 与 `manage.py check` 通过。本地 PostgreSQL 未启动，未写库。

### 25.5 修复：摘要只取前 60 条导致末尾来源被截（本次）
- 症状：10 个源全启用、万通排最后（sort 10/11）时，摘要始终不提万通。
- 根因：`news.synthesize()` 用 `items[:60]` / `items[:30]`；`collect()` 按 source.sort
  顺序拼接，总数 77 > 60，万通条目被整体截掉，模型根本没看到。
- 修复：新增 `_pick_balanced(rows, cap)`，按 `src_name` 轮询取样（每源先各取 1 条，
  再取第 2 条…）；`slim` / `small_slim` 改用平衡取样，不再依赖条数/排序凑 60。
- 实测（模拟 77 条）：60 条覆盖为 华尔街 9 / 36kr 8 / 腾讯 8 / HN 8 /
  5 家险企各 5 / 保监局 1 / HKFI 1，万通已进入前 60。
- 注意：平衡取样保证「数据可见」，摘要最终是否提及仍由 LLM 按「1–3 句、取重要」
  决定；若仍漏，再在 `news.summary` / `news.brief_md` 提示词加「覆盖多家险企」。
- 生效：重启 `hkins-web` + `hkins-worker@news`；来源条数/排序无需再为 60 条上限调整。

## 26. Session log — 2026-12-01 (时区改为上海 / env 可配置)

### 26.1 改动
- `application/settings.py`：
  - `TIME_ZONE = locals().get("TIME_ZONE", "Asia/Shanghai")`
  - `CELERY_TIMEZONE = locals().get("CELERY_TIMEZONE", TIME_ZONE)`
  - 提醒时间注释改为「应用时区」。
- `conf/env.example.py` 增加 `TIME_ZONE = "Asia/Shanghai"`（tracked）；
  `conf/env.py` / `conf/env_server.py` 同步（这两个文件在 `.gitignore`，需在服务器手动改）。
- `dvadmin/notify/scheduler.py`：内置每日提醒调度器不再硬编码 Bangkok；
  `_bangkok_now` → `_local_now`，时区取 `settings.TIME_ZONE`，日志/注释同步。
- `dvadmin/notify/views.py`：`tz` 默认改为 `CELERY_TIMEZONE` 或 `TIME_ZONE`。
- `dvadmin/property/ai_views.py`：`_bangkok_today` → `_local_today`，AI 提示词用 `settings.TIME_ZONE`。

### 26.2 注意
- 代码层已无 `Asia/Bangkok` 引用（grep 通过）。
- `NOTIFY_SEND_HOUR` 现在按**上海时间**解释：保持 `9` = 09:00 上海；若想维持原绝对时刻
  （曼谷 09:00 = 上海 10:00）改成 `10`。后台 `SystemConfig.notify_send_hour` 优先于 env。
- `USE_TZ=False`：历史 naive 时间不会自动平移，只有新写入的时间用上海时区。
- **服务器 OS 时区**仍需设置：`sudo timedatectl set-timezone Asia/Shanghai`，
  否则用 `datetime.now()` 的代码（`funds/schedule.py`、`tenant/dashboard.py` 等）仍按旧时区。
  （本机 `date` 已是 CST +0800。）
- 生效：重启 `hkins-web`（内置调度在 web 进程）与各 Celery worker。
- 验证：`settings.TIME_ZONE` / `CELERY_TIMEZONE` 均为 `Asia/Shanghai`，`_local_now()` 返回 +08:00；
  `py_compile` 与 `manage.py check` 通过。

## 27. Session log — 2026-12-01 (AI 文件分析支持文本输入)

### 27.1 后端
- `DocAiJob.KIND_CHOICES` 增加 `("text", "文本")`；新增迁移
  `docai/migrations/0003_alter_docaijob_kind.py`（仅 choices，无表结构变化）。
- `docai/views.py::analyze`：支持 `POST text`（JSON / form 均可）。无文件时 `kind="text"`，
  `content_text=text`，`filename=_text_filename()`（取首行前 40 字，如 `文本：...`）。
  文本上限 `MAX_TEXT_CHARS=60000`；文件与文本至少提供一个。
- `docai/tasks.py::run_docai`：`kind=="text"` 时跳过文件解析，直接用 `content_text`；
  邮件不附带原始文件（`original_bytes=None`）；报告/PDF/邮件流程不变。
- `docai/services.py`：`render_report_html` 对 text 使用「输入原文内容 / 用户输入文本 /
  基于文本输入」；邮件主题改为中性的「AI 分析报告」；默认 Prompt 文案加入「纯文本」。
- `docai/views.py::original_file`：text 任务下载为 `.txt`（内容取 `content_text`）。

### 27.2 前端
- PC `web/src/views/system/docai/index.vue`：新增「上传文件 / 粘贴文本」切换；
  文本 textarea（60000 字、word-limit）；提交按模式调用 `analyzeDoc` / `analyzeDocText`；
  历史类型显示 PDF/图片/文本，文本类型可下载 `.txt`。
- Mobile `web_mobile/src/views/DocAi.vue`：同样新增模式切换与文本输入。
- API：`web/src/views/system/docai/api.ts`、`web_mobile/src/api/docai.ts` 新增 `analyzeDocText()`。

### 27.3 验证 / 部署
- `py_compile`、`manage.py check`、`makemigrations --check docai` 通过；
  `web` 与 `web_mobile` 的 `npm run build` 均成功。
- 部署：`python manage.py migrate docai`（应用 0003）；重启 `hkins-web` 与
  `hkins-worker@docai`；前端重新构建 dist。
- 本地 DB 未启动，未实际跑分析任务；上线后建议用一段短文本提交，确认报告、邮件、
  历史记录与 `.txt` 下载均正常。

## 28. Session log — 2026-12-01 (计划书生成：日志时间戳/步骤耗时 + 前端实时进度)

### 28.1 后端
- `proposal/tasks.py`：
  - 新增 `_wall_clock()`，按 `settings.TIME_ZONE` 生成时间戳（不依赖服务器 OS 时区）。
  - 每条日志前缀：`[HH:MM:SS +累计MM:SS Δ距上步MM:SS]`，可直接看出每步耗时。
  - 成功 / 需人工 / 失败分别追加 `✅ 完成，总耗时…`、`⚠️ 需人工处理…`、`❌ 失败…`。
- `proposal/views.py::_serialize_job` 增加：
  - `current_step`：日志最后一行；
  - `elapsed_seconds`：`started_at` → `finished_at`/当前；
  - `started_at`。

### 28.2 前端
- PC `web/src/views/system/proposal/index.vue`：
  - 当前任务显示「已运行 X分Y秒」+「当前步骤」；
  - 日志自动滚动到底部；
  - 历史增加「进度」列（已运行/等待/用时 + 最新步骤 tooltip）；
  - 操作增加「详情」；有 queued/running 任务时历史每 4s 自动刷新。
- Mobile `web_mobile/src/views/Proposal.vue`：同样显示已运行/当前步骤；
  历史自动刷新；点击历史项查看日志。

### 28.3 验证 / 部署
- `py_compile`、`manage.py check` 通过；`web` 与 `web_mobile` 的 `npm run build` 成功。
- 部署：重启 `hkins-web` 与 `hkins-worker@proposal`；重新构建两个前端 dist。

## 29. Session log — 2026-12-02 (DocAI：所有渠道成员统一开放；废弃 §22)

### 29.1 需求 / 决定
- 需求：「AI 文件分析」从“仅渠道经理”改为**所有渠道成员（经理/主管/员工）都能用**。
- 决定：**不采用 §22 的渠道级覆盖 + 用量提醒方案**（过度设计）。直接对渠道用户统一开放。
  - §22 已在原章节标注**废弃**，以后不要再实现。

### 29.2 后端
- `backend/dvadmin/docai/permissions.py::access_info`：
  - superadmin → 始终允许；
  - `internal` → 仍受全局 `allow_internal` 开关控制；
  - 任何 `tenant_id` 非空的渠道用户 → **直接允许**（不再看 `allow_manager` / `allow_member`）；
    `tier` 仍区分 `manager` / `supervisor` / `member`，仅用于展示/统计。

### 29.3 前端（超管控制台）
- `web/src/views/admin/dashboard/index.vue`「AI 文件分析权限」面板：
  - **只保留「内部用户」开关**，移除「渠道经理」「渠道成员」两个开关；
  - 说明文字改为“渠道用户默认全部开放”。
- 模型 `DocAiSetting.allow_manager` / `allow_member` **字段保留但不再生效**；不改库、无需迁移。

### 29.4 提交 / 部署
- 提交：`07b2dd4 feat(docai): open AI analysis to all channel members`。
- 部署：重启后端（`hkins-web`）+ 重新构建 `web` dist；无需 `migrate`；移动端无改动（走同一 API）。

### 29.5 注意
- 渠道用户目前是**无条件开放**，超管无法再单独关闭渠道经理/成员；若要关闭需改回代码或后续重做渠道级开关。
- 渠道用户消耗的是**本渠道 QVeris 额度**（见 §22.2），不会用平台额度。

## 30. Session log — 2026-12-02 (计划书：渠道自有保险公司账号，方案 1 简化版)

### 30.1 已确认需求 / 决策
- **方案 1：渠道共享账号**。一个渠道一套保险公司登录，经理配置一次，被授权员工共用，员工看不到密码。
- 渠道没配自有账号时：**直接拒绝，不回退平台账号**；前台给提示。
- 账号维护：**渠道经理自配**（本渠道）。
- 谁能生成：**渠道经理默认可以**；经理可**按员工**指定（不是按角色一刀切）。
- 密码：**加密存储**（复用 `aikeys/crypto.py`）。
- 双重角色（渠道经理 + internal）：**默认按渠道范围**，不混用平台账号。
- 不做：§21 的 fallback 开关、权限点矩阵、部门历史可见性、用量提醒、多账号池。

### 30.2 数据模型 / 迁移
- `proposal.InsurerPortal`：
  - 新增 `tenant`（NULL=平台，有值=渠道自有）；`code` 改为按渠道唯一（并保留平台唯一约束）。
  - `password` 改为加密存储（TextField），新增 `password_mask`；`set_password()` / `get_password()` 复用 aikeys crypto，兼容历史明文。
- `system.Users`：新增 `can_generate_proposal`（默认 False），仅用于渠道经理指定员工。
- 迁移：
  - `proposal/0003_alter_insurerportal_options_and_more.py`（schema）。
  - `proposal/0004_encrypt_portal_passwords.py`（把现有平台密码加密）。
  - `system/0010_users_can_generate_proposal.py`。

### 30.3 后端接口 / 权限
- `proposal/permissions.py`：
  - `proposal_scope(user)`：平台 / 渠道；双重角色优先渠道。
  - `can_generate(user)`：superadmin / internal（平台） / 渠道经理 / 被指定员工。
  - `can_manage_portals(user)`：仅渠道经理。
- 新增 `GET /api/proposal/access/`（前端门禁：allowed / can_manage / scope / has_portal）。
- `GET /api/proposal/portals/`：按 scope 只返回平台或本渠道的启用账号。
- `POST /api/proposal/jobs/`：强校验 portal 归属；渠道无账号直接拒绝。
- 渠道经理接口（`TenantManagerPermission`）：
  - `GET/POST /api/proposal/tenant/portals/`
  - `PUT/PATCH/DELETE /api/proposal/tenant/portals/<id>/`
  - `GET/POST /api/proposal/tenant/users/`（列员工 / 指定 `can_generate`）
- 超管 `/api/proposal/admin/portals/` 现在只管理**平台账号**（tenant=NULL）。
- 下载 `job_pdf` 权限从 `is_internal` 改为 `can_generate`（仍只允许下载自己的任务）。

### 30.4 引擎 / 运行隔离
- `tasks.py`：传给 Playwright 的凭据改为 `portal.get_password()`，并带 `data_dir`。
- `engine/portal.py`：支持 `creds["data_dir"]`；浏览器 profile 按 **portal id** 隔离
  （`proposal_data/browser_profile/portal_<id>`），避免不同渠道串登录态。
- proposal worker 仍 `-c 1`，同一 portal 天然串行。

### 30.5 前端（桌面）
- `views/system/proposal/index.vue`：
  - 进入页面先查 `access`；无权限显示提示。
  - 渠道无账号：显示“请先配置本渠道保险公司账号”，提交不可用。
  - 经理多两个按钮：「保险公司账号」（本渠道 CRUD，密码只写）、「生成权限」（按员工开关）。
- `layout/tenant/index.vue`：侧栏「计划书生成」改由 `getProposalAccess()` 控制（不再只按 internal）。
- `admin/portals/index.vue`：文案注明此页只维护平台账号。
- `web` 构建通过。

### 30.6 部署（必须）
1. `../venv/bin/python manage.py migrate`（proposal 0003/0004 + system 0010）。
2. `../venv/bin/python manage.py init_proposal_menu`（把 `/proposal` 菜单授权给 internal + tenant_manager/supervisor/emp；否则渠道用户会 404）。
3. 重启 `hkins-web` 与 `hkins-worker@proposal`。
4. 重新构建并部署 `web` dist。
5. 生产需确保 `AI_KEY_ENCRYPTION_KEY` 稳定（否则已加密密码会解不开）。

### 30.7 注意 / 后续
- 现有 internal+tenant 双重角色用户默认走渠道范围，若其渠道未配账号会被拒绝；需要时给该渠道配置账号即可。
- 未实现：经理查看下属历史、一个渠道多套同公司账号、平台账号回退开关。需要时再加。

### 30.8 Mobile 补齐（2026-12-02）
- 原因：移动端 `Home.vue` 之前只在 `isInternal` 时显示「计划书生成」，且路由 `meta.internal=true` 会拦截渠道用户。
- 修复：
  - `stores/auth.ts` 增加 `proposalAllowed` / `proposalChecked` / `fetchProposalAccess()`（同 docai）。
  - `Home.vue` 改为按 `auth.proposalAllowed` 显示入口。
  - `router/index.ts` 去掉 `/proposal` 的 `internal: true`。
  - `Proposal.vue` 进入先查 access：无权限/无账号给提示；有权限才加载公司/产品/历史。
  - 渠道账号配置仍只在电脑版「计划书生成 → 保险公司账号」；移动端只做生成。

## 31. Manual test plan — 计划书渠道自有账号（方案 1）

> 前置：已 `migrate`、`init_proposal_menu`、重启 `hkins-web` + `hkins-worker@proposal`、部署新 `web`；渠道用户**重新登录**。
> 测试账号建议：平台 internal（无 tenant）1 个；渠道 A 经理、员工 A1（未授权）、员工 A2（授权）；渠道 B 经理 1 个。

### 31.1 平台内部用户（回归）
- [ ] 登录平台 internal，侧栏/首页仍有「计划书生成」。
- [ ] 公司下拉**只出现平台账号**，不出现任何渠道账号。
- [ ] 选平台公司能正常生成并下载 PDF。

### 31.2 渠道经理：配置账号
- [ ] 渠道 A 未配账号时，打开「计划书生成」提示“请先配置本渠道保险公司账号”。
- [ ] 点「保险公司账号」新增一套账号（名称/代号/账号/密码/启用），保存成功。
- [ ] 列表显示“密码：已设置”，但**不回显明文**。
- [ ] 编辑时密码留空保存，原密码不变（仍能生成）。
- [ ] 下拉出现该渠道公司；平台账号**不出现在渠道下拉**。
- [ ] 经理自己可以直接生成，任务 `ProposalJob.user` = 经理。

### 31.3 员工授权
- [ ] 经理打开「生成权限」，勾选员工 A2，保存成功。
- [ ] A2 重新登录后侧栏/首页出现「计划书生成」。
- [ ] A2 下拉只看到渠道 A 的公司；能生成；任务 `user` = A2（便于审计）。
- [ ] A1 未授权：侧栏无入口；直接访问 `/proposal` 显示“没有计划书生成权限”。
- [ ] 经理把自己以外的员工取消勾选后，对方刷新即无入口/无权限。
- [ ] 渠道经理在「生成权限」里的开关不可被取消（默认拥有权限）。

### 31.4 无账号 / 拒绝
- [ ] 渠道未配账号时，即使有人被授权，提交仍被后端拒绝并提示配置。
- [ ] 渠道账号全部停用后，下拉为空，提交不可用；后台直接调接口也被拒。
- [ ] 渠道不会自动回退到平台账号（用渠道账号 id 之外的平台 id 提交应被拒）。

### 31.5 跨渠道隔离
- [ ] 渠道 A 经理看不到渠道 B 的账号（列表/下拉均无）。
- [ ] 用 A 的登录直接请求 B 的 `tenant/portals/<id>/` 编辑/删除 → 拒绝。
- [ ] 用 A 的登录提交 `portal_id` = B 的账号 → 拒绝。
- [ ] A 员工看不到 B 的公司；B 员工看不到 A 的公司。

### 31.6 下载 / 密码 / profile
- [ ] A2 只能下载**自己**的任务 PDF；访问他人任务 id 返回拒绝。
- [ ] 取消 A2 授权后，其旧下载链接（token）也失效。
- [ ] 数据库里 `dvadmin_insurer_portal.password` 是密文（不是明文）；平台旧密码迁移后仍能正常登录生成。
- [ ] 先渠道 A 生成一次，再渠道 B 生成一次：B 不会复用 A 的登录态（日志/截图中登录账号正确；两个任务都成功）。
- [ ] 同一渠道账号被两人同时提交：任务排队串行，不串号、不并发抢同一个 profile。

### 31.7 菜单 / 管理页回归
- [ ] 超管控制台「保险公司系统」只显示平台账号，渠道账号不在此页。
- [ ] 老 internal 用户仍能按原方式使用平台账号生成。
- [ ] 渠道员工的首页快捷卡与侧栏出现/消失与授权状态一致。

## 32. Session log — 2026-12-03 (渠道计划书生成开关 proposal_enabled)

### 32.1 背景 / 需求
- 计划书功能此前对所有渠道开放（渠道自有账号见 §30）。新增一个**超管可控的总开关**，按渠道开通/关闭「计划书生成」菜单与接口。
- 新建渠道**默认关闭**；迁移时把**现有渠道回填为开启**，老渠道不受影响。

### 32.2 数据模型 / 迁移
- `tenant.Tenant` 新增 `proposal_enabled`（`BooleanField(default=False)`，verbose「开通计划书生成」，help「是否向该渠道开放计划书生成菜单(默认关闭, 由超管开通)」）。
- 迁移 `tenant/0011_tenant_proposal_enabled.py`：`AddField` + `RunPython` 回填 `Tenant.objects.update(proposal_enabled=True)`。
- `TenantSerializer` 用 `fields="__all__"`，字段自动可读写，无需额外改动。

### 32.3 后端接口 / 权限
- `proposal/permissions.py`：
  - 新增 `tenant_proposal_enabled(user)`：读取 `user.tenant.proposal_enabled`。
  - `can_generate`：渠道范围额外要求 `tenant_proposal_enabled`，否则 False（平台 internal / 超管逻辑不变）。
  - `can_manage_portals`：渠道经理**且** `tenant_proposal_enabled`。
- 效果：关闭后 `/api/proposal/*` 与渠道保险账号配置接口（`TenantManagerPermission`）都被拒；`GET /api/proposal/access/` 返回 `allowed=False`，前端据此隐藏菜单。
- 平台 internal / 超管不受开关影响。

### 32.4 前端（超管控制台 → 渠道管理）
- `views/admin/tenant/index.vue` 编辑/新建弹窗：
  - 移除「飞书群」linebot 分配项；在「是否启用」下新增「是否开通计划书生成菜单」开关（`form.proposal_enabled`），新建默认 `false`。
  - 清理不再使用的 linebot 加载逻辑；保存不再发送 `line_bot_ids`，避免误清空已分配的群（serializer 仅在传入 `line_bot_ids` 时才同步）。
- i18n：`message.pages.tenant.dialog.proposalEnabled` — zh-cn「是否开通计划书生成菜单」/ en「Enable Proposal Generation」。
- `npm run build` 通过。

### 32.5 渠道端
- 桌面 `layout/tenant/index.vue`：侧栏「计划书生成」由 `getProposalAccess().data.allowed` 控制（不再只看 internal）；`system/home/index.vue` 首页快捷卡同样读取。
- 移动端 `web_mobile`：`stores/auth.ts` 增加 `proposalAllowed` / `proposalChecked` / `fetchProposalAccess()`；`Home.vue` 按 `auth.proposalAllowed` 显示入口；`Proposal.vue` 进入先查 access，无权限显示「没有计划书生成权限」。
- 开关关闭时菜单自动隐藏，直接访问页面显示无权限。

### 32.6 部署
1. `../venv/bin/python manage.py migrate`（tenant 0011）。
2. 重启 `hkins-web`（本次无需 `init_proposal_menu`）。
3. 重新构建并部署 `web` dist（`web_mobile` 有改动时一并构建）。
4. 老渠道迁移后已默认开启；新建/编辑渠道时按需打开开关。

### 32.7 验证 / 注意
- 前端 `npm run build` 通过；Python 语法检查通过。
- ESLint 未运行：仓库安装的是 v9、配置仍是 `.eslintrc`（环境问题，与本次无关）。
- 关闭后：渠道侧菜单消失、`/proposal` 提示无权限、直接调接口被拒；重新开启即恢复。

### 32.8 UI 微调 — 开关右对齐（2026-12-03）
- 问题：渠道弹窗「是否开通计划书生成菜单」标签过长，100px 的 label 宽导致中文换行；开关紧贴标签不美观。
- 修复 `views/admin/tenant/index.vue`：
  - 「是否启用」与「是否开通计划书生成菜单」两个 `el-switch` 加 `style="margin-left:auto"`，在 `el-form-item__content`（flex）内右对齐。
  - 计划书这一行加 `label-width="200px"`，中文/英文标签均单行显示。
- `npm run build` 通过。
- 提交：`a3857f4`（功能：proposal_enabled 后端/前端/迁移）、`2173b17`（UI 右对齐）。


---

## 33. DocAI 用户自定义 Prompt + memory 文件规范（2026-12-04）

### 33.1 Memory 文件规范
- **只使用 `MEMORY.md`。** 不要读取或写入 `memory.md`（小写）或 `MEMORY_1.md`；所有项目记忆统一写在本文件。

### 33.2 DocAI：每个用户保存自己的分析 Prompt
- 设计：per-user + server-side + 显式「保存」按钮 + 每次任务快照 prompt + 系统默认回退。
- 后端 `docai/models.py`：新增 `DocAiUserPrompt`（`user` OneToOne，`prompt` TextField；空 = 用系统默认）。迁移 `docai/0005_docai_user_prompt.py`。
- `docai/views.py` 的 `prompts_view` 支持 GET/PUT：
  - GET 返回 `{default_prompt, user_prompt, prompt}`（`prompt` = 用户覆盖或默认）。
  - PUT `{prompt}`：非空保存/更新，空字符串删除覆盖（即恢复默认）。
  - `analyze` 在未传 prompt 时回退到该用户已保存的 prompt；实际使用的 prompt 仍写入 `DocAiJob.prompt` 作为历史快照。
- 前端 `web/src/views/system/docai/`：
  - `api.ts` 新增 `saveDocAiPrompt`。
  - `index.vue`：加载时预填用户已保存 prompt（没有则预填系统默认）；新增「保存」按钮 + 未保存状态提示（`有未保存的修改` / `已保存为你的自定义 Prompt` / `当前使用后台默认 Prompt`）；「恢复默认」清除服务端覆盖。
  - 分析始终使用文本框当前内容 + 快照，未保存的编辑也会用于本次分析。
- 验证：`manage.py check`、`makemigrations --check` 通过；前端 `vite build` 通过。
- 部署：需在数据库可用时执行 `python manage.py migrate`（docai 0005）。

### 33.3 备注
- 仓库 ESLint 为 v9 但配置仍是 `.eslintrc`（环境问题，与本次无关），本次未运行 ESLint。

---

## 34. 超管「飞书群列表」跨渠道查看 / 一键启停（2026-12-05）

### 34.1 需求
- 超管控制台侧栏新增「飞书群列表」菜单。
- 展示**所有渠道**的 `ChannelFeishuGroup`，便于超管识别每个群：群名称、所属渠道（名称 + 渠道标识）、Webhook、备注、创建时间。
- 单个群支持 1 键启用/停用；支持 1 键**全部启用 / 全部停用**。
- 推送逻辑不变：基金 / 新闻仍发送到所有 `enabled=True` 的群。

### 34.2 后端（仅超管）
- `backend/dvadmin/funds/views.py`：
  - 引入 `django.utils.timezone` 与 `dvadmin.utils.permission.SuperuserPermission`。
  - 新增 `_serialize_admin_group(g)`：返回群字段 + `tenant_id` / `tenant_name` / `tenant_code` / `created_at`。
  - `admin_groups`（GET）：`select_related("tenant").order_by("tenant__name", "-id")`，返回 `{items, total, enabled}`。
  - `admin_group_toggle`（PUT/POST `<pk>/toggle/`）：传 `enabled` 则设置，不传则取反；`save(update_fields=["enabled", "update_datetime"])`。
  - `admin_groups_bulk`（POST `bulk/`）：必须传 `enabled`；可选 `tenant_id` 限定渠道；`qs.update(enabled=..., update_datetime=timezone.now())` 并返回 `updated` 数量。
  - 三个接口均用 `@permission_classes([SuperuserPermission])`（非 internal 角色不可访问）。
- `backend/dvadmin/funds/urls.py` 新增：
  - `admin/groups/`
  - `admin/groups/<int:pk>/toggle/`
  - `admin/groups/bulk/`
  - （与已有 `groups/`、`groups/<int:pk>/` 不冲突。）

### 34.3 前端（超管控制台）
- 新增 `web/src/views/admin/feishuGroups/`：
  - `api.ts`：`listAllFeishuGroups`、`toggleFeishuGroup(id, enabled?)`、`bulkToggleFeishuGroups(enabled, tenant_id?)`。
  - `index.vue`：深色控制台风格表格；列 = 群名称 / 所属渠道（名称+标识）/ Webhook（截断+tooltip）/ 备注 / 创建时间 / 启用 `el-switch`；工具栏含搜索、刷新、「全部启用」「全部停用」（带确认弹窗、禁用条件与 loading）；顶部显示总数与已启用数。
- 路由 `web/src/router/route.ts`：新增 `/admin/feishu-groups`（name `adminFeishuGroups`，`roles: ['admin']`，组件 `views/admin/feishuGroups/index.vue`）。
- 侧栏 `web/src/layout/console/index.vue`：在「基金推送」后加菜单 `menu.feishuGroups`，图标 `ele-ChatDotRound`。
- i18n `web/src/i18n/pages/consoleLayout/{zh-cn,en}.ts`：新增 `feishuGroups` = 「飞书群列表」/「Feishu Groups」。

### 34.4 验证 / 提交
- 前端 `npm run build` 通过（vite build，约 1m22s）。
- 后端 `py_compile` 通过；`manage.py check` 输出 `System check identified no issues`（本地 DB 未起，仅提醒迁移）。
- 提交：`c75d8fd` — `feat(admin): add cross-channel Feishu group list with bulk toggle`。
- 注意：仓库中 `memory.md`（小写）删除、`MEMORY_1.md` 未跟踪属无关改动，未纳入本次提交。

---

## 35. 登录过期 / 401 刷屏治理 + refresh 续期（2026-12-07）

### 35.1 现象 / 需求
- 登录后离开网页几小时再回来：页面顶部**连续弹出多条红色 `ElMessage`**，并报「未认证 / 无权限」，手动刷新后才回登录页。
- 期望：能静默续期就续期；不能续期时**只提示一次、只跳转一次**，平滑回 `/login`（登录后可回原页），不再刷屏。

### 35.2 根因
- 项目有**两个 axios 实例**：`web/src/utils/service.ts`（主用，登录/userInfo/绝大多数页面）与 `web/src/utils/request.ts`（旧/备用）。两者各自处理 401，各自弹窗。
- dvadmin 的 401 有两种形态：①HTTP 200 + body `code=401`（`ErrorResponse` 默认）；②HTTP 401（simplejwt/部分分支）。旧代码只在成功拦截器看 `code`、在错误拦截器只弹 `statusText`，且**没有一次性锁**。
- 页面初始化并发大量接口（userInfo/菜单/权限/字典/列表），过期后同时 401 → 每个请求弹一次 → 刷屏；同时旧代码 `request.ts` 用 `Promise.reject(service.interceptors.response)` 也不规范。

### 35.3 方案（已落地，对应 1-6）
1. 新增 `web/src/utils/auth.ts`：统一登录态工具（`getAccessToken/getRefreshToken/setAuthTokens/clearAuth`、JWT `exp` 解析 `isTokenExpired`、并发去重的 `refreshAccessToken`、一次性 `handleAuthExpired`、`initAuthLifecycle`）。
2. `service.ts` + `request.ts`：`code=401/4001` 与 **HTTP 401** 全部收口到 `handleAuthExpired()`；用 `markAuthError` 标记，拦截器/错误分支跳过重复弹窗。
3. 请求拦截器：发请求前先判断 `exp`，可续期先续期，失败直接登出，**不再发出必然 401 的请求**；`main.ts` 调 `initAuthLifecycle()`，`visibilitychange` 恢复时自检。
4. `router/index.ts` 守卫：进入受保护页前校验 `exp` 并尝试续期，失败 `next('/login?redirect=...')`；登录/注册页上的过期 token 直接 `clearAuth()`，避免被误判为已登录。
5. 登录时保存 refresh（`account.vue` 用 `setAuthTokens(access, refresh)`）；401 时先 `refresh` 并**重放原请求**（`__authRetried` 防循环），失败才登出。
6. 后端 `backend/dvadmin/utils/exception.py`：`AuthenticationFailed` + `NotAuthenticated`（含 blacklisted）统一返回 `code=401` 的 `ErrorResponse`（HTTP 200 + body code），前端只认一种语义。

### 35.4 关键实现点 / 注意
- `handleAuthExpired()` 内 `authExpiredHandled` 3 秒一次性锁：并发 401 只弹 1 条 + 只跳 1 次；`ElMessage.closeAll()` 先清掉已有红条。
- 跳转用 `router.replace('/login?redirect=...')`（`auth.ts` 内**动态 import** router，避免 `router→userInfo→service→auth→router` 循环依赖），hash 路由 fallback 用 `window.location.hash`。
- `refreshAccessToken()` 用**裸 axios** 调 `POST ${VITE_API_URL}/token/refresh/`，不走拦截器，天然避免递归；并发用 `refreshPromise` 去重。
- `isTokenExpired` 对非 JWT（段数!=3）返回 `false`，交给服务端判断；默认提前 30s。
- refresh token 存 `Session`（sessionStorage）；关浏览器会丢 refresh（access 在 localStorage），属有意取舍。
- 后端只改异常处理，**无需迁移**；`HTTP_401_UNAUTHORIZED` import 已移除。

### 35.5 验证
- 前端 `npm run build` 通过（vite build，约 1m29s）。
- 后端 `python -m py_compile backend/dvadmin/utils/exception.py` 通过。
- 手工场景（建议 pronotify 复用）：①refresh 有效静默续期；②refresh 失效只 1 提示 + 1 跳转；③无 refresh 同上；④并发 5+ 接口仍只 1 次；⑤标签页恢复自检；⑥登录页带过期 token 正常显示；⑦登录后 `redirect` 回原页；⑧500/404/超时提示不受影响。
- ESLint 未跑：仓库 v9 但配置仍是 `.eslintrc`（环境问题，与本次无关）。
- 已提交 `7537dc0` — `fix(auth): unify 401 handling and add silent token refresh`（8 files：含新增 `web/src/utils/auth.ts`、`docs/auth-session-expiry-fix-guide.md`）。
- 注意：`MEMORY.md` 被 `.gitignore:86` 忽略，已写入本地但**不入版本库**；如需纳入需 `git add -f MEMORY.md`。

### 35.6 复用文档（重点）
- 已写详细独立指南：`docs/auth-session-expiry-fix-guide.md`。
- 内容含：现象/根因、6 步完整改造、**完整可拷贝的 `auth.ts` / `request.ts` 源码**、`service.ts` 5 处逐段 before/after、守卫/main/登录/后端改法、pronotify.site 差异适配（refresh 路径、history 路由、token key、成功码等）、验证清单、部署回滚、常见坑、最小可用版。
- 套用到 pronotify.site 时按指南 §12 核对：`token/refresh/` 实际路径、是否返回 `refresh`、路由模式（hash vs history）、登录路径、成功码。

### 35.7 部署注意 / 排错（2026-12-07 实测）
- **现象**：把 `ACCESS_TOKEN_LIFETIME` 改成 `timedelta(minutes=1)` 并重启后端、等 70s 后，页面**仍是旧行为**——顶部红条 `登录认证失败，请重新登录: /api/system/user/user_info/` + 一个「提示」消息框；点 OK 只关闭弹框、不跳转，需再点其它菜单才跳登录。
- **判定**：该文案 + 「红条带 URL」正是**旧版 `service.ts` 的 401 分支**（`errorCreate(\`${msg}: ${url}\`)` + `ElMessageBox`），说明浏览器加载的仍是旧 bundle。
- **原因**：只 `restart backend`，**没有重新构建前端**。改的是 `web/src/**`，浏览器实际加载 `web/dist/assets/*.js`，后端重启不会编译前端。
- **解决**：`cd web && npm run build`（生产部署 nginx 的 `web/dist`；`build:local` 输出到 `backend/templates/web/`），部署新 `dist`；`index.html` 可能被缓存，必要时 `Ctrl+F5` 强刷。
- **规则**：**改前端源码必须 rebuild + 部署 dist；只改后端 Python 才只需 restart。**
- **新行为（重建后正常）**：过期且 refresh 失败时，**只弹 1 条** `ElMessage.warning`（`message.common.logoutPrompt`，无红色 error、无阻塞消息框），并**立即** `router.replace('/login?redirect=...')`；有 refresh 时静默续期、无感。
- **验证法**：access 有效期临时改 1 分钟 → 重启后端 → **重新登录**（旧 token 的 `exp` 已固定）→ 过期后点页面：Network 应出现 `POST /token/refresh/` 200 并自动重放原请求；删掉 `sessionStorage.refreshToken` 再触发，则应「1 条提示 + 1 次跳转」。测完改回 `timedelta(minutes=1440)` 并重启。

---

## 36. 超管「渠道 AI Key」总览 + 代配临时 Key（2026-12-09）

### 36.1 需求 / 背景
- 超管需要一个独立菜单页，查看**每个渠道**是否配置了自己的 AI Key（QVeris / DeepSeek / 视觉 / RAG），谁配了、谁没配。
- 超管可帮未配置的渠道**代配临时 Key**，设置到期时间；渠道先跑起来，之后再替换为自己的 Key。
- 当前超管把「未配置时回退平台 Key」开关**保持关闭**：因此未配置 = 直接拒绝，页面要能明确标出「将拒绝」的渠道，方便优先处理。

### 36.2 后端
- `backend/dvadmin/aikeys/views.py` 新增 `channels` 视图（`GET /api/aikeys/channels/`，**仅 superuser**）：
  - 聚合全部 `Tenant`（含零 Key 渠道）+ `ApiKey`（仅 tenant 非空），每个 provider 返回：
    `count / active_count / has_key / configured / temporary_count / remain_credit（QVeris）/ last_used_at / nearest_expiry / nearest_expiry_days / expiring_soon`。
  - 渠道级返回：`configured_count / missing_providers / all_configured / has_any_active / temporary_count / last_used_at / nearest_expiry`。
  - 临时 Key 识别（MVP，未加字段/迁移）：`extra.temporary` / `extra.is_temporary` 为真，或 `remark` 含「临时」/`tmp`/`temporary`。
  - `_days_until()`：剩余天数**向上取整**，已过期返回 -1；`_EXPIRING_SOON_DAYS = 7`。
  - 汇总 `summary`：total / complete / missing_any / empty / temporary / expiring_soon；缺配置渠道排在前面。
  - 返回 `fallback_to_global`，前端据此显示「未配置时：回退平台 Key / 直接拒绝」。
  - 安全：永远只返回 `key_mask`，不返回明文。
- `backend/dvadmin/aikeys/urls.py` 新增 `channels/`。
- 测试 `backend/dvadmin/aikeys/tests.py` 新增 `ChannelOverviewApiTests`：
  - 非超管 403；超管可读；包含零 Key 渠道；四 provider 状态/缺项正确；临时 Key + 3 天内到期；不泄露 secret。

### 36.3 前端
- 新页面 `web/src/views/admin/channelAiKeys/index.vue`：
  - 顶部显示 fallback 策略（关闭时红色「未配置时：直接拒绝」）。
  - 汇总卡 + 筛选（全部/有缺失/已配齐/临时 Key/即将到期）+ 搜索。
  - 表格：渠道 + QVeris/DeepSeek/视觉/RAG 状态；未配且 fallback 关闭显示红色「未配(将拒绝)」；临时 Key 显示数量与剩余天数。
  - 「管理 Key」抽屉：查看该渠道所有 Key，支持编辑、停用/启用、测试（QVeris）、删除。
  - 「代配临时」弹窗：provider、Key、Base/模型、到期时间、备注、「标记临时」开关；保存时写 `extra.temporary`。
- `web/src/api/aikeys.ts` 新增 `getChannelAiKeys()`。
- 菜单/路由：
  - `web/src/router/route.ts` 新增 `/admin/channelAiKeys`（`roles: ['admin']`）。
  - `web/src/layout/console/index.vue` 侧栏新增「渠道 AI Key」（`ele-Key`）。
  - `web/src/i18n/pages/consoleLayout/{zh-cn,en}.ts` 新增 `channelAiKeys`。
  - `web/src/views/admin/dashboard/index.vue` 快捷入口新增「渠道 AI Key」。

### 36.4 验证 / 提交
- 后端：`ChannelOverviewApiTests` + `ApiTests` 共 **10 项全部通过**。
  - 本地 Postgres（5433）未起，临时用 `application/settings_sqlite_tmp.py`（import settings 后覆盖 `DATABASES` 为 sqlite 内存）跑 `manage.py test`，**跑完已删除该临时文件**。
- 前端：`npx vite build` 通过（约 1m35s）。
- 提交：本次 commit — `feat(admin): add channel AI key overview and temp key assignment`。
- 注意：`MEMORY.md` 被 `.gitignore:86` 忽略，本次用 `git add -f MEMORY.md` 强制纳入。

---

## 37. Session log — 2026-12-23 (独立 AI 资讯推送)

### 37.1 需求 / 决策
- 新增独立“AI 最新资讯”推送，数据来自 **CloudFlare-AI-Insight-Daily**，与金融资讯完全隔离。
- 用户确认：先用官方公开 RSS；每天 **10:00 / 18:00 两次**；发给全部渠道飞书群，默认接收，Superadmin 可逐群关闭。

### 37.2 后端
- 模型/迁移 `funds/0005_news_source_category_ai_news.py`：
  - `NewsSource.category`（finance | ai，默认 finance）。
  - `NewsSource.kind` 增加 `ai_daily`（全文 RSS）。
  - `ChannelFeishuGroup.ai_news_enabled`（默认 True）。
- `NewsSource.value` 支持**逗号分隔多个镜像 URL**（AI 源按顺序回退）；种子 URL 顺序：
  GitHub Pages → jsDelivr → raw.githubusercontent。
- `news_fetch/rss_parser.py` 新增 `fetch_rss_full` / `parse_rss_content_full` / `_html_to_text`：
  保留 `content:encoded` 全文、把链接转成 `文字 (url)`，避免原 300 字截断。
- `funds/news.py`：
  - 新增 `_AI_SUMMARY_PROMPT` / `_AI_BRIEF_MD_PROMPT` / `_AI_BRIEF_MD_PLAIN_PROMPT` + `CATEGORY_META`。
  - `synthesize(..., category)`、`render_brief_html/report_html/build_card(..., category)`；
    AI 标题“今日 AI 资讯”，卡片 header 用 `indigo`。
  - AI 板块：【今日摘要】【模型与产品】【开源与工程】【论文与研究】【行业观点】。
- `funds/tasks.py::broadcast_news` 按 `kind=ai_news` 选 `category=ai`；AI 只发 `enabled AND ai_news_enabled` 的群。
- 命令 `manage.py ai_news_daily --edition morning|afternoon`（edition 存 `ai-*`，HTML 路径不冲突）。
- 接口：`/api/funds/ai-news/preview/`、`/api/funds/ai-news/broadcasts/`、`/api/funds/ai-news/broadcasts/<id>/`；
  新闻源支持 `category`；超管 `POST /api/funds/admin/groups/<id>/ai-toggle/`。
- 提示词注册 `ai_news.summary` / `ai_news.brief_md`，可在“AI 提示词”页覆盖。
- `init_news_sources` 增加“AI洞察日报”源（`kind=ai_daily`，`category=ai`，limit=1）。

### 37.3 前端
- 新页 `web/src/views/admin/aiNews/index.vue`：版次选择（早报/晚报/手动）+ 生成预览 / 立即推送 / 历史+详情。
- 路由 `/admin/aiNews`；侧栏“AI 资讯推送”（`ele-MagicStick`，在“新闻推送”之后）；i18n `menu.aiNews`。
- `views/admin/newsSources/index.vue`：新增“所属简报”列/表单项、类型 `AI 日报（全文 RSS）`。
- `views/admin/feishuGroups/index.vue`：新增“AI 资讯”开关列（超管逐群设定）。
- `views/system/funds/index.vue`：渠道飞书群页显示 AI 资讯状态，编辑时可切换“接收 AI 资讯”。
- API：`previewAiNews / listAiNewsBroadcasts / createAiNewsBroadcast / getAiNewsBroadcast`，
  `toggleFeishuGroupAi`，`listNewsSources(category?)`。

### 37.4 部署 / 验证
- cron：`0 10 * * *`、`0 18 * * *` 跑 `ai_news_daily`；复用 `news` 队列，与 08:30/08:45 错峰。
  `deploy/cron/hkins.cron`、`deploy/README.md`、`deploy/DEPLOY_PLAN.md` 已同步。
- 验证：后端 `py_compile` 通过；AI 提示词 `.format()` 通过；用 GitHub API 取 rss.xml 验证全文解析（1 条 / ~5005 字）。
- 前端：4 个改动 SFC 通过 `@vue/compiler-sfc`；TS/route/i18n 通过 `ts.transpileModule`。
- 未运行：完整 `vite build`（本地 node_modules 缺 vite）、`migrate` / `manage.py check`（本机无 Django/Postgres）。
- 上线：`migrate` → `init_news_sources` → 重启 `hkins-web` + `hkins-worker@news` → 重建前端 → 安装新 cron。
- **2026-12-23 修复**：AI 预览报 `Unterminated string starting at ...`（LLM 在 JSON 字符串里输出原始换行/输出被截断）。
  `news._json_loads_lenient()` 会转义 JSON 字符串内的原始控制字符；AI 摘要 `max_tokens` 2000→3000；
  摘要 LLM 仍失败时 AI 分类回退为“源日报标题 + 正文摘要”（`_ai_raw_summary`），预览/推送不再整体失败。
- **2026-12-23 修复 2**：飞书卡片出现标题/摘要只有 `...`。LLM 有时返回占位符 `...` 而不是正文；
  新增 `_is_meaningful()`（标题≥4、摘要≥30 个有效字符）拒绝 `...`/纯标点/过短内容；
  AI 分类自动回退源日报正文；源正文也空时明确报错。`synthesize` 返回 `summary_error`，
  写入 `FundBroadcast.logs`（`[SUMMARY] ...`）并在「AI 资讯推送」预览页显示黄色提示。

---

## 38. Session log — 2026-12-23 (新增 PRU「誠保一生」图文卡产品)

### 38.1 需求 / 素材
- 新增产品 **`cim`**：保誠「誠保一生」危疾保險計劃 (CIM3)，参考 `refer-pru-cim/` 内的：
  - `7岁 女 CIM3 20万 15年缴.pdf`（计划书，18 页，用于数据解析）
  - `保诚-诚保一生.pdf`（产品手册，35 页，用于保障卖点）
- 参考了外部 9 页样图（深绿+红、PRU 风格），但数字/文案以本项目计划书与产品手册为准，不照抄。

### 38.2 数据解析（PRU CIM 适配）
- `cards/skill/scripts/extract_proposal.py`：
  - 新增 `_is_pru_cim()`（识别 `誠保一生` / `CIM3`）。
  - 新增 `extract_pru_cim_years()`：P2「基本計劃 – 説明摘要」9 列原始行 → 合并「保證(C)+升級保障(D)」为 8 列。
  - 新增 `extract_pru_cim_scenario()`：P3 现金价值 / P4 身故保障情景，各 7 列。
  - `main()`：CIM 时首页只取 P1（[1]），并走 CIM 专用 years/scenario；TRST 原 PRU 适配不变。
- 新增 `cards/skill/products/cim/parser.json`：
  - 首页正则提取 name/age(ANB)/gender/smoking/currency/base_sum_insured/upgrade_sum_insured/sum_insured/annual_premium/premium_term。
  - `age_basis=ANB` → 展示/IRR 用实际年龄（7 ANB → 6 岁）。
  - tables.years：cash 列 2/3/4；death 列 5/6/7（已合并升级保障）。
  - scenario：7 列 worst/best 映射到 worst_terminal/worst_total/best_terminal/best_total。
- 实测该计划书：cash 7 行、death 5 行、scenario-cash 6 行；保费总额 4,012×15=60,180。

### 38.3 卡片模板
- 新增 `cards/skill/products/cim/template.json`（11 张 LLM 卡，theme `pru-red`，`cover_layout=pru`）：
  1. 封面（PRU 深绿带 + 家庭实拍 + 红色重点条）
  2. 保障摘要（基本保额/升级保障/合共保额/年缴/总额）
  3. 住院 3 天（儿童病况：20% / 5% / 至 18 岁）
  4. 再赔 100%（严重疾病后人寿延伸保障）
  5. 成长阶段（15 / 7 / 49 / ICU / 56 种病况）
  6. 首 10 年保障 +50%（升级保障 100,000）
  7. 多重赔付 900%（5 个疾病组别）
  8. 保费豁免与晚年年金（12 个月 / 全部豁免 / 亲子豁免 / 6% 年金）
  9. 现金价值柱状图
  10. IRR 收益率
  11. 保诚公司实力
- 新增 `assets/cim-hero.jpg`（从 ci-advanced-hero 复制，家庭实拍）。
- `product_registry.py` 增加 `points` 角色中文名/提示，纯粹是后台展示优化。

### 38.4 验证 / 部署
- `validate_templates.py`：全部产品 parser/template 通过 jsonschema。
- 实测 CIM 计划书：`extract_proposal.py` 三个 md 全部 OK；`extract_templated.py` 生成 data.json；
  `build_templated_cards.py` 生成 11 张 cards.json；`render_llm.py` 用 Playwright 渲染 11 张 PNG + contact sheet 均成功。
- 未提交 `refer-pru-cim/` 原始 PDF（仅作参考素材）；产品只需 parser/template/asset。
- 上线：`git pull` 后无需迁移；重启 `hkins-web`（/detect 读新目录）即可；cards worker 若已缓存旧产品列表，重启 `hkins-worker@cards`。
- 使用：超管「保险图文卡」上传计划书 → 应识别为「誠保一生 CIM3」→ 生成 11 张卡。
- **2026-12-23 条件文案**：`build_templated_cards._resolve_str` 新增 `{if_age:18|未成年文案|成年文案}`，
  按 `info.age` 选择（ANB 已换算实际年龄；缺失时走成年分支）。CIM 封面改为
  `"{if_age:18|她刚|您已} {info.age} 岁，" / "{if_age:18|您已替她|也该为自己}" / "想一辈子。"`。
  用法已写入 `cards/skill/references/card-plan.md`。
- 注意：CIM 系列分「誠保一生」标准版（成人）与「— 摯愛寶」（孕妇/孩子）；当前 `cim` 模板的
  儿童病况、成长阶段两张卡偏儿童向。成人计划书封面会正确切换，但这两张卡的内容后续可再做成
  child/adult 变体（当前未按年龄隐藏卡片，避免 /detect 卡索引与实际渲染错位）。
- **2026-12-23 模板预览年龄**：后台「卡片模板」预览的样例数据来自 `cards/preview.py`（原先硬编码 45 岁）。
  现改为读取模板 `copy` 的 `preview_age` / `preview_gender` / `preview_name` / `preview_sum_insured` /
  `preview_base_sum_insured` / `preview_upgrade_sum_insured` / `preview_annual_premium` /
  `preview_premium_term` / `preview_premium_total`，缺省仍为 45 岁成人样例。CIM 设为 6 岁「小诚」，
  预览显示 `她刚 6 岁...`，不再显示 45 岁。
- **2026-12-23 封面图优先级**：后台「封面图」修改不生效，是因为卡内 `hero_image` 覆盖了 `cover.image`。
  已统一为 `用户上传 > 模板 cover.image > 卡内固定 hero_image`（`build_templated_cards.py` + `preview.py`）；
  CIM 模板删除重复的 `hero_image`，以后只改「封面图」即可同时影响预览和真实生成。
- **2026-12-23 CIM 成人/儿童变体**：新增 parser `variant.age_rules`（按 `info.age` 选 child<18 / adult>=18），
  `extract_templated.py` 支持；CIM 模板用 `cards[].variants.adult` 覆盖第 3、5 张卡：
  - 第 3 张：儿童=住院 3 天/儿童病况；成人=早期危疾 25%（原位癌/冠状动脉成形术/ICU）
  - 第 5 张：儿童=成长阶段 15/7/49/ICU/56；成人=人生下半场（56 严重/49 早期/多重 900%/年金/人寿延伸）
  卡片总数仍为 11，`/detect` 预览索引不变；成人计划书（37 ANB，10 年缴 15,284）已实测 11 张渲染通过。
- 模板编辑器预览也按 `copy.preview_age` 走 `variant.age_rules`：CIM 预览年龄 6 显示儿童卡；
  把 `preview_age` 改成 36 后，第 3/5 张会预览成人变体（`preview.py` 已应用 `variants` 深合并）。
- **2026-12-23 宏利「宏挚传承」模板**：新增 `products/manulife/`（parser + 15 卡模板 + 绿色主题 + 封面图）。
  计划书首页字段：拟受保人 / 性别/年龄/收费标准 / 货币 / 名义金额 / 年保费 / 缴费期 / 年总保费；
  5 年缴 30,000/年、名义 150,000、总保费 150,000。
  `parser.json first_page.pages=[1,2]` 避开单页表格去重吞掉受保人抬头；`extract_proposal.py` 支持 parser 的
  `first_page.pages` 与 scenario `page_hints/exclude_keywords`；`clean_text` 增加「擬受保」「計劃摘要」终止词。
  `init_card_companies` 增加 `MNL`；`ai_draft` 增加 MNL 品牌预设；`llm-themes.json` 增加 `manulife-green`。
  无 LLM 时 letter/essay 回退模板 `bound_data.body`（`build_templated_cards.py`）。







