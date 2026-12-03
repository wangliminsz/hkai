<template>
	<div class="docai-page">
		<div class="page-bar">
			<h2 class="page-title">AI 文件分析</h2>
			<div class="bar-right">
				<el-button :loading="loading" @click="loadHistory">
					<el-icon style="margin-right:4px"><ele-Refresh /></el-icon>刷新
				</el-button>
			</div>
		</div>

		<el-alert v-if="!allowed && checked" type="warning" :closable="false" show-icon
			title="你当前没有 AI 文件分析权限，请联系超级管理员开通。" />

		<template v-else>
			<div class="hint">
				上传 <b>PDF</b>、<b>图片</b>（PNG/JPEG/GIF/WebP/BMP，单文件≤30MB），或直接<b>粘贴文本</b>；
				图片最多可一次选 <b>9 张</b>（总大小≤100MB），按选择顺序逐张识别后合并分析；
				系统会用 QVeris AI 分析内容，并把 HTML 报告发送到下面填写的邮箱。分析通常需要 1–3 分钟。
			</div>

			<section class="card">
				<el-radio-group v-model="inputMode" class="mode-switch">
					<el-radio-button value="file">上传文件</el-radio-button>
					<el-radio-button value="text">粘贴文本</el-radio-button>
				</el-radio-group>

				<el-upload v-if="inputMode === 'file'" drag multiple :auto-upload="false" :on-change="onFileChange"
					:on-remove="onFileRemove" :file-list="fileList" accept=".pdf,image/*" class="uploader">
					<el-icon class="up-ico"><ele-UploadFilled /></el-icon>
					<div class="up-text">将 PDF / 图片拖到此处，或 <em>点击选择</em>（图片可多选，最多 9 张）</div>
				</el-upload>
				<el-input v-else v-model="textInput" type="textarea" :rows="10" resize="vertical"
					maxlength="60000" show-word-limit class="text-input"
					placeholder="粘贴或输入要分析的文本，例如产品资料、新闻、研报摘要…" />

				<div class="form-row">
					<span class="lbl">收件邮箱</span>
					<el-input v-model="email" placeholder="name@example.com（多个用逗号分隔）" style="max-width: 520px" />
					<el-button type="primary" :loading="submitting"
						:disabled="!email || (inputMode === 'file' ? !files.length : !textInput.trim())" @click="submit">
						<el-icon style="margin-right:4px"><ele-MagicStick /></el-icon>开始分析
					</el-button>
				</div>

				<details class="prompts">
					<summary>分析 Prompt 设置 <span class="hint-inline">PDF / 图片 / 文本共用，可自定义并保存到你的账号</span></summary>
					<div class="prompt-row">
						<label>分析 Prompt（通用）</label>
						<el-input v-model="prompt" type="textarea" :rows="8" resize="vertical" spellcheck="false" />
					</div>
					<div class="prompt-actions">
						<el-button size="small" type="primary" :loading="savingPrompt"
							:disabled="savingPrompt || restoringPrompt || !promptDirty" @click="savePrompt">保存</el-button>
						<el-button size="small" :loading="restoringPrompt"
							:disabled="savingPrompt || restoringPrompt || !defaultPrompt || (!userPrompt && !promptDirty)"
							@click="restorePrompt">恢复默认</el-button>
						<span class="muted">{{ promptStatus }}</span>
					</div>
				</details>
			</section>

			<section v-if="current" class="card">
				<div class="row-between">
					<strong>当前任务 #{{ current.id }} · {{ current.filename }}</strong>
					<el-tag :type="statusType(current.status)" size="small" effect="dark">{{ statusLabel(current.status) }}</el-tag>
				</div>
				<div class="step">
					<el-icon v-if="current.status === 'queued' || current.status === 'running'" class="is-loading"><ele-Loading /></el-icon>
					{{ current.status === 'queued' ? '排队中…' : current.status === 'running' ? current.step : current.status === 'succeeded' ? '已完成，报告已发送到邮箱' : '失败' }}
				</div>
				<div v-if="current.error" class="err">{{ current.error }}</div>
				<div v-if="current.status === 'succeeded'" class="actions">
					<el-button size="small" type="primary" @click="openReport(current)">查看报告</el-button>
					<el-button size="small" @click="downloadPdf(current)">下载 PDF</el-button>
					<span class="muted">已发送至 {{ current.email }}</span>
				</div>
			</section>

			<section class="card">
				<div class="row-between">
					<strong>分析历史</strong>
					<span class="muted">最近 50 条</span>
				</div>
				<el-table :data="history" size="small" v-loading="loading">
					<el-table-column prop="id" label="#" width="70" />
					<el-table-column label="类型" width="80">
						<template #default="{ row }">
							<el-tooltip :content="row.kind === 'text' ? '下载文本' : '下载原始文件'" placement="top">
								<el-tag size="small" effect="plain" class="file-tag" @click="downloadOriginal(row)">{{ kindLabel(row.kind) }}</el-tag>
							</el-tooltip>
						</template>
					</el-table-column>
					<el-table-column label="文件" min-width="220" show-overflow-tooltip>
						<template #default="{ row }">
							<a class="file-link" @click="downloadOriginal(row)">{{ row.filename }}</a>
						</template>
					</el-table-column>
					<el-table-column prop="email" label="收件邮箱" min-width="200" show-overflow-tooltip />
					<el-table-column label="状态" width="100">
						<template #default="{ row }">
							<el-tag :type="statusType(row.status)" size="small" effect="dark">{{ statusLabel(row.status) }}</el-tag>
						</template>
					</el-table-column>
					<el-table-column prop="created_at" label="时间" width="170" />
					<el-table-column label="操作" width="190" align="center">
						<template #default="{ row }">
							<el-button size="small" :disabled="row.status !== 'succeeded'" @click="openReport(row)">查看报告</el-button>
							<el-button size="small" :disabled="row.status !== 'succeeded'" @click="downloadPdf(row)">下载 PDF</el-button>
						</template>
					</el-table-column>
				</el-table>
			</section>
		</template>
	</div>
</template>

<script setup lang="ts" name="docai">
import { ref, computed, onMounted, onUnmounted } from 'vue';
import { ElMessage } from 'element-plus';
import { storeToRefs } from 'pinia';
import { useUserInfo } from '/@/stores/userInfo';
import { Session } from '/@/utils/storage';
import { getBaseURL } from '/@/utils/baseUrl';
import { getDocAiAccess, getDocAiPrompts, saveDocAiPrompt, analyzeDoc, analyzeDocText, listDocAiJobs, getDocAiJob } from './api';

const { userInfos } = storeToRefs(useUserInfo());
const allowed = ref(true);
const checked = ref(false);
const email = ref(userInfos.value.email || '');
const fileList = ref<any[]>([]);
const files = ref<File[]>([]);
const inputMode = ref<'file' | 'text'>('file');
const textInput = ref('');
const submitting = ref(false);
const loading = ref(false);
const history = ref<any[]>([]);
const current = ref<any>(null);
const prompt = ref('');
const defaultPrompt = ref('');
const userPrompt = ref('');
const savingPrompt = ref(false);
const restoringPrompt = ref(false);
let timer: any = null;

const savedPrompt = computed(() => userPrompt.value || defaultPrompt.value);
const promptDirty = computed(() => (prompt.value || '') !== savedPrompt.value);
const promptStatus = computed(() => {
	if (savingPrompt.value) return '保存中…';
	if (restoringPrompt.value) return '恢复中…';
	if (promptDirty.value) return '有未保存的修改';
	if (userPrompt.value) return '已保存为你的自定义 Prompt';
	return '当前使用后台默认 Prompt';
});

const statusLabel = (s: string) => ({ queued: '排队中', running: '分析中', succeeded: '已完成', failed: '失败' } as any)[s] || s;
const statusType = (s: string) => ({ queued: 'info', running: 'primary', succeeded: 'success', failed: 'danger' } as any)[s] || 'info';
const kindLabel = (k: string) => ({ pdf: 'PDF', image: '图片', text: '文本' } as any)[k] || k;

const MAX_IMAGES = 9;
const MAX_FILE_BYTES = 30 * 1024 * 1024;
const MAX_TOTAL_BYTES = 100 * 1024 * 1024;

const syncFiles = (list: any[]) => {
	fileList.value = list || [];
	files.value = fileList.value.map((f) => f.raw as File).filter(Boolean);
};
const onFileChange = (_f: any, list: any[]) => syncFiles(list);
const onFileRemove = (_f: any, list: any[]) => syncFiles(list);

const isPdf = (f: File) => /\.pdf$/i.test(f.name) || f.type === 'application/pdf';

const validateFiles = (): string => {
	if (!files.value.length) return '请选择文件';
	if (files.value.some((f) => f.size > MAX_FILE_BYTES)) return '单个文件不能超过 30MB';
	if (files.value.reduce((s, f) => s + f.size, 0) > MAX_TOTAL_BYTES) return '文件总大小不能超过 100MB';
	const pdfCount = files.value.filter(isPdf).length;
	if (files.value.length > 1 && pdfCount > 0) return '暂不支持 PDF 与图片混传，或多份 PDF 一起上传';
	if (files.value.length > MAX_IMAGES) return `图片最多 ${MAX_IMAGES} 张`;
	return '';
};

const loadHistory = async () => {
	loading.value = true;
	try {
		const res: any = await listDocAiJobs();
		if (res.code === 2000) history.value = res.data || [];
	} catch (e: any) {
		ElMessage.error(e?.message || '加载失败');
	} finally {
		loading.value = false;
	}
};

const loadPrompts = async () => {
	try {
		const res: any = await getDocAiPrompts();
		if (res.code === 2000) {
			defaultPrompt.value = res.data?.default_prompt ?? res.data?.prompt ?? '';
			userPrompt.value = res.data?.user_prompt ?? '';
			prompt.value = userPrompt.value || defaultPrompt.value;
		}
	} catch {
		defaultPrompt.value = '';
		userPrompt.value = '';
	}
};

const savePrompt = async () => {
	if (!promptDirty.value || savingPrompt.value) return;
	savingPrompt.value = true;
	try {
		const res: any = await saveDocAiPrompt(prompt.value);
		if (res.code === 2000) {
			defaultPrompt.value = res.data?.default_prompt ?? defaultPrompt.value;
			userPrompt.value = res.data?.user_prompt ?? '';
			prompt.value = userPrompt.value || defaultPrompt.value;
			ElMessage.success('已保存，下次进入将默认使用你的 Prompt');
		} else {
			ElMessage.error(res.msg || '保存失败');
		}
	} catch (e: any) {
		ElMessage.error(e?.message || '保存失败');
	} finally {
		savingPrompt.value = false;
	}
};

const restorePrompt = async () => {
	if (!defaultPrompt.value || restoringPrompt.value) return;
	if (!userPrompt.value) {
		prompt.value = defaultPrompt.value;
		ElMessage.success('已恢复默认 Prompt');
		return;
	}
	restoringPrompt.value = true;
	try {
		const res: any = await saveDocAiPrompt('');
		if (res.code === 2000) {
			defaultPrompt.value = res.data?.default_prompt ?? defaultPrompt.value;
			userPrompt.value = '';
			prompt.value = defaultPrompt.value;
			ElMessage.success('已恢复默认 Prompt');
		} else {
			ElMessage.error(res.msg || '操作失败');
		}
	} catch (e: any) {
		ElMessage.error(e?.message || '操作失败');
	} finally {
		restoringPrompt.value = false;
	}
};

const poll = (id: number) => {
	if (timer) clearInterval(timer);
	timer = setInterval(async () => {
		try {
			const res: any = await getDocAiJob(id);
			if (res.code !== 2000) return;
			current.value = res.data;
			if (res.data.status === 'succeeded' || res.data.status === 'failed') {
				clearInterval(timer);
				timer = null;
				submitting.value = false;
				loadHistory();
				if (res.data.status === 'succeeded') ElMessage.success('分析完成，报告已发送到邮箱');
				else ElMessage.error('分析失败，请查看错误信息');
			}
		} catch {
			/* keep polling */
		}
	}, 2500);
};

const textPreview = () => {
	const line = textInput.value.split(/\r?\n/).map((s) => s.trim()).find(Boolean) || '文本输入';
	return `文本：${line.slice(0, 40)}`;
};

const submit = async () => {
	if (!email.value.trim()) return ElMessage.warning('请填写收件邮箱');
	const isText = inputMode.value === 'text';
	if (isText && !textInput.value.trim()) return ElMessage.warning('请输入要分析的文本');
	if (!isText) {
		const err = validateFiles();
		if (err) return ElMessage.warning(err);
	}
	submitting.value = true;
	try {
		const res: any = isText
			? await analyzeDocText(textInput.value, email.value, prompt.value)
			: await analyzeDoc(files.value, email.value, prompt.value);
		if (res.code === 2000) {
			ElMessage.success('已提交，正在分析…');
			current.value = {
				id: res.data.id,
				filename: isText
					? textPreview()
					: files.value.length > 1
					? `${files.value.length} 张图片`
					: files.value[0].name,
				status: 'queued',
				step: 'queued',
				email: email.value,
			};
			poll(res.data.id);
			loadHistory();
		} else {
			submitting.value = false;
			ElMessage.error(res.msg || '提交失败');
		}
	} catch (e: any) {
		submitting.value = false;
		ElMessage.error(e?.message || '提交失败');
	}
};

const openReport = (row: any) => {
	const token = Session.get('token');
	window.open(getBaseURL(`/api/docai/jobs/${row.id}/report/?token=${encodeURIComponent(token)}`), '_blank');
};

const downloadPdf = (row: any) => {
	const token = Session.get('token');
	window.open(getBaseURL(`/api/docai/jobs/${row.id}/pdf/?token=${encodeURIComponent(token)}`), '_blank');
};

const downloadOriginal = (row: any) => {
	const token = Session.get('token');
	window.open(getBaseURL(`/api/docai/jobs/${row.id}/original/?token=${encodeURIComponent(token)}`), '_blank');
};

onMounted(async () => {
	try {
		const res: any = await getDocAiAccess();
		if (res.code === 2000) allowed.value = !!res.data?.allowed;
	} catch {
		allowed.value = false;
	} finally {
		checked.value = true;
	}
	if (allowed.value) {
		loadPrompts();
		loadHistory();
	}
});

onUnmounted(() => {
	if (timer) clearInterval(timer);
});
</script>

<style scoped lang="scss">
.docai-page {
	.page-bar { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; }
	.page-title { font-size: 18px; font-weight: 600; color: var(--cn-text-strong, #eaeaea); margin: 0; }
	.bar-right { display: flex; gap: 10px; margin-left: auto; }
	.hint {
		font-size: 12.5px; line-height: 1.7; color: var(--cn-muted, #b1b4b8);
		background: var(--cn-card, #1a1a1c); border: 1px solid var(--cn-border, #2a2a2a);
		border-radius: 10px; padding: 10px 14px; margin-bottom: 14px;
		b { color: var(--cn-text, #dadada); }
	}
	.card {
		background: var(--cn-card, #1a1a1c); border: 1px solid var(--cn-border, #2a2a2a);
		border-radius: 12px; padding: 16px; margin-bottom: 14px;
	}
	.row-between { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 10px; }
	.mode-switch { margin-bottom: 14px; }
	.uploader { margin-bottom: 14px; :deep(.el-upload-dragger) { background: var(--cn-card-2, #212121); border-color: var(--cn-border, #2a2a2a); } }
	.text-input { margin-bottom: 14px; }
	.up-ico { font-size: 40px; color: #409eff; margin-bottom: 6px; }
	.up-text { color: var(--cn-muted, #b1b4b8); font-size: 13px; em { color: #409eff; font-style: normal; } }
	.form-row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
	.lbl { color: var(--cn-muted, #b1b4b8); font-size: 13px; }
	.prompts {
		margin-top: 16px; border: 1px solid var(--cn-border, #2a2a2a); border-radius: 8px;
		padding: 10px 14px; background: var(--cn-card-2, #212121);
		summary { cursor: pointer; font-size: 13.5px; font-weight: 600; color: var(--cn-text, #dadada); user-select: none; }
		.hint-inline { font-weight: 400; color: var(--cn-muted, #b1b4b8); margin-left: 6px; }
	}
	.prompt-row {
		margin-top: 14px;
		label { display: block; font-weight: 600; margin-bottom: 6px; font-size: 13px; color: var(--cn-muted, #b1b4b8); }
	}
	.prompt-actions { display: flex; align-items: center; gap: 12px; margin-top: 12px; flex-wrap: wrap; }
	.step { display: flex; align-items: center; gap: 8px; color: var(--cn-text, #dadada); font-size: 13.5px; }
	.err { color: #f56c6c; font-size: 12.5px; margin-top: 8px; white-space: pre-wrap; }
	.actions { display: flex; align-items: center; gap: 12px; margin-top: 12px; }
	.muted { color: var(--cn-muted, #b1b4b8); font-size: 12.5px; }
	.file-tag { cursor: pointer; }
	.file-link { color: inherit; cursor: pointer; text-decoration: none; }
	.file-link:hover { color: var(--el-color-primary); text-decoration: underline; }
}
</style>
