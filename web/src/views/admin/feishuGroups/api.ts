import { request } from '/@/utils/service';

const base = '/api/funds/admin/groups/';

export function listAllFeishuGroups() {
	return request({ url: base, method: 'get' });
}

export function toggleFeishuGroup(id: number, enabled?: boolean) {
	return request({ url: `${base}${id}/toggle/`, method: 'post', data: enabled === undefined ? {} : { enabled } });
}

export function bulkToggleFeishuGroups(enabled: boolean, tenant_id?: number) {
	return request({ url: `${base}bulk/`, method: 'post', data: tenant_id ? { enabled, tenant_id } : { enabled } });
}
