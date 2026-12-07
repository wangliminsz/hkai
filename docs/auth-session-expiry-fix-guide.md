# 登录过期 / 401 刷屏治理 —— 详细实施指南

> 适用项目：`django-vue3-admin`（dvadmin3）同构前端 + DRF/simplejwt 后端。
> 本文以 `hkins` 的落地实现为蓝本，可直接套用到 **pronotify.site** 这类同构项目。
> 实施顺序：前端 1→6，后端 7，最后验证 8。
> 目标：用户离开页面几小时后回来，**能续期就静默续期**；不能续期时**只提示一次、只跳转一次**，绝不再刷一屏红色 alert。

---

## 0. 一句话原理

dvadmin3 里有两个 axios 实例（`utils/request.ts` 与 `utils/service.ts`），它们各自处理 401；页面初始化时并发几十个接口，每个 401 都独立弹窗，于是「刷屏」。本方案把 401 收口到一个**带一次性锁**的 `handleAuthExpired()`，并加入 **refresh token 静默续期**、**本地 JWT 过期预判**、**标签页恢复自检**。

---

## 1. 问题现象

- 登录后离开网页几小时再回来：
  - 页面顶部连续弹出多条红色 `ElMessage.error`（或弹多个 `ElMessageBox`）。
  - 页面报「无权限 / 未认证 / no auth」等错误。
  - 手动刷新浏览器后才回到登录页。
- 期望：
  - 有过期预判，提前处理；
  - 401 只提示一次、只跳转一次；
  - 平滑跳转登录页并可登录后回到原页面；
  - 可选：用 refresh token 静默续期，用户几乎无感。

---

## 2. 根因分析（改之前先确认）

### 2.1 两个 axios 实例

| 文件 | 用途 | 关键点 |
|---|---|---|
| `web/src/utils/service.ts` | **主用**：`stores/userInfo.ts`、绝大多数业务页面、登录接口 `views/system/login/api.ts` | 业务码约定 `code=2000` 成功、`code=401` 未认证；HTTP 非 2xx 走 error 分支 |
| `web/src/utils/request.ts` | 旧/备用实例（如 `api/login/index.ts`） | 同样有独立的 401 处理 |

两个实例都有 401 分支，且都各自弹窗 —— 这是刷屏的结构性原因。**两个都要改**。

### 2.2 dvadmin 的 401 有两种形态

1. **业务码形态**：HTTP 200，body `{"code":401,"msg":"..."}`（`ErrorResponse(code=401)`，dvadmin 默认）。
2. **HTTP 形态**：HTTP 401（simplejwt 的 `TokenRefreshView`、部分未捕获分支）。

因此前端必须**同时**在「响应成功拦截器（看 body.code）」和「响应错误拦截器（看 HTTP status）」里识别 401。

### 2.3 并发导致重复提示

`getApiUserInfo()`、菜单、权限、字典、页面列表等会并发请求。token 过期后它们同时 401，每个都执行一次弹窗/跳转逻辑。旧代码里：
- `service.ts` 的 401 会 `Session.clear()` + `ElMessageBox.alert()` + `errorCreate()`（红色 toast）；
- `request.ts` 的 401 会 `Session.clear()` + `window.location.href='/'` + `ElMessageBox.alert()`。

于是出现多个弹框 + 多条红条。且 `request.ts` 里 `Promise.reject(service.interceptors.response)` 的 reject 值不规范，调用方拿不到 status。

---

## 3. 改造目标（对应 1-6）

1. 401（`code` 与 HTTP status 两种）收口到**同一个函数**。
2. 用**一次性标志位**保证「只提示一次、只跳转一次」；用 `router.replace('/login?redirect=...')` 平滑跳转（而非 `location.href='/'` 硬刷）。
3. 前端解析 JWT `exp`，**请求前预判**过期：可续期先续期，不可续期直接登出；`visibilitychange` 恢复时自检。
4. 路由守卫进入受保护页前校验/续期 token；登录/注册页上的过期 token 直接清掉。
5. **refresh token 静默续期**：401 时先刷新并重放原请求，失败才登出（并发只刷新一次）。
6. 后端鉴权异常统一返回 `code=401`，前端只需处理一种语义。

---

## 4. 前置检查（pronotify.site 必做）

在动手前逐项确认，不同则按 §12 适配：

1. **确认存在这两个文件**：
   - `web/src/utils/service.ts`
   - `web/src/utils/request.ts`
   （若只有一个，另一个可跳过；代码彼此独立。）
2. **确认 token 存储**：`web/src/utils/storage.ts` 里 `Session.get('token')` / `Session.set('token', ...)` 的实际 key。
3. **确认登录响应含 refresh**：
   - 打开登录请求响应，看是否为 `{code:2000, data:{access, refresh, ...}}`。
   - 后端 `LoginSerializer` 是否调用 `super().validate()` 并原样返回（simplejwt 默认会带 `refresh`）。
4. **确认 refresh 接口路径**：
   - 查后端 `application/urls.py`。dvadmin 模板一般是 `path("token/refresh/", TokenRefreshView.as_view())`，即 `POST /token/refresh/`；
   - 但有些项目是 `/api/token/refresh/`。**按实际改 `resolveApiUrl('token/refresh/')`**。
5. **确认路由模式**：hkins 用 `createWebHashHistory()`（hash 路由）。若 pronotify 用 history 模式，见 §12.4。
6. **确认 i18n key**：`message.common.logoutPrompt` 是否存在（`web/src/i18n/lang/*.ts`）。没有就加，或改成硬编码文案。

---

## 5. Step 1 — 新增 `web/src/utils/auth.ts`

新建文件，内容如下（**逐字**）：

```ts
import axios from 'axios';
import { ElMessage } from 'element-plus';
import { Session } from '/@/utils/storage';
import { i18n } from '/@/i18n/index';

/**
 * 统一的登录态工具：
 * - 读写 access / refresh token
 * - 解析 JWT 过期时间
 * - 静默刷新 access token（并发去重）
 * - 登录过期后只提示一次、只跳转一次，避免并发 401 刷屏
 */

export const LOGIN_PATH = '/login';
const AUTH_REDIRECT_GUARD_MS = 3000;

let authExpiredHandled = false;
let refreshPromise: Promise<string | null> | null = null;
let lifecycleBound = false;

export function getAccessToken(): string | null {
	return Session.get('token') || null;
}

export function getRefreshToken(): string | null {
	return Session.get('refreshToken') || null;
}

export function setAuthTokens(access?: string | null, refresh?: string | null) {
	if (access) Session.set('token', access);
	if (refresh) Session.set('refreshToken', refresh);
}

export function clearAuth() {
	Session.clear();
}

function base64UrlDecode(input: string): string {
	let base64 = input.replace(/-/g, '+').replace(/_/g, '/');
	const pad = base64.length % 4;
	if (pad) base64 += '='.repeat(4 - pad);
	const binary = window.atob(base64);
	try {
		return decodeURIComponent(
			binary
				.split('')
				.map((c) => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2))
				.join('')
		);
	} catch {
		return binary;
	}
}

/** 返回 token 过期时间（毫秒时间戳），无法解析时返回 null */
export function getTokenExpiry(token?: string | null): number | null {
	const t = token === undefined ? getAccessToken() : token;
	if (!t) return null;
	const parts = t.split('.');
	if (parts.length !== 3) return null;
	try {
		const payload = JSON.parse(base64UrlDecode(parts[1]));
		return typeof payload?.exp === 'number' ? payload.exp * 1000 : null;
	} catch {
		return null;
	}
}

/** token 是否已过期（默认提前 30 秒判定，避免临界点请求失败） */
export function isTokenExpired(token?: string | null, skewSeconds = 30): boolean {
	const expiry = getTokenExpiry(token);
	if (expiry === null) return false;
	return expiry <= Date.now() + skewSeconds * 1000;
}

function resolveApiUrl(path: string): string {
	const base = (import.meta.env.VITE_API_URL as string) || '/';
	return `${base.replace(/\/+$/, '')}/${path.replace(/^\/+/, '')}`;
}

/**
 * 使用 refresh token 静默续期 access token。
 * 内部做并发去重：多个请求同时 401 时只会真正刷新一次。
 */
export function refreshAccessToken(): Promise<string | null> {
	if (refreshPromise) return refreshPromise;
	const refresh = getRefreshToken();
	if (!refresh) return Promise.resolve(null);
	refreshPromise = axios
		.post(
			resolveApiUrl('token/refresh/'),
			{ refresh },
			{ timeout: 15000, headers: { 'Content-Type': 'application/json' } }
		)
		.then((res) => {
			const data = res?.data || {};
			if (!data.access) return null;
			setAuthTokens(data.access, data.refresh || null);
			return data.access as string;
		})
		.catch(() => null)
		.finally(() => {
			refreshPromise = null;
		});
	return refreshPromise;
}

export function isPublicAuthPath(path?: string | null): boolean {
	const p = (path || '').split('?')[0];
	return p === LOGIN_PATH || p.startsWith('/signup');
}

function currentHashPath(): string {
	const hash = window.location.hash || '';
	return hash.replace(/^#/, '') || '/';
}

export function isPublicRoute(): boolean {
	return isPublicAuthPath(currentHashPath());
}

export function isAuthEndpoint(url?: string | null): boolean {
	const u = url || '';
	return /\/token\/refresh\/?$/.test(u) || /\/api\/login\/?$/.test(u) || /\/user\/signIn\/?$/.test(u);
}

export function markAuthError(err: any) {
	if (err && typeof err === 'object') {
		try {
			err.__authExpired = true;
		} catch {
			/* ignore */
		}
	}
	return err;
}

export function isAuthError(err: any): boolean {
	return !!(err && err.__authExpired);
}

async function redirectToLogin() {
	const current = currentHashPath();
	const redirect = isPublicAuthPath(current) ? '' : current;
	try {
		const { default: router } = await import('/@/router/index');
		await router.replace({ path: LOGIN_PATH, query: redirect ? { redirect } : {} });
	} catch {
		window.location.hash = redirect
			? `#${LOGIN_PATH}?redirect=${encodeURIComponent(redirect)}`
			: `#${LOGIN_PATH}`;
	}
}

/**
 * 登录过期统一处理：清缓存、只提示一次、只跳转一次。
 * navigate=false 时由调用方（如路由守卫）自行决定跳转。
 */
export function handleAuthExpired(options: { message?: string; navigate?: boolean } = {}) {
	clearAuth();
	if (authExpiredHandled) return;
	authExpiredHandled = true;
	ElMessage.closeAll();
	ElMessage.warning(options.message || i18n.global.t('message.common.logoutPrompt'));
	if (options.navigate !== false) {
		redirectToLogin();
	}
	window.setTimeout(() => {
		authExpiredHandled = false;
	}, AUTH_REDIRECT_GUARD_MS);
}

/**
 * 标签页从后台恢复（常见于离开几小时后回来）时，主动检查 token。
 * 已过期且有 refresh token 则静默续期；否则直接走统一登出逻辑。
 */
export function initAuthLifecycle() {
	if (lifecycleBound) return;
	lifecycleBound = true;
	document.addEventListener('visibilitychange', async () => {
		if (document.visibilityState !== 'visible') return;
		if (isPublicRoute()) return;
		const token = getAccessToken();
		if (!token || !isTokenExpired(token)) return;
		const refreshed = await refreshAccessToken();
		if (!refreshed) handleAuthExpired();
	});
}
```

### 关键点说明

- `authExpiredHandled`：3 秒窗口内所有后续 401 直接返回，不再弹窗/跳转。3 秒足够覆盖并发请求爆发，又不影响下一次真实过期。
- `refreshPromise`：并发去重。N 个 401 只会发起 1 次 refresh。
- `isTokenExpired` 对**非 JWT**（段数 != 3）返回 `false`，让服务端去判断，避免误伤。
- `redirectToLogin` 用 **动态 import** 取 router，避免 `router -> userInfo -> service -> auth -> router` 的循环依赖。
- `markAuthError` 给错误对象打 `__authExpired` 标记，拦截器据此**禁止重复弹窗**。

---

## 6. Step 2 — 改造 `web/src/utils/request.ts`

用下面内容**整体替换**（若你的项目此文件还有其他自定义逻辑，保留业务部分，只替换 3 个拦截器部分）：

```ts
import axios, { AxiosInstance, AxiosRequestConfig } from 'axios';
import { ElMessage } from 'element-plus';
import { Local } from '/@/utils/storage';
import qs from 'qs';
import { i18n } from '/@/i18n/index';
import {
	getAccessToken,
	getRefreshToken,
	handleAuthExpired,
	isAuthEndpoint,
	isAuthError,
	isPublicRoute,
	isTokenExpired,
	markAuthError,
	refreshAccessToken,
} from '/@/utils/auth';

// 配置新建一个 axios 实例
const service: AxiosInstance = axios.create({
	baseURL: import.meta.env.VITE_API_URL,
	timeout: 50000,
	headers: { 'Content-Type': 'application/json' },
	paramsSerializer: {
		serialize(params) {
			return qs.stringify(params, { allowDots: true });
		},
	},
});

// 添加请求拦截器
service.interceptors.request.use(
	async (config: AxiosRequestConfig) => {
		// 主动判断 access token 是否过期：优先静默续期，续期失败则统一登出，避免发出一堆必然 401 的请求
		let token = getAccessToken();
		if (token && isTokenExpired(token) && !isPublicRoute() && !isAuthEndpoint(config.url)) {
			const refreshed = getRefreshToken() ? await refreshAccessToken() : null;
			if (refreshed) {
				token = refreshed;
			} else {
				handleAuthExpired();
				return Promise.reject(markAuthError(new Error('SESSION_EXPIRED')));
			}
		}
		if (token) {
			config.headers!['Authorization'] = `JWT ${token}`;
		}
		// Send Accept-Language header on all requests (FNT-02 per D-02)
		const themeConfig = Local.get('themeConfig') as { [key: string]: any } | null;
		const lang = themeConfig?.globalI18n || 'en';
		config.headers!['Accept-Language'] = lang;
		return config;
	},
	(error) => {
		// 对请求错误做些什么
		return Promise.reject(error);
	}
);

// 添加响应拦截器
service.interceptors.response.use(
	(response) => {
		// 对响应数据做点什么
		const res = response.data;
		if (res && res.code && res.code !== 0 && res.code !== 2000) {
			// `token` 过期或者账号已在别处登录：统一收口，只处理一次
			if (res.code === 401 || res.code === 4001) {
				handleAuthExpired();
				return Promise.reject(markAuthError({ code: res.code, msg: res.msg, data: res.data }));
			}
			return Promise.reject(res);
		} else {
			return response.data;
		}
	},
	async (error) => {
		const status = error?.response?.status;

		// HTTP 401：先尝试用 refresh token 静默续期并重放原请求，失败才登出
		if (status === 401) {
			const config = error.config || {};
			if (!config.__authRetried && !isAuthEndpoint(config.url) && getRefreshToken()) {
				const refreshed = await refreshAccessToken();
				if (refreshed) {
					config.__authRetried = true;
					config.headers = config.headers || {};
					config.headers.Authorization = `JWT ${refreshed}`;
					return service(config);
				}
			}
			handleAuthExpired();
			return Promise.reject(markAuthError(error));
		}

		// 登录态错误已由统一逻辑处理过，禁止重复弹窗
		if (isAuthError(error)) return Promise.reject(error);

		// 对响应错误做点什么
		if (error.message?.indexOf('timeout') != -1) {
			ElMessage.error(i18n.global.t('message.common.networkTimeout'));
		} else if (error.message == 'Network Error') {
			ElMessage.error(i18n.global.t('message.common.networkError'));
		} else {
			if (error.response?.data) ElMessage.error(error.response.statusText);
			else ElMessage.error(i18n.global.t('message.common.endpointNotFound'));
		}
		return Promise.reject(error);
	}
);

// 导出 axios 实例
export default service;
```

> 注意：原代码 `if (res.code && res.code !== 0)` 会把 `code=2000` 也当成错误；新版排除 `2000`。若你们后端成功码不是 2000，请改成你们的成功码。

---

## 7. Step 3 — 改造 `web/src/utils/service.ts`

这是**主用**实例，改动最多。按下面 5 处逐一修改。

### 7.1 顶部 import

**删除**：
```ts
import { ElMessage, ElMessageBox } from 'element-plus';
import type { Action } from 'element-plus';
import { Local, Session } from '/@/utils/storage';
```
**改为**：
```ts
import { i18n } from '/@/i18n/index';
import { Local } from '/@/utils/storage';
import {
	getAccessToken,
	getRefreshToken,
	handleAuthExpired,
	isAuthEndpoint,
	isAuthError,
	isPublicRoute,
	isTokenExpired,
	markAuthError,
	refreshAccessToken,
} from '/@/utils/auth';
```
（`i18n` 原来就有则保留一个；`ElMessage/ElMessageBox/Action` 若别处还在用则按需保留。）

### 7.2 请求拦截器（在 `createService()` 里）

**替换**：
```ts
	service.interceptors.request.use(
		(config) => {
			// 统一发送当前语言(...)
			const lang = (Local.get('themeConfig') as any)?.globalI18n || i18n.global.locale.value || 'en';
			if (!config.headers) config.headers = {};
			config.headers['Accept-Language'] = lang;
			return config;
		},
		...
	);
```
**改为**：
```ts
	service.interceptors.request.use(
		async (config) => {
			// 主动判断 access token 是否过期：优先静默续期，续期失败则统一登出，避免发出一堆必然 401 的请求
			let token = getAccessToken();
			if (token && !isPublicRoute() && !isAuthEndpoint(config.url)) {
				if (isTokenExpired(token)) {
					const refreshed = getRefreshToken() ? await refreshAccessToken() : null;
					if (refreshed) {
						token = refreshed;
					} else {
						handleAuthExpired();
						return Promise.reject(markAuthError(new Error('SESSION_EXPIRED')));
					}
				}
			}
			if (!config.headers) config.headers = {};
			if (token) config.headers.Authorization = 'JWT ' + token;
			// 统一发送当前语言(后端 get_title 可用 Accept-Language 兜底解析菜单标题语言)
			const lang = (Local.get('themeConfig') as any)?.globalI18n || i18n.global.locale.value || 'en';
			config.headers['Accept-Language'] = lang;
			return config;
		},
		(error) => {
			console.log(error);
			return Promise.reject(error);
		}
	);
```

### 7.3 响应成功拦截器：业务码 401 / 4001

**找到**：
```ts
					case 401:
						// Local.clear();
						Session.clear();
						dataAxios.msg = i18n.global.t('message.common.authFailed');
						ElMessageBox.alert(dataAxios.msg, i18n.global.t('message.common.prompt'), {
							confirmButtonText: 'OK',
							callback: (action: Action) => {
								// window.location.reload();
							},
						});
						errorCreate(`${dataAxios.msg}: ${response.config.url}`);
						break;
```
**改为**：
```ts
					case 401:
					case 4001:
						// 登录过期统一处理：只提示一次、只跳转一次，避免并发请求刷屏
						handleAuthExpired();
						return Promise.reject(markAuthError({ code, msg: dataAxios.msg, data: dataAxios.data }));
```

### 7.4 响应错误拦截器：HTTP 401 + refresh 重放

把错误处理函数的开头与 401 分支替换为：

```ts
		async (error) => {
			if (isAuthError(error)) return Promise.reject(error);
			const status = get(error, 'response.status');
			// HTTP 401：先尝试用 refresh token 静默续期并重放原请求，失败才统一登出
			if (status === 401) {
				const config = error.config || {};
				if (!config.__authRetried && !isAuthEndpoint(config.url) && getRefreshToken()) {
					const refreshed = await refreshAccessToken();
					if (refreshed) {
						config.__authRetried = true;
						config.headers = config.headers || {};
						config.headers.Authorization = `JWT ${refreshed}`;
						return service(config);
					}
				}
				handleAuthExpired();
				return Promise.reject(markAuthError(error));
			}
			switch (status) {
				case 400:
					error.message = i18n.global.t('message.common.requestError');
					break;
				// ... 原有 403/404/408/500/... 保持不变 ...
			}
			errorLog(error);
			return Promise.reject(error);
		}
```

> 原 `case 401:` 分支整段删除（已被上面的 if 提前处理），末尾原来那个
> `if (status === 401) { /* userStore.logout() */ }` 也删除。
> 注意把 `error` 回调改成 `async (error)`。

### 7.5 `createRequestFunction` 里的 token 读取

**找到**：
```ts
		const token = Session.get('token');
```
**改为**：
```ts
		const token = getAccessToken();
```

> 文件其余部分（`downloadFile` 等）**保持不变**。

---

## 8. Step 4 — 路由守卫 `web/src/router/index.ts`

### 8.1 顶部 import

在 `import {useUserInfo} ...` 之后加：

```ts
import {
	clearAuth,
	getRefreshToken,
	handleAuthExpired,
	isPublicAuthPath,
	isTokenExpired,
	refreshAccessToken,
} from '/@/utils/auth';
```

### 8.2 `router.beforeEach` 开头

**找到**（约在 `if (to.meta.title) NProgress.start();` 之后）：
```ts
    const token = Session.get('token');
    if (token && needsFastCrud(to.path)) {
```
**改为**：
```ts
    let token = Session.get('token');
    // 主动校验 JWT 是否过期：能续期则静默续期，否则直接引导重新登录(避免整页并发 401 刷屏)
    if (token && isTokenExpired(token)) {
        if (isPublicAuthPath(to.path)) {
            // 登录/注册页不应带着过期 token 继续走后面的"已登录"分支
            clearAuth();
            token = null;
        } else {
            const refreshed = getRefreshToken() ? await refreshAccessToken() : null;
            if (refreshed) {
                token = refreshed;
            } else {
                handleAuthExpired({navigate: false});
                next({path: '/login', query: to.path === '/' ? {} : {redirect: to.fullPath}});
                NProgress.done();
                return;
            }
        }
    }
    if (token && needsFastCrud(to.path)) {
```

> `handleAuthExpired({navigate:false})`：只清缓存 + 弹一次提示，不自己跳转；由守卫 `next(...)` 跳转，避免和 router 导航竞争。

---

## 9. Step 5 — `web/src/main.ts`

```ts
import { initAuthLifecycle } from '/@/utils/auth';
```
在 `let app = createApp(App); setFastCrudApp(app);` 之后加一行：

```ts
initAuthLifecycle();
```

作用：监听 `visibilitychange`。标签页从后台恢复（睡醒/切回）时，如果 token 已过期就先尝试续期，失败则统一登出。

---

## 10. Step 6 — 登录处保存 refresh token

以 `web/src/views/system/login/component/account.vue` 为例。

### 10.1 import

```ts
import { setAuthTokens } from '/@/utils/auth';
```

### 10.2 登录成功分支

**找到**：
```ts
					Session.remove('userInfo');
					Session.set('token', res.data.access);
```
**改为**：
```ts
					Session.remove('userInfo');
					setAuthTokens(res.data.access, res.data.refresh);
```

### 10.3 全局排查其它写入 token 的地方

```bash
grep -rn "Session.set('token'\|Session.set(\"token\"" web/src
```
每个**登录/换取 token**的地方都应同步保存 refresh：
- 普通账号密码登录；
- OAuth2 回调（若有）：通常只有 access，没有 refresh —— 可不改，届时无法静默续期，会走「过期即登出」；
- 自助注册/邮箱验证后自动登录（若有）。

---

## 11. Step 7 — 后端统一鉴权异常为 `code=401`

文件：`backend/dvadmin/utils/exception.py`

### 11.1 import

确认/改为：
```python
from rest_framework.exceptions import APIException as DRFAPIException, AuthenticationFailed, NotAuthenticated
from rest_framework.views import set_rollback, exception_handler
```
删除不再使用的 `from rest_framework.status import HTTP_401_UNAUTHORIZED`。

### 11.2 鉴权分支

**原来**（典型的模板写法）：
```python
    if isinstance(ex, AuthenticationFailed):
        if response and response.data.get('detail') == "Given token not valid for any token type":
            code = 401
            msg = ex.detail
        elif response and response.data.get('detail') == "Token is blacklisted":
            return ErrorResponse(status=HTTP_401_UNAUTHORIZED)
        else:
            code = 401
            msg = ex.detail
```

**改为**：
```python
    if isinstance(ex, (AuthenticationFailed, NotAuthenticated)):
        # 统一鉴权失败：沿用项目 ErrorResponse 约定(HTTP 200 + code=401)，
        # 前端只需按 code=401 处理一次，避免不同分支各自弹窗。
        code = 401
        detail = getattr(ex, "detail", None)
        msg = detail if detail else _("Authentication credentials were not provided.")
```

作用：
- `NotAuthenticated`（没带/带错 Authorization）原来会落到 `DRFAPIException` → `code=4000`，前端不认；
- blacklisted 原来返回 HTTP 401 + `code=400`，与其他分支不一致。统一后前端只看 `code=401`。

> 如果 pronotify 的后端约定就是「HTTP 401 + `code`」，也可以保留 HTTP 状态，但**务必 body.code 恒为 401**；前端两套分支都能处理。

---

## 12. pronotify.site 差异适配

### 12.1 refresh 接口路径不同
把 `auth.ts` 里：
```ts
resolveApiUrl('token/refresh/')
```
改成实际路径，例如：
```ts
resolveApiUrl('api/token/refresh/')
```
建议做法：在 `auth.ts` 顶部定义常量
```ts
const REFRESH_ENDPOINT = 'token/refresh/'; // 按后端 urls.py 调整
```
然后使用它。

### 12.2 后端不返回 refresh（或不想用 refresh）
- Step 6 可跳过，`getRefreshToken()` 恒为 `null`；
- 其余逻辑仍然有效：过期预判 + 一次性提示 + 平滑跳登录。只是没有「无感续期」。

### 12.3 token 存储 key 不同
若 `Session.get('token')` 的 key 不是 `token`，或 refresh 不叫 `refreshToken`，改 `auth.ts` 的 `getAccessToken/getRefreshToken/setAuthTokens` 即可，其余不动。

### 12.4 路由是 history 模式（不是 hash）
hkins 用 `createWebHashHistory()`，所以 `currentHashPath()` 读 `window.location.hash`。若 pronotify 用 `createWebHistory()`：
```ts
function currentHashPath(): string {
	// history 模式
	return window.location.pathname + window.location.search;
}
```
fallback 也要改成：
```ts
window.location.href = `${LOGIN_PATH}?redirect=${encodeURIComponent(redirect)}`;
```

### 12.5 登录路径不是 `/login`
改 `auth.ts` 的 `export const LOGIN_PATH = '/login';`，以及守卫/`isPublicAuthPath` 里对应判断。

### 12.6 成功码不是 2000
- `service.ts` 的 `case 2000:` 与 `request.ts` 的 `res.code !== 2000` 按实际成功码调整。

### 12.7 不是 element-plus
把 `ElMessage`/`ElMessage.closeAll()` 换成你们 UI 库的 message API。

### 12.8 后端多套认证 / 网关
若线上有 nginx 直接把过期返回 401 HTML，`error.response.data` 不是 JSON —— 仍会走 `handleAuthExpired()`（看 status），没问题。

---

## 13. 验证（务必做）

### 13.1 构建 / 语法
```bash
# 前端
cd web && npm run build

# 后端
python -m py_compile backend/dvadmin/utils/exception.py
python manage.py check
```

### 13.2 手工场景（DevTools Network + Application）

| # | 场景 | 操作 | 期望 |
|---|---|---|---|
| 1 | 正常续期 | 临时把后端 `SIMPLE_JWT.ACCESS_TOKEN_LIFETIME=timedelta(minutes=1)`，登录后等 ~70s，再点一个页面/接口 | 请求前静默调用一次 `/token/refresh/`，新 access 生效，页面不弹红条、不跳登录 |
| 2 | refresh 也失效 | 把 localStorage 的 `refreshToken` 改成垃圾值，等 access 过期后触发请求 | 只弹 1 条「你已被登出…」，只跳 1 次 `/login?redirect=...` |
| 3 | 无 refresh | 清掉 `refreshToken`，让 access 过期 | 同上，只 1 条提示 + 1 次跳转 |
| 4 | 并发 401 | 过期后进入一个会并发 5+ 接口的页面 | 仍只 1 条提示、1 次跳转（关键验收点） |
| 5 | 标签页恢复 | 页面放到后台，过期后再切回 | 自动续期或自动登出，不刷屏 |
| 6 | 登录页 | 带过期 token 打开 `/login` | 正常显示登录页，不被误跳 `/home` |
| 7 | 登录后回跳 | 从 `/some/page` 过期跳到 `/login?redirect=/some/page`，登录成功 | 回到原页面（若你们登录成功跳转读 `route.query.redirect`，需确认已有该逻辑） |
| 8 | 其它错误不受影响 | 制造 500/404/超时 | 仍正常弹对应错误提示 |

> 测试完记得把 `ACCESS_TOKEN_LIFETIME` 改回（模板默认 `timedelta(minutes=1440)`）。

### 13.3 断言「只弹一次」
控制台可临时监听：
```js
// 观察 401 并发时 ElMessage 的数量
```
或用 Performance/Network 确认并发 401 时只有一条 toast、一次跳转。

---

## 14. 部署与回滚

- 前端：`npm run build` 后按你们流程发布 `dist`（hkins 是发布到 `backend/templates/web/`，pronotify 按实际）。
- 后端：仅改异常处理，重启 web 进程即可，无需迁移。
- 回滚：恢复 `service.ts` / `request.ts` / `router/index.ts` / `main.ts` / 登录组件 / `exception.py` 旧版即可；`auth.ts` 可直接删除（无其它依赖时）。
- 若采用 refresh：后端确认 `SIMPLE_JWT` 已启用 refresh（`REFRESH_TOKEN_LIFETIME`），且 `TokenRefreshView` 路由可访问。

---

## 15. 常见坑 / 排错

1. **还是刷屏**：确认两个 axios 实例都改了；用 `grep -rn "interceptors.response" web/src` 应只剩 `request.ts`/`service.ts`。
2. **一直跳登录**：检查 `isTokenExpired` 是否误判 —— 若 token 不是 JWT（段数!=3）会返回 false，不会误判；若系统时间不准，调大 `skewSeconds`。
3. **refresh 一直 404**：路径不对。核对后端 `urls.py`，改 `resolveApiUrl(...)`。
4. **无限刷新循环**：确认 refresh 请求**没有**走被拦截的实例（本方案用裸 `axios.post`，不会递归）；并确认 `__authRetried` 生效。
5. **登录页被踢回 /home**：说明登录页仍带着过期 token；确认守卫里 `isPublicAuthPath(to.path)` 分支已加。
6. **只跳转没提示 / 只提示没跳转**：检查 `handleAuthExpired({navigate:false})` 后是否补了 `next(...)`；拦截器里是否用了默认 `navigate`（true）。
7. **动态 import 报错**：确认别名 `/@/router/index` 在 vite 配置里存在；否则改成相对路径或直接 `window.location.hash`。
8. **store 里 userInfo 残留**：`Session.clear()` 会清 sessionStorage 的 userInfo；若你们把 userInfo 存 localStorage，需要额外清理。

---

## 16. 改动文件清单（Checklist）

- [ ] 新增 `web/src/utils/auth.ts`
- [ ] 改 `web/src/utils/request.ts`（请求/响应拦截器）
- [ ] 改 `web/src/utils/service.ts`（imports + 请求拦截 + 成功 401 + 错误 401 + token 读取）
- [ ] 改 `web/src/router/index.ts`（import + beforeEach 预判续期）
- [ ] 改 `web/src/main.ts`（`initAuthLifecycle()`）
- [ ] 改登录组件（`setAuthTokens(access, refresh)`）
- [ ] 改 `backend/dvadmin/utils/exception.py`（统一 `code=401`）
- [ ] 确认 i18n `message.common.logoutPrompt`
- [ ] `npm run build` 通过
- [ ] `py_compile` / `manage.py check` 通过
- [ ] 手工验证 §13.2 八个场景

---

## 17. 最小可用版（不想上 refresh 时）

如果只想先解决「刷屏 + 不跳转」，可只做：

1. 新增 `auth.ts`（可删掉 `refreshAccessToken` / `initAuthLifecycle`）；
2. 两个拦截器的 401 全部改调 `handleAuthExpired()`；
3. 守卫里 `isTokenExpired` → `handleAuthExpired({navigate:false})` + `next('/login')`；
4. 后端统一 `code=401`。

这样就已经：**只提示一次、只跳转一次、平滑回登录页**。之后再补 refresh 即可。

---

_示例实现来源：hkins（2026-12-07）。如套用到 pronotify.site 时遇到与 §12 不符的地方，优先以「后端实际 url/响应结构 + 前端实际 token key」为准做最小适配。_
