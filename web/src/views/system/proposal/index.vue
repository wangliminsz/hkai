<template>
	<div class="prop">
		<div v-if="!accessChecked" class="card muted-card">正在检查权限…</div>
		<div v-else-if="!access.allowed" class="card denied">
			没有计划书生成权限。渠道员工请联系渠道经理开通。
		</div>
		<template v-else>
		<div class="prop-bar">
			<h2 class="prop-title">计划书生成</h2>
			<el-select v-model="portalId" class="p-portal" placeholder="选择保险公司">
				<el-option v-for="p in portals" :key="p.id" :value="p.id" :label="p.name" />
			</el-select>
			<span class="muted">选择公司 → 输入客户资料 → 自动登录门户生成计划书 PDF</span>
			<el-button v-if="access.can_manage" size="small" @click="openPortalDlg">保险公司账号</el-button>
			<el-button v-if="access.can_manage" size="small" @click="openUserDlg">生成权限</el-button>
		</div>

		<div v-if="!portals.length" class="card warn-box">
			<span v-if="access.scope === 'tenant'">请先配置本渠道保险公司账号。</span>
			<span v-else>暂无可用保险公司账号，请联系管理员。</span>
			<el-button v-if="access.can_manage" type="primary" size="small" @click="openPortalDlg">去配置</el-button>
		</div>

		<section class="card catalog">
			<div class="row-between">
				<strong>可生成计划书（{{ products.length }} 个产品）</strong>
				<span class="muted">当前系统支持以下险种与缴费期 · 点击产品可填入示例</span>
			</div>
			<div class="prod-grid">
				<div v-for="p in products" :key="p.code" class="prod" title="点击填入示例提示词" @click="useExample(p)">
					<div class="prod-name">
						<span>
							{{ p.name }}
							<span class="muted" v-if="p.category">· {{ p.category }}</span>
						</span>
						<span class="example-hint">示例</span>
					</div>
					<div v-for="v in p.variants" :key="v.tier || 'default'" class="prod-variant">
						<span v-if="v.tier" class="tier">{{ v.tier }}</span>
						<span>{{ v.periods.join(' / ') }}</span>
					</div>
				</div>
			</div>
		</section>

		<section class="card">
			<div class="prompt-wrap">
				<el-input v-model="text" type="textarea" :rows="4" resize="none" :placeholder="EXAMPLE_PROMPT" />
				<el-tooltip content="复制示例提示词" placement="top">
					<el-icon class="copy-ico" @click="copyExample"><ele-CopyDocument /></el-icon>
				</el-tooltip>
			</div>
			<div class="actions">
				<label class="chk">
					<el-switch v-model="drill" size="small" /> 仅演练（不出单，无 PDF）
				</label>
				<el-button type="primary" :loading="submitting" :disabled="!text.trim() || !portalId" @click="submit">
					开始生成
				</el-button>
			</div>
		</section>

		<section v-if="job" class="card">
			<div class="row-between">
				<div>
					状态：<el-tag :type="tagType(job.status)" size="small" effect="dark">{{ statusLabel(job.status) }}</el-tag>
					<span class="muted"> #{{ job.id }}</span>
					<span v-if="job.portal" class="muted"> · {{ job.portal.name }}</span>
					<span v-if="job.status === 'running'" class="muted"> · 已运行 {{ elapsedText(job.elapsed_seconds) }}</span>
					<span v-else-if="job.status === 'queued'" class="muted"> · 等待开始</span>
					<span v-else-if="job.finished_at" class="muted"> · 用时 {{ elapsedText(job.elapsed_seconds) }}</span>
				</div>
				<el-button
					v-if="job.status === 'succeeded' && job.download_url"
					tag="a"
					:href="downloadHref(job)"
					:download="job.pdf_name || 'proposal.pdf'"
					size="small"
					type="primary"
				>
					下载 PDF（{{ job.pdf_name }}）
				</el-button>
			</div>
			<p v-if="job.error" class="err">{{ job.error }}</p>
			<p v-if="job.status === 'running' && job.current_step" class="cur-step">
				当前步骤：{{ stripPrefix(job.current_step) }}
			</p>
			<pre ref="logsRef" class="logs">{{ job.logs || '（等待日志…）' }}</pre>
		</section>

		<section class="card">
			<div class="row-between">
				<strong>生成历史</strong>
				<el-button size="small" :loading="loading" @click="loadHistory">刷新</el-button>
			</div>
			<el-table :data="history" size="small" class="hist">
				<el-table-column prop="id" label="#" width="70" />
				<el-table-column label="状态" width="100">
					<template #default="{ row }">
						<el-tag :type="tagType(row.status)" size="small" effect="dark">{{ statusLabel(row.status) }}</el-tag>
					</template>
				</el-table-column>
				<el-table-column prop="text" label="客户资料" min-width="240" show-overflow-tooltip />
				<el-table-column label="进度" min-width="260">
					<template #default="{ row }">
						<div class="prog">
							<span class="prog-meta">
								<template v-if="row.status === 'running'">已运行 {{ elapsedText(row.elapsed_seconds) }}</template>
								<template v-else-if="row.status === 'queued'">等待 worker…</template>
								<template v-else-if="row.status === 'succeeded'">用时 {{ elapsedText(row.elapsed_seconds) }}</template>
								<template v-else>{{ elapsedText(row.elapsed_seconds) }}</template>
							</span>
							<el-tooltip v-if="(row.status === 'running' || row.status === 'queued') && row.current_step"
								:content="row.current_step" placement="top">
								<span class="prog-step">{{ stripPrefix(row.current_step) }}</span>
							</el-tooltip>
						</div>
					</template>
				</el-table-column>
				<el-table-column prop="created_at" label="时间" width="170" />
				<el-table-column label="操作" width="160" align="center">
					<template #default="{ row }">
						<el-button size="small" @click="showJob(row)">详情</el-button>
						<el-button
							v-if="row.status === 'succeeded' && row.download_url"
							tag="a"
							:href="downloadHref(row)"
							:download="row.pdf_name || 'proposal.pdf'"
							size="small"
						>
							下载
						</el-button>
					</template>
				</el-table-column>
			</el-table>
		</section>
		</template>

		<!-- 渠道经理：本渠道保险公司账号 -->
		<el-dialog v-model="portalDlg" title="保险公司账号（本渠道）" width="760px" destroy-on-close>
			<div class="dlg-hint">这里配置的账号只供本渠道使用；密码只写不回显，留空表示不修改。</div>
			<el-table :data="tenantPortals" size="small" v-loading="portalLoading">
				<el-table-column prop="name" label="公司" min-width="150" />
				<el-table-column prop="code" label="代号" width="80" />
				<el-table-column prop="account" label="账号" min-width="130" show-overflow-tooltip />
				<el-table-column label="密码" width="80">
					<template #default="{ row }">
						<el-tag :type="row.has_password ? 'success' : 'info'" size="small" effect="dark">
							{{ row.has_password ? '已设置' : '未设置' }}
						</el-tag>
					</template>
				</el-table-column>
				<el-table-column label="启用" width="70" align="center">
					<template #default="{ row }">
						<el-tag :type="row.enabled ? 'success' : 'info'" size="small" effect="dark">{{ row.enabled ? '启用' : '停用' }}</el-tag>
					</template>
				</el-table-column>
				<el-table-column label="操作" width="130" align="center">
					<template #default="{ row }">
						<el-button size="small" @click="editPortal(row)">编辑</el-button>
						<el-button size="small" type="danger" @click="removePortal(row)">删除</el-button>
					</template>
				</el-table-column>
			</el-table>

			<el-form :model="portalForm" label-width="90px" class="dlg-form">
				<el-form-item label="公司名称" required><el-input v-model="portalForm.name" placeholder="YF Life（萬通保險）" /></el-form-item>
				<el-form-item label="代号" required><el-input v-model="portalForm.code" placeholder="YF / AIA" /></el-form-item>
				<el-form-item label="门户驱动">
					<el-select v-model="portalForm.driver" style="width:100%">
						<el-option value="yf" label="万通 YF Life" />
						<el-option value="aia" label="AIA 友邦" />
						<el-option value="other" label="其他" />
					</el-select>
				</el-form-item>
				<el-form-item label="门户地址"><el-input v-model="portalForm.base_url" placeholder="https://..." /></el-form-item>
				<el-form-item label="登录账号"><el-input v-model="portalForm.account" /></el-form-item>
				<el-form-item label="登录密码">
					<el-input v-model="portalForm.password" type="password" show-password
						:placeholder="portalForm.id ? '留空表示不修改' : '登录密码'" autocomplete="new-password" />
				</el-form-item>
				<el-form-item label="启用"><el-switch v-model="portalForm.enabled" /></el-form-item>
				<el-form-item label="排序"><el-input-number v-model="portalForm.sort" :min="0" /></el-form-item>
				<el-form-item label="备注"><el-input v-model="portalForm.remark" /></el-form-item>
				<div class="dlg-actions">
					<el-button v-if="portalForm.id" @click="resetPortalForm">取消编辑</el-button>
					<el-button type="primary" :loading="portalSaving" @click="savePortal">
						{{ portalForm.id ? '保存修改' : '新增账号' }}
					</el-button>
				</div>
			</el-form>
		</el-dialog>

		<!-- 渠道经理：指定员工可生成 -->
		<el-dialog v-model="userDlg" title="生成权限（本渠道员工）" width="680px" destroy-on-close>
			<div class="dlg-hint">被勾选的员工可以生成计划书，使用本渠道共享账号；渠道经理默认拥有权限。</div>
			<div class="dlg-search">
				<el-input v-model="userKeyword" placeholder="搜索账号 / 姓名 / 邮箱" clearable @keyup.enter="loadTenantUsers" />
				<el-button size="small" @click="loadTenantUsers">搜索</el-button>
			</div>
			<el-table :data="tenantUsers" size="small" v-loading="userLoading" max-height="420">
				<el-table-column prop="name" label="姓名" min-width="110" />
				<el-table-column prop="username" label="账号" min-width="150" show-overflow-tooltip />
				<el-table-column prop="dept_name" label="部门" min-width="120" show-overflow-tooltip />
				<el-table-column label="可生成计划书" width="130" align="center">
					<template #default="{ row }">
						<el-switch
							:model-value="row.can_generate"
							:disabled="row.is_manager || row.saving"
							@change="(v) => toggleUser(row, v)"
						/>
						<span v-if="row.is_manager" class="muted">经理</span>
					</template>
				</el-table-column>
			</el-table>
		</el-dialog>
	</div>
</template>

<script setup lang="ts" name="proposalGen">
import { ref, nextTick, onMounted, onUnmounted } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { getBaseURL } from '/@/utils/baseUrl';
import {
	getProposalAccess,
	getPortals,
	getProducts,
	listJobs,
	createJob,
	getJob,
	listTenantPortals,
	createTenantPortal,
	updateTenantPortal,
	deleteTenantPortal,
	listTenantUsers,
	grantTenantUser,
} from './api';

const EXAMPLE_PROMPT =
	'Mr.VIP，男性，40 岁，非吸烟者，投保尚裕寿险，保额 100 万美元，缴费期 20 年，居住地中国大陆';

const buildExample = (p: any) => {
	const variant = p.variants?.[0] || {};
	const tier = variant.tier || '';
	const rawPeriod = variant.periods?.[0] || '20年缴';
	const isSavings = /儲蓄|储蓄|年金/.test(p.category || '');
	const parts = [
		'Mr.VIP', '男性', '40 岁', '非吸烟者',
		`投保${p.name}${tier ? `（${tier}）` : ''}`,
		isSavings ? '每年保费 1 万美元' : '保额 100 万美元',
		rawPeriod === '一次过缴付' ? '一次过缴付' : `缴费期 ${rawPeriod.replace(/缴$/, '')}`,
	];
	if (isSavings) parts.push('自保单 20 年起，至保单结束，每年提取最大值');
	parts.push('居住地中国大陆');
	return parts.join('，');
};

const useExample = (p: any) => {
	text.value = buildExample(p);
	ElMessage.success('已填入示例，可直接修改后生成');
};

const copyExample = async () => {
	try {
		await navigator.clipboard.writeText(EXAMPLE_PROMPT);
	} catch {
		const area = document.createElement('textarea');
		area.value = EXAMPLE_PROMPT;
		area.style.position = 'fixed';
		area.style.opacity = '0';
		document.body.appendChild(area);
		area.select();
		document.execCommand('copy');
		area.remove();
	}
	ElMessage.success('已复制示例，可粘贴后修改');
};

const portals = ref<any[]>([]);
const products = ref<any[]>([]);
const portalId = ref<number | ''>('');
const text = ref('');
const drill = ref(false);
const submitting = ref(false);
const loading = ref(false);
const job = ref<any>(null);
const history = ref<any[]>([]);
const logsRef = ref<HTMLElement | null>(null);
let timer: any = null;
let histTimer: any = null;

const accessChecked = ref(false);
const access = ref<any>({ allowed: false, can_manage: false, scope: '', has_portal: false });

const portalDlg = ref(false);
const portalLoading = ref(false);
const portalSaving = ref(false);
const tenantPortals = ref<any[]>([]);
const emptyPortalForm = () => ({
	id: 0, name: '', code: '', driver: 'yf', base_url: '', account: '',
	password: '', enabled: true, sort: 1, remark: '',
});
const portalForm = ref<any>(emptyPortalForm());

const userDlg = ref(false);
const userLoading = ref(false);
const tenantUsers = ref<any[]>([]);
const userKeyword = ref('');

const LABELS: Record<string, string> = {
	queued: '排队中', running: '生成中', needs_human: '需人工', succeeded: '已完成', failed: '失败',
};
const statusLabel = (s: string) => LABELS[s] || s;
const tagType = (s: string) => ({ succeeded: 'success', running: 'primary', queued: 'info', needs_human: 'warning', failed: 'danger' } as any)[s] || 'info';
const isActive = (row: any) => row?.status === 'queued' || row?.status === 'running';
const elapsedText = (sec: number) => {
	const s = Math.max(0, Number(sec) || 0);
	const m = Math.floor(s / 60);
	const r = s % 60;
	return m ? `${m}分${r}秒` : `${r}秒`;
};
const stripPrefix = (line: string) =>
	(line || '').replace(/^\[\d{2}:\d{2}:\d{2} \+\d{2}:\d{2} Δ\d{2}:\d{2}\]\s*/, '');

const loadAccess = async () => {
	try {
		const res: any = await getProposalAccess();
		if (res.code === 2000 && res.data) access.value = res.data;
	} catch {
		access.value = { allowed: false, can_manage: false, scope: '', has_portal: false };
	} finally {
		accessChecked.value = true;
	}
};

const loadPortals = async () => {
	try {
		const res: any = await getPortals();
		if (res.code === 2000) {
			portals.value = res.data || [];
			if (!portals.value.some((p: any) => p.id === portalId.value)) {
				portalId.value = portals.value[0]?.id || '';
			}
		}
	} catch (e: any) {
		ElMessage.error(e?.message || '加载公司失败');
	}
};

// -- 渠道经理：保险公司账号 ------------------------------------------------
const resetPortalForm = () => {
	portalForm.value = emptyPortalForm();
};

const loadTenantPortals = async () => {
	portalLoading.value = true;
	try {
		const res: any = await listTenantPortals();
		if (res.code === 2000) tenantPortals.value = res.data || [];
		else ElMessage.error(res.msg || '加载账号失败');
	} catch (e: any) {
		ElMessage.error(e?.message || '加载账号失败');
	} finally {
		portalLoading.value = false;
	}
};

const openPortalDlg = async () => {
	portalDlg.value = true;
	resetPortalForm();
	await loadTenantPortals();
};

const editPortal = (row: any) => {
	portalForm.value = {
		id: row.id, name: row.name, code: row.code, driver: row.driver,
		base_url: row.base_url || '', account: row.account || '', password: '',
		enabled: row.enabled, sort: row.sort, remark: row.remark || '',
	};
};

const savePortal = async () => {
	const p = portalForm.value;
	if (!p.name || !p.code) {
		ElMessage.warning('请填写公司名称与代号');
		return;
	}
	portalSaving.value = true;
	try {
		const payload = {
			name: p.name, code: p.code, driver: p.driver, base_url: p.base_url,
			account: p.account, password: p.password, enabled: p.enabled,
			sort: p.sort, remark: p.remark,
		};
		const res: any = p.id
			? await updateTenantPortal(p.id, payload)
			: await createTenantPortal(payload);
		if (res.code === 2000) {
			ElMessage.success('已保存');
			resetPortalForm();
			await loadTenantPortals();
			await loadPortals();
		} else {
			ElMessage.error(res.msg || '保存失败');
		}
	} catch (e: any) {
		ElMessage.error(e?.message || '保存失败');
	} finally {
		portalSaving.value = false;
	}
};

const removePortal = async (row: any) => {
	try {
		await ElMessageBox.confirm(`确认删除「${row.name}」？`, '删除', { type: 'warning' });
	} catch {
		return;
	}
	const res: any = await deleteTenantPortal(row.id);
	if (res.code === 2000) {
		ElMessage.success('已删除');
		if (portalForm.value.id === row.id) resetPortalForm();
		await loadTenantPortals();
		await loadPortals();
	} else {
		ElMessage.error(res.msg || '删除失败');
	}
};

// -- 渠道经理：员工生成权限 ------------------------------------------------
const loadTenantUsers = async () => {
	userLoading.value = true;
	try {
		const res: any = await listTenantUsers(userKeyword.value.trim());
		if (res.code === 2000) tenantUsers.value = res.data?.items || [];
		else ElMessage.error(res.msg || '加载员工失败');
	} catch (e: any) {
		ElMessage.error(e?.message || '加载员工失败');
	} finally {
		userLoading.value = false;
	}
};

const openUserDlg = async () => {
	userDlg.value = true;
	userKeyword.value = '';
	await loadTenantUsers();
};

const toggleUser = async (row: any, value: any) => {
	row.saving = true;
	try {
		const res: any = await grantTenantUser(row.id, !!value);
		if (res.code === 2000) {
			row.can_generate = !!value;
			row.can_generate_raw = !!value;
		} else {
			ElMessage.error(res.msg || '保存失败');
		}
	} catch (e: any) {
		ElMessage.error(e?.message || '保存失败');
	} finally {
		row.saving = false;
	}
};

const loadProducts = async () => {
	try {
		const res: any = await getProducts();
		if (res.code === 2000) products.value = res.data || [];
	} catch (e: any) {
		ElMessage.error(e?.message || '加载可生成计划书失败');
	}
};

const scrollLogs = () => {
	nextTick(() => {
		const el = logsRef.value;
		if (el) el.scrollTop = el.scrollHeight;
	});
};

const startHistPolling = () => {
	if (histTimer) return;
	histTimer = setInterval(async () => {
		if (!history.value.some(isActive)) {
			clearInterval(histTimer);
			histTimer = null;
			return;
		}
		await loadHistory(true);
	}, 4000);
};

const loadHistory = async (silent = false) => {
	if (!silent) loading.value = true;
	try {
		const res: any = await listJobs();
		if (res.code === 2000) history.value = res.data || [];
	} catch (e: any) {
		if (!silent) ElMessage.error(e?.message || '加载历史失败');
	} finally {
		if (!silent) loading.value = false;
	}
	if (history.value.some(isActive)) startHistPolling();
};

const poll = () => {
	if (timer) return;
	timer = setInterval(async () => {
		if (!job.value || (job.value.status !== 'queued' && job.value.status !== 'running')) {
			clearInterval(timer);
			timer = null;
			return;
		}
		try {
			const res: any = await getJob(job.value.id);
			if (res.code === 2000) {
				job.value = res.data;
				scrollLogs();
				if (job.value.status !== 'queued' && job.value.status !== 'running') {
					clearInterval(timer);
					timer = null;
					loadHistory();
				}
			}
		} catch {
			/* ignore */
		}
	}, 2500);
};

const showJob = (row: any) => {
	if (timer) {
		clearInterval(timer);
		timer = null;
	}
	job.value = row;
	scrollLogs();
	if (isActive(row)) poll();
};

const submit = async () => {
	submitting.value = true;
	try {
		const res: any = await createJob({ portal_id: portalId.value, text: text.value.trim(), create_pdf: !drill.value });
		if (res.code === 2000) {
			job.value = res.data;
			ElMessage.success('已提交，正在后台生成');
			poll();
			loadHistory();
		} else {
			ElMessage.error(res.msg || '提交失败');
		}
	} catch (e: any) {
		ElMessage.error(e?.message || '提交失败');
	} finally {
		submitting.value = false;
	}
};

const downloadHref = (row: any) => (row?.download_url ? getBaseURL(row.download_url) : '');

onMounted(async () => {
	await loadAccess();
	if (!access.value.allowed) return;
	await Promise.all([loadPortals(), loadProducts()]);
	loadHistory();
});
onUnmounted(() => {
	if (timer) clearInterval(timer);
	if (histTimer) clearInterval(histTimer);
});
</script>

<style scoped lang="scss">
.prop {
	--p-card: #1a1a1c;
	--p-border: #2a2a2a;
	--p-border-2: #333;
	--p-text: #dadada;
	--p-muted: #b1b4b8;
	--p-faint: #8f9297;
	color: var(--p-text);

	.prop-bar {
		display: flex;
		align-items: center;
		gap: 14px;
		flex-wrap: wrap;
		margin-bottom: 14px;
	}
	.prop-title {
		font-size: 18px;
		font-weight: 600;
		color: #eaeaea;
		margin: 0;
	}
	.p-portal {
		width: 260px;
	}
	.muted {
		color: var(--p-faint);
		font-size: 12.5px;
	}
	.muted-card {
		color: var(--p-muted);
		font-size: 13px;
	}
	.denied {
		color: #f56c6c;
		font-size: 14px;
		text-align: center;
		padding: 34px 18px;
	}
	.warn-box {
		display: flex;
		align-items: center;
		gap: 12px;
		color: #e6a23c;
		font-size: 13px;
	}
	.dlg-hint {
		font-size: 12.5px;
		line-height: 1.6;
		color: #8f9297;
		margin-bottom: 10px;
	}
	.dlg-form {
		margin-top: 16px;
		padding-top: 14px;
		border-top: 1px solid var(--p-border);
	}
	.dlg-actions {
		display: flex;
		justify-content: flex-end;
		gap: 10px;
	}
	.dlg-search {
		display: flex;
		gap: 8px;
		margin-bottom: 10px;
	}
	.card {
		background: var(--p-card);
		border: 1px solid var(--p-border);
		border-radius: 12px;
		padding: 16px 18px;
		margin-bottom: 14px;
	}
	.catalog {
		padding-bottom: 14px;
	}
	.prod-grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
		gap: 10px 18px;
		margin-top: 12px;
	}
	.prod {
		border: 1px solid var(--p-border-2);
		border-radius: 8px;
		padding: 10px 12px;
		background: #161618;
		cursor: pointer;
		transition: border-color 0.2s, background 0.2s;
	}
	.prod:hover {
		border-color: #409eff;
		background: #171a1e;
	}
	.prod-name {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		font-size: 13px;
		color: #eaeaea;
		font-weight: 500;
		margin-bottom: 5px;
	}
	.example-hint {
		flex-shrink: 0;
		font-size: 11px;
		font-weight: 400;
		color: #7db6ff;
	}
	.prod-variant {
		display: flex;
		gap: 8px;
		font-size: 12px;
		color: var(--p-muted);
		line-height: 1.7;
	}
	.prod-variant .tier {
		color: #7db6ff;
	}
	.prompt-wrap {
		position: relative;
		:deep(.el-textarea__inner) {
			padding-right: 36px;
		}
	}
	.copy-ico {
		position: absolute;
		top: 8px;
		right: 10px;
		font-size: 16px;
		color: var(--p-faint);
		cursor: pointer;
		transition: color 0.2s;
		z-index: 2;
	}
	.copy-ico:hover {
		color: #409eff;
	}
	.actions {
		display: flex;
		align-items: center;
		justify-content: space-between;
		margin-top: 12px;
	}
	.chk {
		display: flex;
		align-items: center;
		gap: 6px;
		font-size: 12.5px;
		color: var(--p-muted);
		cursor: pointer;
	}
	.row-between {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 12px;
	}
	.err {
		color: #f56c6c;
		font-size: 13px;
		margin: 8px 0 0;
	}
	.cur-step {
		margin: 8px 0 0;
		font-size: 12.5px;
		color: #7db6ff;
	}
	.prog {
		display: flex;
		flex-direction: column;
		gap: 2px;
		min-width: 0;
	}
	.prog-meta {
		font-size: 12px;
		color: var(--p-faint);
	}
	.prog-step {
		font-size: 12px;
		color: var(--p-muted);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.logs {
		margin: 10px 0 0;
		max-height: 320px;
		overflow: auto;
		background: #141414;
		border: 1px solid var(--p-border);
		border-radius: 8px;
		padding: 10px 12px;
		font-size: 12px;
		line-height: 1.6;
		color: var(--p-muted);
		white-space: pre-wrap;
	}
	.hist {
		margin-top: 10px;
		background: transparent;
	}
}
</style>
