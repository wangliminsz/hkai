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
