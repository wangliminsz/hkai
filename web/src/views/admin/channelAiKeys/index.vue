<template>
	<div class="ch-ai-keys">
		<!-- 头部 -->
		<div class="page-head">
			<div class="head-left">
				<h2 class="title">渠道 AI Key</h2>
				<p class="sub">
					查看每个渠道是否配置了自己的 QVeris / DeepSeek / 视觉 / RAG Key，
					并对未配置或临时 Key 到期的渠道代配临时 Key。Key 仅显示掩码，服务端加密存储。
				</p>
			</div>
			<div class="head-right">
				<el-tag :type="data.fallback_to_global ? 'success' : 'danger'" effect="dark" size="large">
					{{ data.fallback_to_global ? '未配置时：回退平台 Key' : '未配置时：直接拒绝' }}
				</el-tag>
				<el-button :loading="loading" @click="load">
					<el-icon style="margin-right:4px"><ele-Refresh /></el-icon>刷新
				</el-button>
			</div>
		</div>

		<!-- 汇总 -->
		<div class="stat-grid">
			<div class="stat-card">
				<div class="stat-value">{{ summary.total ?? '-' }}</div>
				<div class="stat-label">渠道总数</div>
			</div>
			<div class="stat-card ok">
				<div class="stat-value">{{ summary.complete ?? '-' }}</div>
				<div class="stat-label">四项已配齐</div>
			</div>
			<div class="stat-card warn">
				<div class="stat-value">{{ summary.missing_any ?? '-' }}</div>
				<div class="stat-label">有缺失</div>
			</div>
			<div class="stat-card danger">
				<div class="stat-value">{{ summary.empty ?? '-' }}</div>
				<div class="stat-label">完全未配</div>
			</div>
			<div class="stat-card temp">
				<div class="stat-value">{{ summary.temporary ?? '-' }}</div>
				<div class="stat-label">临时 Key</div>
			</div>
			<div class="stat-card danger">
				<div class="stat-value">{{ summary.expiring_soon ?? '-' }}</div>
				<div class="stat-label">7 天内到期</div>
			</div>
		</div>

		<!-- 筛选 -->
		<div class="toolbar">
			<el-input v-model="keyword" class="search" placeholder="搜索渠道名称 / 标识" clearable>
				<template #prefix><el-icon><ele-Search /></el-icon></template>
			</el-input>
			<el-radio-group v-model="statusFilter" size="default">
				<el-radio-button value="all">全部</el-radio-button>
				<el-radio-button value="missing">有缺失</el-radio-button>
				<el-radio-button value="complete">已配齐</el-radio-button>
				<el-radio-button value="temp">临时 Key</el-radio-button>
				<el-radio-button value="expiring">即将到期</el-radio-button>
			</el-radio-group>
		</div>

		<!-- 列表 -->
		<div v-loading="loading" class="table-wrap">
			<el-table :data="filtered" size="default" stripe :header-cell-style="headerStyle"
				:row-class-name="rowClass" empty-text="没有匹配的渠道">
				<el-table-column label="渠道" min-width="190">
					<template #default="{ row }">
						<div class="ch-name">
							{{ row.tenant_name }}
							<el-tag v-if="!row.tenant_active" type="info" size="small" effect="plain">已停用</el-tag>
						</div>
						<div class="ch-code">{{ row.tenant_code }}</div>
					</template>
				</el-table-column>

				<el-table-column v-for="p in providers" :key="p.key" :label="p.label" min-width="112" align="center">
					<template #default="{ row }">
						<template v-for="cell in [row.providers[p.key]]" :key="p.key">
							<el-tag :type="providerTag(cell).type" size="small" effect="dark">
								{{ providerTag(cell).text }}
							</el-tag>
							<div v-if="p.key === 'qveris' && cell.remain_credit !== null" class="cell-extra">
								余额 {{ formatCredit(cell.remain_credit) }}
							</div>
						</template>
					</template>
				</el-table-column>

				<el-table-column label="临时 Key" width="150" align="center">
					<template #default="{ row }">
						<template v-if="row.temporary_count">
							<el-tag type="warning" size="small" effect="plain">{{ row.temporary_count }} 个</el-tag>
							<div v-if="row.nearest_expiry" class="cell-extra" :class="{ danger: row.expiring_soon }">
								{{ expiryLabel(row) }}
							</div>
						</template>
						<span v-else class="muted">-</span>
					</template>
				</el-table-column>

				<el-table-column label="最近使用" width="165">
					<template #default="{ row }">
						<span class="muted">{{ row.last_used_at || '未使用' }}</span>
					</template>
				</el-table-column>

				<el-table-column label="操作" width="195" align="center" fixed="right">
					<template #default="{ row }">
						<el-button size="small" @click="openManage(row)">管理 Key</el-button>
						<el-button size="small" type="primary" @click="openAssign(row)">代配临时</el-button>
					</template>
				</el-table-column>
			</el-table>
		</div>

		<!-- 渠道 Key 管理抽屉 -->
		<el-drawer v-model="drawer.visible" :title="drawer.title" size="620px" destroy-on-close>
			<div class="drawer-head">
				<div class="drawer-hint">
					下列 Key 归属于该渠道。临时 Key 可设置到期时间，到期后自动失效，提醒渠道替换为自己的 Key。
				</div>
				<el-button type="primary" size="small" @click="openAssign(drawer.channel)">
					<el-icon style="margin-right:4px"><ele-Plus /></el-icon>代配临时 Key
				</el-button>
			</div>

			<div v-loading="drawer.loading">
				<el-table :data="drawer.keys" size="small" :header-cell-style="headerStyle" empty-text="该渠道还没有配置任何 Key">
					<el-table-column label="Provider" width="100">
						<template #default="{ row }">
							<el-tag size="small" effect="plain">{{ providerLabel(row.provider) }}</el-tag>
						</template>
					</el-table-column>
					<el-table-column label="名称 / Key" min-width="160">
						<template #default="{ row }">
							<div class="key-name">{{ row.name }}</div>
							<div class="mono">{{ row.key_mask || '-' }}</div>
							<div v-if="row.remark" class="muted tiny">{{ row.remark }}</div>
						</template>
					</el-table-column>
					<el-table-column label="状态" width="86" align="center">
						<template #default="{ row }">
							<el-tag :type="row.is_active ? 'success' : 'info'" size="small" effect="dark">
								{{ row.is_active ? '启用' : '停用' }}
							</el-tag>
						</template>
					</el-table-column>
					<el-table-column label="到期" width="120">
						<template #default="{ row }">
							<span :class="{ danger: isExpiringSoon(row.expires_at) }">
								{{ row.expires_at ? shortDate(row.expires_at) : '-' }}
							</span>
						</template>
					</el-table-column>
					<el-table-column label="操作" width="210" align="center" fixed="right">
						<template #default="{ row }">
							<el-button size="small" @click="openEdit(row)">编辑</el-button>
							<el-button size="small" @click="toggleKey(row)">{{ row.is_active ? '停用' : '启用' }}</el-button>
							<el-button v-if="row.provider === 'qveris'" size="small" :loading="drawer.testingId === row.id"
								@click="testKey(row)">测试</el-button>
							<el-button size="small" type="danger" @click="removeKey(row)">删除</el-button>
						</template>
					</el-table-column>
				</el-table>
			</div>
		</el-drawer>

		<!-- 新增 / 编辑 Key -->
		<el-dialog v-model="form.visible" :title="form.title" width="560px" :close-on-click-modal="false" destroy-on-close>
			<el-form :model="form.data" label-width="104px">
				<el-form-item label="Provider">
					<el-select v-model="form.data.provider" :disabled="!!form.data.id" style="width: 100%"
						@change="onProviderChange">
						<el-option v-for="p in providers" :key="p.key" :label="p.label" :value="p.key" />
					</el-select>
				</el-form-item>
				<el-form-item label="名称">
					<el-input v-model="form.data.name" placeholder="如 免费号1 / 临时备用" />
				</el-form-item>
				<el-form-item label="API Key" :required="!form.data.id">
					<el-input v-model="form.data.api_key" type="password" show-password
						:placeholder="form.data.id ? '留空则不修改' : '填写该 provider 的 API Key'" />
				</el-form-item>
				<el-form-item label="Base URL">
					<el-input v-model="form.data.base_url" :placeholder="metaFor(form.data.provider).base" />
				</el-form-item>
				<el-form-item label="模型">
					<el-input v-model="form.data.model" :placeholder="metaFor(form.data.provider).model || '可留空'" />
				</el-form-item>
				<el-form-item label="到期时间">
					<el-date-picker v-model="form.data.expires_at" type="datetime" style="width: 100%"
						value-format="YYYY-MM-DD HH:mm:ss" placeholder="留空表示长期有效" />
				</el-form-item>
				<el-form-item label="备注">
					<el-input v-model="form.data.remark" placeholder="如 超管代配临时 Key，请尽快替换" />
				</el-form-item>
				<el-form-item label="标记临时">
					<el-switch v-model="form.data.temporary" />
					<span class="muted" style="margin-left: 8px">临时 Key 会在列表中高亮并到期提醒</span>
				</el-form-item>
				<el-form-item label="启用">
					<el-switch v-model="form.data.is_active" />
				</el-form-item>
			</el-form>
			<template #footer>
				<div style="text-align: right">
					<el-button type="primary" :loading="form.saving" @click="saveKey">保存</el-button>
					<el-button @click="form.visible = false">取消</el-button>
				</div>
			</template>
		</el-dialog>
	</div>
</template>

<script setup lang="ts" name="adminChannelAiKeys">
import { computed, onMounted, reactive, ref } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import {
	createAiKey,
	deleteAiKey,
	getChannelAiKeys,
	listAiKeys,
	testAiKey,
	updateAiKey,
} from '/@/api/aikeys';

const headerStyle = { background: '#1f1f1f', color: '#b1b4b8', borderColor: '#2a2a2a' };

const PROVIDER_META: Record<string, { base: string; model: string }> = {
	qveris: { base: 'https://qveris.ai/api/v1', model: '' },
	deepseek: { base: 'https://api.deepseek.com', model: 'deepseek-flash' },
	vllm: { base: 'https://api.siliconflow.cn', model: 'Qwen/Qwen3-VL-30B-A3B-Instruct' },
	pageindex: { base: 'https://api.deepseek.com/v1', model: 'openai/deepseek-flash' },
};

const data = ref<any>({ fallback_to_global: true, providers: [], summary: {}, items: [] });
const loading = ref(false);
const keyword = ref('');
const statusFilter = ref('all');

const providers = computed<any[]>(() => data.value.providers || []);
const summary = computed<any>(() => data.value.summary || {});

const filtered = computed(() => {
	const kw = keyword.value.trim().toLowerCase();
	return (data.value.items || []).filter((row: any) => {
		if (kw && !`${row.tenant_name || ''} ${row.tenant_code || ''}`.toLowerCase().includes(kw)) return false;
		if (statusFilter.value === 'missing') return !row.all_configured;
		if (statusFilter.value === 'complete') return row.all_configured;
		if (statusFilter.value === 'temp') return row.temporary_count > 0;
		if (statusFilter.value === 'expiring') return row.expiring_soon;
		return true;
	});
});

const rowClass = ({ row }: any) => (row.expiring_soon ? 'row-expiring' : '');

const formatCredit = (n: any) =>
	n === null || n === undefined ? '-' : Number(n).toLocaleString(undefined, { maximumFractionDigits: 2 });

const providerLabel = (key: string) => providers.value.find((p) => p.key === key)?.label || key;
const metaFor = (key: string) => PROVIDER_META[key] || { base: '', model: '' };

const providerTag = (cell: any) => {
	if (!cell) return { type: 'info', text: '-' };
	if (cell.configured) return { type: 'success', text: `${cell.active_count} 个` };
	if (cell.has_key) return { type: 'warning', text: '已停用' };
	return data.value.fallback_to_global
		? { type: 'info', text: '未配(可回退)' }
		: { type: 'danger', text: '未配(将拒绝)' };
};

const expiryLabel = (row: any) => {
	const days = row.nearest_expiry_days;
	if (days === null || days === undefined) return shortDate(row.nearest_expiry);
	if (days < 0) return `已过期`;
	if (days === 0) return `今天到期`;
	return `剩 ${days} 天`;
};

const shortDate = (s: string) => (s ? String(s).slice(0, 10) : '-');
const isExpiringSoon = (s: string) => {
	if (!s) return false;
	const t = new Date(String(s).replace(/-/g, '/')).getTime();
	return t - Date.now() <= 7 * 24 * 3600 * 1000;
};

const load = async () => {
	loading.value = true;
	try {
		const res: any = await getChannelAiKeys();
		if (res.code === 2000) {
			data.value = res.data || { providers: [], summary: {}, items: [] };
		} else {
			ElMessage.error(res.msg || '加载失败');
		}
	} catch (e: any) {
		ElMessage.error(e?.message || '加载失败');
	} finally {
		loading.value = false;
	}
};

// ---------- 抽屉：渠道 Key 管理 ----------
const drawer = reactive<any>({ visible: false, title: '', channel: null, keys: [], loading: false, testingId: 0 });

const openManage = (row: any) => {
	drawer.channel = row;
	drawer.title = `渠道 AI Key · ${row.tenant_name}`;
	drawer.visible = true;
	loadChannelKeys();
};

const loadChannelKeys = async () => {
	if (!drawer.channel) return;
	drawer.loading = true;
	try {
		const res: any = await listAiKeys({ tenant_id: drawer.channel.tenant_id });
		if (res.code === 2000) drawer.keys = res.data || [];
		else ElMessage.error(res.msg || '加载渠道 Key 失败');
	} catch (e: any) {
		ElMessage.error(e?.message || '加载渠道 Key 失败');
	} finally {
		drawer.loading = false;
	}
};

const toggleKey = async (row: any) => {
	const res: any = await updateAiKey(row.id, { is_active: !row.is_active });
	if (res.code === 2000) {
		ElMessage.success(row.is_active ? '已停用' : '已启用');
		await refreshAll();
	} else {
		ElMessage.error(res.msg || '操作失败');
	}
};

const testKey = async (row: any) => {
	drawer.testingId = row.id;
	try {
		const res: any = await testAiKey(row.id);
		if (res.code === 2000) {
			const balance = formatCredit(res.data?.balance);
			ElMessage.success(balance === '-' ? '连接成功' : `连接成功，当前余额 ${balance}`);
		} else {
			ElMessage.error(res.msg || '测试失败');
		}
	} catch (e: any) {
		ElMessage.error(e?.message || '测试失败');
	} finally {
		drawer.testingId = 0;
		await refreshAll();
	}
};

const removeKey = async (row: any) => {
	try {
		await ElMessageBox.confirm(`确认删除「${row.name || row.key_mask}」？`, '删除 Key', { type: 'warning' });
	} catch {
		return;
	}
	const res: any = await deleteAiKey(row.id);
	if (res.code === 2000) {
		ElMessage.success('已删除');
		await refreshAll();
	} else {
		ElMessage.error(res.msg || '删除失败');
	}
};

// ---------- 新增 / 编辑 ----------
const form = reactive<any>({ visible: false, title: '', saving: false, data: {} });

const defaultExpiry = () => {
	const d = new Date(Date.now() + 30 * 24 * 3600 * 1000);
	const p = (n: number) => String(n).padStart(2, '0');
	return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:00`;
};

const openAssign = (row: any) => {
	const missing = (row?.missing_providers || [])[0] || 'qveris';
	const meta = metaFor(missing);
	form.title = `代配临时 Key · ${row?.tenant_name || ''}`;
	form.data = {
		id: 0,
		tenant_id: row?.tenant_id,
		provider: missing,
		name: '超管代配临时 Key',
		api_key: '',
		base_url: meta.base,
		model: meta.model,
		expires_at: defaultExpiry(),
		remark: '超管代配临时 Key，请尽快替换为自己的 Key',
		temporary: true,
		is_active: true,
	};
	form.visible = true;
};

const openEdit = (row: any) => {
	form.title = `编辑 Key · ${row.name || ''}`;
	form.data = {
		id: row.id,
		tenant_id: row.tenant_id,
		provider: row.provider,
		name: row.name,
		api_key: '',
		base_url: row.base_url || '',
		model: row.model || '',
		expires_at: row.expires_at || '',
		remark: row.remark || '',
		temporary: !!row.extra?.temporary || (row.remark || '').includes('临时'),
		is_active: !!row.is_active,
	};
	form.visible = true;
};

const onProviderChange = (key: string) => {
	const meta = metaFor(key);
	form.data.base_url = meta.base;
	form.data.model = meta.model;
};

const saveKey = async () => {
	if (!form.data.id && !form.data.api_key) {
		ElMessage.warning('请填写 API Key');
		return;
	}
	form.saving = true;
	try {
		const payload: any = {
			provider: form.data.provider,
			name: form.data.name,
			api_key: form.data.api_key,
			base_url: form.data.base_url,
			model: form.data.model,
			expires_at: form.data.expires_at || null,
			remark: form.data.remark,
			is_active: form.data.is_active,
			extra: { temporary: !!form.data.temporary },
		};
		if (form.data.provider === 'pageindex') payload.extra.index_model = form.data.model;
		let res: any;
		if (form.data.id) {
			res = await updateAiKey(form.data.id, payload);
		} else {
			payload.tenant_id = form.data.tenant_id;
			res = await createAiKey(payload);
		}
		if (res.code === 2000) {
			ElMessage.success('已保存');
			form.visible = false;
			await refreshAll();
		} else {
			ElMessage.error(res.msg || '保存失败');
		}
	} catch (e: any) {
		ElMessage.error(e?.message || '保存失败');
	} finally {
		form.saving = false;
	}
};

const refreshAll = async () => {
	await load();
	if (drawer.visible && drawer.channel) {
		const row = (data.value.items || []).find((x: any) => x.tenant_id === drawer.channel.tenant_id);
		if (row) drawer.channel = row;
		await loadChannelKeys();
	}
};

onMounted(load);
</script>

<style scoped lang="scss">
.ch-ai-keys {
	--cn-text: #dadada;
	--cn-text-strong: #eaeaea;
	--cn-muted: #b1b4b8;
	--cn-faint: #8f9297;
	--cn-card: #1a1a1c;
	--cn-card-2: #212121;
	--cn-border: #2a2a2a;
	color: var(--cn-text);
	padding: 4px 2px 40px;

	.page-head {
		display: flex;
		align-items: flex-start;
		justify-content: space-between;
		gap: 20px;
		margin-bottom: 18px;

		.title {
			margin: 0 0 8px;
			font-size: 22px;
			font-weight: 600;
			color: var(--cn-text-strong);
		}
		.sub {
			margin: 0;
			max-width: 820px;
			font-size: 13px;
			line-height: 1.7;
			color: var(--cn-muted);
		}
		.head-right {
			display: flex;
			align-items: center;
			gap: 10px;
			flex-shrink: 0;
		}
	}

	.stat-grid {
		display: grid;
		grid-template-columns: repeat(6, minmax(0, 1fr));
		gap: 12px;
		margin-bottom: 16px;

		.stat-card {
			background: var(--cn-card);
			border: 1px solid var(--cn-border);
			border-radius: 12px;
			padding: 14px 16px;

			.stat-value {
				font-size: 24px;
				font-weight: 700;
				color: #f4f4f5;
				line-height: 1.2;
			}
			.stat-label {
				margin-top: 4px;
				font-size: 12.5px;
				color: var(--cn-muted);
			}
			&.ok .stat-value { color: #67c23a; }
			&.warn .stat-value { color: #e6a23c; }
			&.danger .stat-value { color: #f56c6c; }
			&.temp .stat-value { color: #b58cff; }
		}
	}

	.toolbar {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 16px;
		margin-bottom: 12px;
		flex-wrap: wrap;

		.search { width: 280px; }
	}
	.table-wrap {
		background: var(--cn-card);
		border: 1px solid var(--cn-border);
		border-radius: 12px;
		overflow: hidden;
	}

	.ch-name {
		display: flex;
		align-items: center;
		gap: 8px;
		font-weight: 600;
		color: #f4f4f5;
	}
	.ch-code {
		margin-top: 2px;
		font-family: ui-monospace, monospace;
		font-size: 12px;
		color: var(--cn-faint);
	}
	.cell-extra {
		margin-top: 4px;
		font-size: 12px;
		color: var(--cn-muted);
	}
	.muted { color: var(--cn-muted); }
	.tiny { font-size: 11.5px; }
	.mono {
		font-family: ui-monospace, monospace;
		font-size: 12px;
		color: var(--cn-muted);
	}
	.danger { color: #f56c6c; font-weight: 600; }

	.drawer-head {
		display: flex;
		align-items: flex-start;
		justify-content: space-between;
		gap: 14px;
		margin-bottom: 14px;

		.drawer-hint {
			font-size: 12.5px;
			line-height: 1.7;
			color: var(--cn-muted);
		}
	}
	.key-name {
		font-weight: 600;
		color: var(--cn-text-strong);
	}

	:deep(.row-expiring) td { background: rgba(245, 108, 108, 0.06) !important; }
}
</style>
