import { request } from '/@/utils/service';

export function getProposalAccess() {
	return request({ url: '/api/proposal/access/', method: 'get' });
}

export function getPortals() {
	return request({ url: '/api/proposal/portals/', method: 'get' });
}

export function getProducts() {
	return request({ url: '/api/proposal/products/', method: 'get' });
}

export function listJobs() {
	return request({ url: '/api/proposal/jobs/', method: 'get' });
}

export function createJob(data: { portal_id: number | ''; text: string; create_pdf: boolean }) {
	return request({ url: '/api/proposal/jobs/', method: 'post', data });
}

export function getJob(id: number) {
	return request({ url: `/api/proposal/jobs/${id}/`, method: 'get' });
}

// 渠道经理: 本渠道保险公司账号
export function listTenantPortals() {
	return request({ url: '/api/proposal/tenant/portals/', method: 'get' });
}

export function createTenantPortal(data: any) {
	return request({ url: '/api/proposal/tenant/portals/', method: 'post', data });
}

export function updateTenantPortal(id: number, data: any) {
	return request({ url: `/api/proposal/tenant/portals/${id}/`, method: 'put', data });
}

export function deleteTenantPortal(id: number) {
	return request({ url: `/api/proposal/tenant/portals/${id}/`, method: 'delete' });
}

// 渠道经理: 指定员工可生成
export function listTenantUsers(keyword = '') {
	return request({ url: '/api/proposal/tenant/users/', method: 'get', params: keyword ? { keyword } : {} });
}

export function grantTenantUser(user_id: number, can_generate: boolean) {
	return request({ url: '/api/proposal/tenant/users/', method: 'post', data: { user_id, can_generate } });
}
