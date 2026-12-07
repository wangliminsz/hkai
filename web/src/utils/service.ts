import axios from 'axios';
import { get } from 'lodash-es';
import { i18n } from '/@/i18n/index';

// @ts-ignore
import { errorLog, errorCreate } from './tools.ts';
// import { env } from "/src/utils/util.env";
// import { useUserStore } from "../store/modules/user";
import { Local } from '/@/utils/storage';
import qs from 'qs';
import { getBaseURL } from './baseUrl';
import { successMessage } from './message.js';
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
/**
 * @description 创建请求实例
 */
function createService() {
	// 创建一个 axios 实例
	const service = axios.create({
		timeout: 20000,
		headers: {
			'Content-Type': 'application/json;charset=utf-8',
		},
		paramsSerializer: {
			serialize(params) {
				interface paramsObj {
					[key: string]: any;
				}
				let result: paramsObj = {};
				for (const [key, value] of Object.entries(params)) {
					if (value !== '') {
						result[key] = value;
					}
					if (typeof value === 'boolean') {
						result[key] = value ? 'True' : 'False';
					}
				}
				return qs.stringify(result);
			},
		},
	});
	// 请求拦截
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
			// 发送失败
			console.log(error);
			return Promise.reject(error);
		}
	);
	// 响应拦截
	service.interceptors.response.use(
		(response) => {
			if (response.config.responseType === 'blob') {
				return response;
			}
			// dataAxios 是 axios 返回数据中的 data
			const dataAxios = response.data;
			// 这个状态码是和后端约定的
			const { code } = dataAxios;
			// swagger判断
			if (dataAxios.swagger != undefined) {
				return dataAxios;
			}
			// 根据 code 进行判断
			if (code === undefined) {
				// 如果没有 code 代表这不是项目后端开发的接口
				errorCreate(`非标准返回：${dataAxios}， ${response.config.url}`, false);
				return dataAxios;
			} else {
				// 有 code 代表这是一个后端接口 可以进行进一步的判断
				switch (code) {
					case 400:
						// Local.clear();
						// Session.clear();
						errorCreate(`${dataAxios.msg}: ${response.config.url}`);
						// window.location.reload();
						break;
					case 401:
					case 4001:
						// 登录过期统一处理：只提示一次、只跳转一次，避免并发请求刷屏
						handleAuthExpired();
						return Promise.reject(markAuthError({ code, msg: dataAxios.msg, data: dataAxios.data }));
					case 2000:
						// @ts-ignore
						if (response.config.unpack === false) {
							//如果不需要解包
							return dataAxios;
						}
						return dataAxios;
					case 4000:
						errorCreate(`${dataAxios.msg}: ${response.config.url}`);
						break;
					default:
						// 不是正确的 code
						errorCreate(`${dataAxios.msg}: ${response.config.url}`);
						break;
				}
				return Promise.reject(dataAxios);
			}
		},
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
				case 403:
					error.message = i18n.global.t('message.common.accessDenied');
					break;
				case 404:
					error.message = i18n.global.t('message.common.requestAddressError', { url: error.response.config.url });
					break;
				case 408:
					error.message = i18n.global.t('message.common.requestTimeout');
					break;
				case 500:
					error.message = i18n.global.t('message.common.serverError');
					break;
				case 501:
					error.message = i18n.global.t('message.common.serviceNotImplemented');
					break;
				case 502:
					error.message = i18n.global.t('message.common.gatewayError');
					break;
				case 503:
					error.message = i18n.global.t('message.common.serviceUnavailable');
					break;
				case 504:
					error.message = i18n.global.t('message.common.gatewayTimeout');
					break;
				case 505:
					error.message = i18n.global.t('message.common.httpVersionNotSupported');
					break;
				default:
					break;
			}
			errorLog(error);
			return Promise.reject(error);
		}
	);
	return service;
}

/**
 * @description 创建请求方法
 * @param {Object} service axios 实例
 */
function createRequestFunction(service: any) {
	return function (config: any) {
		const configDefault = {
			headers: {
				'Content-Type': 'application/json',
			},
			timeout: 20000,
			baseURL: getBaseURL(),
			data: {},
		};
		Object.assign(configDefault, config);
		// const token = userStore.getToken;
		const token = getAccessToken();
		if (token != null) {
			// @ts-ignore
			configDefault.headers.Authorization = 'JWT ' + token;
		}
		return service(configDefault);
	};
}

// 用于真实网络请求的实例和请求方法
export const service = createService();
export const request = createRequestFunction(service);

// 用于模拟网络请求的实例和请求方法
export const serviceForMock = createService();
export const requestForMock = createRequestFunction(serviceForMock);

/**
 * 下载文件
 * @param url
 * @param params
 * @param method
 * @param filename
 */
export const downloadFile = function ({ url, params, method, filename = i18n.global.t('message.common.defaultExportFilename') }: any) {
	// return request({ url: url, method: method, params: params })
	// 	.then((res: any) => successMessage(res.msg));
	request({
		url: url,
		method: method,
		params: params,
		responseType: 'blob'
		// headers: {Accept: 'application/vnd.openxmlformats-officedocument'}
	}).then((res: any) => {
		// console.log(res.headers['content-type']); // 根据content-type不同来判断是否异步下载
		// if (res.headers && res.headers['Content-type'] === 'application/json') return successMessage('导入任务已创建，请前往'下载中心'等待下载');
		if (res.headers['content-type'] === 'application/json') return successMessage('message.common.importTaskCreated');
		const xlsxName = window.decodeURI(res.headers['content-disposition'].split('=')[1])
		const fileName = xlsxName || `${filename}.xlsx`
		if (res) {
			const blob = new Blob([res.data], { type: 'charset=utf-8' })
			const elink = document.createElement('a')
			elink.download = fileName
			elink.style.display = 'none'
			elink.href = URL.createObjectURL(blob)
			document.body.appendChild(elink)
			elink.click()
			URL.revokeObjectURL(elink.href) // 释放URL 对象0
			document.body.removeChild(elink)
		}
	})
}
