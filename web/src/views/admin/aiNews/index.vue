<template>
	<div class="news-bc">
		<div class="page-bar">
			<h2 class="page-title">AI 资讯推送</h2>
			<div class="bar-right">
				<el-select v-model="edition" style="width: 120px" size="default">
					<el-option value="morning" label="早报" />
					<el-option value="afternoon" label="晚报" />
					<el-option value="manual" label="手动" />
				</el-select>
				<el-button :loading="previewing" @click="genPreview">生成预览</el-button>
				<el-button type="primary" :loading="broadcasting" @click="broadcastNow">
					<el-icon style="margin-right:4px"><ele-Promotion /></el-icon>立即推送
				</el-button>
				<el-button :loading="loading" @click="loadHistory">
					<el-icon style="margin-right:4px"><ele-Refresh /></el-icon>刷新
				</el-button>
			</div>
		</div>

		<div class="hint">
			点击「生成预览」会抓取启用的 <b>AI 资讯源</b>（默认使用 CloudFlare-AI-Insight-Daily 公开 RSS）并生成 AI 简报；
			「立即推送」会以飞书卡片发送到<b>所有开启「接收 AI 资讯」的渠道飞书群</b>，卡片含「📄 阅读文字版」「📋 阅读详细版」两个按钮。
			每天 10:00 / 18:00 自动推送（cron）。AI 资讯与金融资讯独立生成、独立推送、独立历史。
		</div>

		<section class="card">
			<div class="row-between">
				<div>
					<strong>{{ preview.title || '今日 AI 资讯' }}</strong>
					<span class="muted" v-if="preview.sources"> · {{ preview.sources.join(' / ') }} · {{ preview.item_count }} 条</span>
				</div>
				<el-tag v-if="preview.date" size="small" effect="dark" type="info">{{ preview.date }}</el-tag>
			</div>
			<div v-if="preview.summary_error" class="warn">
				摘要 LLM 失败，已使用源日报兜底：{{ preview.summary_error }}
			</div>
			<pre class="content">{{ preview.summary || '点击右上角「生成预览」查看今日 AI 简报（会调用 AI，约 10-40 秒）' }}</pre>
		</section>

		<section class="card">
			<div class="row-between">
				<strong>推送历史</strong>
				<span class="muted">最近 50 条</span>
			</div>
			<el-table :data="list" size="small" class="hist">
				<el-table-column prop="id" label="#" width="70" />
				<el-table-column label="状态" width="100">
					<template #default="{ row }">
						<el-tag :type="tagType(row.status)" size="small" effect="dark">{{ row.status_label }}</el-tag>
					</template>
				</el-table-column>
				<el-table-column prop="edition" label="版次" width="110" />
				<el-table-column prop="title" label="标题" min-width="240" show-overflow-tooltip />
				<el-table-column label="群(成功/总)" width="120" align="center">
					<template #default="{ row }">{{ row.ok_count }}/{{ row.total_groups }}<span v-if="row.fail_count" class="err"> ({{ row.fail_count }} 失败)</span></template>
				</el-table-column>
				<el-table-column prop="created_at" label="时间" width="180" />
				<el-table-column label="操作" width="90" align="center">
					<template #default="{ row }">
						<el-button size="small" @click="viewDetail(row)">查看</el-button>
					</template>
				</el-table-column>
			</el-table>
		</section>

		<el-dialog v-model="detailVisible" :title="detail ? `AI 资讯推送 #${detail.id}` : '推送详情'" width="720px" destroy-on-close>
			<div v-if="detail">
				<div class="muted" style="margin-bottom:8px">
					状态：{{ detail.status_label }} · 成功 {{ detail.ok_count }}/{{ detail.total_groups }}
				</div>
				<div class="sub">标题</div>
				<div>{{ detail.title || '-' }}</div>
				<div class="sub">简报内容</div>
				<pre class="content">{{ detail.content || '（无）' }}</pre>
				<div v-if="detail.logs" class="sub">失败日志</div>
				<pre v-if="detail.logs" class="content err-log">{{ detail.logs }}</pre>
			</div>
		</el-dialog>
	</div>
</template>

<script setup lang="ts" name="adminAiNews">
import { ref, onMounted, onUnmounted } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { previewAiNews, listAiNewsBroadcasts, createAiNewsBroadcast, getAiNewsBroadcast } from '../news/api';

const preview = ref<any>({});
const list = ref<any[]>([]);
const loading = ref(false);
const previewing = ref(false);
const broadcasting = ref(false);
const edition = ref('morning');
const detailVisible = ref(false);
const detail = ref<any>(null);
let timer: any = null;

const tagType = (s: string) => ({ succeeded: 'success', running: 'primary', queued: 'info', failed: 'danger' } as any)[s] || 'info';

const loadHistory = async () => {
	loading.value = true;
	try {
		const res: any = await listAiNewsBroadcasts();
		if (res.code === 2000) list.value = res.data || [];
	} catch (e: any) {
		ElMessage.error(e?.message || '加载失败');
	} finally {
		loading.value = false;
	}
};

const genPreview = async () => {
	previewing.value = true;
	try {
		const res: any = await previewAiNews();
		if (res.code === 2000) {
			preview.value = res.data;
			ElMessage.success('预览已生成');
		} else ElMessage.error(res.msg || '生成失败');
	} catch (e: any) {
		ElMessage.error(e?.message || '生成失败');
	} finally {
		previewing.value = false;
	}
};

const poll = (id: number) => {
	clearInterval(timer);
	let n = 0;
	timer = setInterval(async () => {
		n++;
		try {
			const res: any = await getAiNewsBroadcast(id);
			if (res.code === 2000) {
				const idx = list.value.findIndex((x) => x.id === id);
				if (idx >= 0) list.value[idx] = res.data;
				if (res.data.status === 'succeeded' || res.data.status === 'failed' || n > 120) {
					clearInterval(timer);
					timer = null;
					broadcasting.value = false;
					loadHistory();
					if (res.data.status === 'succeeded') ElMessage.success(`推送完成：成功 ${res.data.ok_count}/${res.data.total_groups}`);
					else ElMessage.error('推送失败，查看历史详情');
				}
			}
		} catch {
			/* ignore */
		}
	}, 2500);
};

const broadcastNow = async () => {
	try {
		await ElMessageBox.confirm('确认立即生成 AI 资讯并推送到所有开启 AI 资讯的飞书群？', '立即推送', { type: 'warning' });
	} catch {
		return;
	}
	broadcasting.value = true;
	try {
		const res: any = await createAiNewsBroadcast({ edition: edition.value });
		if (res.code === 2000) {
			ElMessage.success('已提交，正在生成并推送');
			await loadHistory();
			poll(res.data.id);
		} else {
			broadcasting.value = false;
			ElMessage.error(res.msg || '提交失败');
		}
	} catch (e: any) {
		broadcasting.value = false;
		ElMessage.error(e?.message || '提交失败');
	}
};

const viewDetail = async (row: any) => {
	const res: any = await getAiNewsBroadcast(row.id);
	if (res.code === 2000) {
		detail.value = res.data;
		detailVisible.value = true;
	}
};

onMounted(loadHistory);
onUnmounted(() => {
	if (timer) clearInterval(timer);
});
</script>

<style scoped lang="scss">
.news-bc {
	.page-bar { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; }
	.page-title { font-size: 18px; font-weight: 600; color: var(--cn-text-strong, #eaeaea); margin: 0; }
	.bar-right { display: flex; gap: 10px; margin-left: auto; align-items: center; }
	.muted { color: var(--cn-muted, #b1b4b8); font-size: 12.5px; }
	.err { color: #f56c6c; }
	.hint {
		font-size: 12.5px; line-height: 1.7; color: var(--cn-muted, #b1b4b8);
		background: var(--cn-card, #1a1a1c); border: 1px solid var(--cn-border, #2a2a2a);
		border-radius: 10px; padding: 10px 14px; margin-bottom: 14px;
	}
	.card {
		background: var(--cn-card, #1a1a1c); border: 1px solid var(--cn-border, #2a2a2a);
		border-radius: 12px; padding: 16px 18px; margin-bottom: 14px;
	}
	.row-between { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
	.content {
		margin: 12px 0 0; max-height: 380px; overflow: auto; background: #141414;
		border: 1px solid var(--cn-border, #2a2a2a); border-radius: 8px; padding: 10px 12px;
		font-size: 12px; line-height: 1.6; color: var(--cn-muted, #b1b4b8); white-space: pre-wrap;
	}
	.sub { margin-top: 12px; font-size: 13px; font-weight: 600; color: var(--cn-text-strong, #eaeaea); }
	.warn {
		margin-top: 10px; font-size: 12.5px; line-height: 1.6; color: #e6a23c;
		background: rgba(230, 162, 60, 0.1); border: 1px solid rgba(230, 162, 60, 0.3);
		border-radius: 8px; padding: 8px 12px;
	}
	.err-log { color: #f56c6c; }
	.hist { margin-top: 10px; background: transparent; }
}
</style>
