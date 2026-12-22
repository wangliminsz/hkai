<template>
	<div class="feishu-groups">
		<div class="toolbar">
			<div class="left">
				<span class="title">飞书群列表</span>
				<span class="count" v-if="!loading">
					共 {{ items.length }} 个 · 已启用 {{ enabledCount }} 个
				</span>
			</div>
			<div class="right">
				<el-input v-model="keyword" class="search-inp" placeholder="搜索群名称 / 渠道" clearable>
					<template #prefix><el-icon class="search-ico"><ele-Search /></el-icon></template>
				</el-input>
				<el-button class="reload-btn" :loading="loading" @click="load">
					<el-icon style="margin-right: 4px"><ele-Refresh /></el-icon>刷新
				</el-button>
				<el-button type="success" :loading="bulkBusy" :disabled="!items.length || enabledCount === items.length" @click="bulkToggle(true)">
					<el-icon style="margin-right: 4px"><ele-Select /></el-icon>全部启用
				</el-button>
				<el-button type="danger" :loading="bulkBusy" :disabled="!items.length || enabledCount === 0" @click="bulkToggle(false)">
					<el-icon style="margin-right: 4px"><ele-CloseBold /></el-icon>全部停用
				</el-button>
			</div>
		</div>

		<div class="hint">
			这里汇总<b>所有渠道</b>添加的飞书群。基金 / 新闻会推送到<b>所有已启用</b>的群；AI 资讯只推送到同时开启「AI 资讯」的群。
			可直接开关单个群，或一键启用 / 停用全部群。
		</div>

		<div v-if="!loading && !filtered.length" class="empty">
			<div class="empty-ico"><el-icon><ele-ChatDotRound /></el-icon></div>
			<div class="empty-txt">暂无飞书群</div>
		</div>

		<div v-else v-loading="loading" class="list-wrap">
			<el-table :data="filtered" size="default" stripe :header-cell-style="listHeaderStyle">
				<el-table-column label="群名称" min-width="170">
					<template #default="{ row }"><span class="cname">{{ row.name }}</span></template>
				</el-table-column>
				<el-table-column label="所属渠道" min-width="200">
					<template #default="{ row }">
						<div class="tenant-cell">
							<span class="cname">{{ row.tenant_name || '-' }}</span>
							<span v-if="row.tenant_code" class="mono">{{ row.tenant_code }}</span>
						</div>
					</template>
				</el-table-column>
				<el-table-column label="Webhook" min-width="260">
					<template #default="{ row }">
						<el-tooltip :content="row.webhook_url" placement="top" :show-after="300">
							<span class="mono">{{ truncate(row.webhook_url) }}</span>
						</el-tooltip>
					</template>
				</el-table-column>
				<el-table-column prop="remark" label="备注" min-width="140" show-overflow-tooltip>
					<template #default="{ row }"><span class="muted">{{ row.remark || '-' }}</span></template>
				</el-table-column>
				<el-table-column prop="created_at" label="创建时间" min-width="160">
					<template #default="{ row }"><span class="muted">{{ row.created_at || '-' }}</span></template>
				</el-table-column>
				<el-table-column label="启用" width="100" align="center" fixed="right">
					<template #default="{ row }">
						<el-switch :model-value="row.enabled" :loading="row._busy" @change="(val: boolean) => toggle(row, val)" />
					</template>
				</el-table-column>
				<el-table-column label="AI 资讯" width="110" align="center" fixed="right">
					<template #default="{ row }">
						<el-switch :model-value="row.ai_news_enabled" :loading="row._aiBusy" @change="(val: boolean) => toggleAi(row, val)" />
					</template>
				</el-table-column>
			</el-table>
		</div>
	</div>
</template>

<script setup lang="ts" name="adminFeishuGroups">
import { ref, computed, onMounted } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { listAllFeishuGroups, toggleFeishuGroup, toggleFeishuGroupAi, bulkToggleFeishuGroups } from './api';

const listHeaderStyle = { background: '#1f1f1f', color: '#b1b4b8', borderColor: '#2a2a2a' };
const loading = ref(false);
const bulkBusy = ref(false);
const keyword = ref('');
const items = ref<any[]>([]);

const enabledCount = computed(() => items.value.filter((it) => it.enabled).length);

const filtered = computed(() => {
	const kw = keyword.value.trim().toLowerCase();
	if (!kw) return items.value;
	return items.value.filter(
		(it) => (it.name || '').toLowerCase().includes(kw) || (it.tenant_name || '').toLowerCase().includes(kw) || (it.tenant_code || '').toLowerCase().includes(kw)
	);
});

const truncate = (s: string) => (s && s.length > 48 ? s.slice(0, 48) + '…' : s);

const load = async () => {
	loading.value = true;
	try {
		const res: any = await listAllFeishuGroups();
		if (res.code === 2000) {
			items.value = (res.data?.items || []).map((it: any) => ({ ...it, _busy: false, _aiBusy: false }));
		} else {
			ElMessage.error(res.msg || '加载失败');
		}
	} catch (e: any) {
		ElMessage.error(e?.message || '加载失败');
	} finally {
		loading.value = false;
	}
};

const toggle = async (row: any, val: boolean) => {
	row._busy = true;
	try {
		const res: any = await toggleFeishuGroup(row.id, val);
		if (res.code === 2000) {
			row.enabled = res.data?.enabled ?? val;
			ElMessage.success(res.msg || (row.enabled ? '已启用' : '已停用'));
		} else {
			ElMessage.warning(res.msg || '操作失败');
		}
	} catch (e: any) {
		ElMessage.error(e?.message || '操作失败');
	} finally {
		row._busy = false;
	}
};

const toggleAi = async (row: any, val: boolean) => {
	row._aiBusy = true;
	try {
		const res: any = await toggleFeishuGroupAi(row.id, val);
		if (res.code === 2000) {
			row.ai_news_enabled = res.data?.ai_news_enabled ?? val;
			ElMessage.success(res.msg || (row.ai_news_enabled ? '已开启 AI 资讯' : '已关闭 AI 资讯'));
		} else {
			ElMessage.warning(res.msg || '操作失败');
		}
	} catch (e: any) {
		ElMessage.error(e?.message || '操作失败');
	} finally {
		row._aiBusy = false;
	}
};

const bulkToggle = async (enabled: boolean) => {
	const action = enabled ? '启用' : '停用';
	try {
		await ElMessageBox.confirm(`确认${action}所有渠道的全部飞书群？`, `全部${action}`, { type: 'warning' });
	} catch {
		return;
	}
	bulkBusy.value = true;
	try {
		const res: any = await bulkToggleFeishuGroups(enabled);
		if (res.code === 2000) {
			ElMessage.success(res.msg || `已全部${action}`);
			await load();
		} else {
			ElMessage.warning(res.msg || '操作失败');
		}
	} catch (e: any) {
		ElMessage.error(e?.message || '操作失败');
	} finally {
		bulkBusy.value = false;
	}
};

onMounted(load);
</script>

<style scoped lang="scss">
.feishu-groups {
	--cn-text: #eaeaea;
	--cn-muted: #b1b4b8;
	--cn-border: #2a2a2a;
	color: var(--cn-text);

	.toolbar {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 12px;
		margin-bottom: 14px;

		.left .title { font-size: 18px; font-weight: 600; color: #f4f4f5; }
		.left .count { margin-left: 8px; font-size: 13px; color: #b1b4b8; }
		.right { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }

		.search-inp {
			width: 240px;
			:deep(.el-input__wrapper) {
				background: #1a1a1c;
				box-shadow: 0 0 0 1px var(--cn-border) inset;
			}
			:deep(.el-input__inner) { color: var(--cn-text); }
		}
		.search-ico { color: #b1b4b8; }

		.reload-btn {
			background: rgba(64, 158, 255, 0.2);
			border-color: rgba(64, 158, 255, 0.35);
			color: #9ec9ff;
			&:hover, &:focus {
				background: rgba(64, 158, 255, 0.3);
				border-color: rgba(64, 158, 255, 0.5);
				color: #bcd9ff;
			}
		}
	}

	.hint {
		font-size: 12.5px; line-height: 1.7; color: var(--cn-muted);
		background: #1a1a1c; border: 1px solid var(--cn-border);
		border-radius: 10px; padding: 10px 14px; margin-bottom: 14px;
	}

	.empty {
		text-align: center;
		padding: 80px 0;
		color: var(--cn-muted);
		.empty-ico { font-size: 42px; color: #37373a; margin-bottom: 12px; }
		.empty-txt { font-size: 14px; }
	}

	.list-wrap {
		background: #1a1a1c;
		border: 1px solid var(--cn-border);
		border-radius: 12px;
		overflow: hidden;

		:deep(.el-table) {
			--el-table-border-color: #2a2a2a;
			--el-table-bg-color: transparent;
			--el-table-tr-bg-color: transparent;
			--el-table-header-bg-color: transparent;
			--el-table-row-hover-bg-color: rgba(255, 255, 255, 0.04);
			--el-table-text-color: #d8dade;
			--el-table-header-text-color: #b1b4b8;
			background: transparent;
			.el-table__cell { color: #d8dade; }
		}
	}

	.tenant-cell { display: flex; flex-direction: column; gap: 2px; }
	.cname { color: #f4f4f5; font-weight: 500; }
	.mono { color: #9ec9ff; font-family: ui-monospace, monospace; font-size: 12px; }
	.muted { color: #9b9da1; font-size: 13px; }
}
</style>
