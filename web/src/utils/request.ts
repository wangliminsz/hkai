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
