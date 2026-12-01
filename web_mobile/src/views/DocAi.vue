<template>
  <div class="page--with-nav docai">
    <AppNav title="AI 文件分析" back-to="/home" />

    <div v-if="checked && !allowed" class="card" style="margin-top: 12px; text-align: center; padding: 30px 18px">
      <van-icon name="warning-o" size="32" color="#f0a83b" />
      <h3 style="margin: 12px 0 6px; color: var(--app-text-strong)">暂无 AI 文件分析权限</h3>
      <p class="muted small" style="margin: 0">请联系超级管理员为你开通此功能。</p>
    </div>

    <template v-else>
      <div class="hint" style="margin-top: 12px">
        上传 <b>PDF</b>、<b>图片</b>（单文件≤30MB），或直接<b>粘贴文本</b>；图片最多可一次选 <b>9 张</b>（总大小≤100MB），按选择顺序逐张识别后合并分析。系统会把 HTML 报告发送到填写的邮箱，通常需要 1–3 分钟。
      </div>

      <section class="card">
        <div class="mode-switch">
          <button type="button" :class="{ active: inputMode === 'file' }" @click="inputMode = 'file'">上传文件</button>
          <button type="button" :class="{ active: inputMode === 'text' }" @click="inputMode = 'text'">粘贴文本</button>
        </div>

        <template v-if="inputMode === 'file'">
          <input ref="fileInput" type="file" accept=".pdf,image/*" multiple hidden @change="onFile" />
          <button type="button" class="upload-box" @click="fileInput?.click()">
            <van-icon :name="files.length ? 'records' : 'plus'" size="26" />
            <span class="upload-title">{{ files.length ? `已选择 ${files.length} 个文件` : '选择 PDF / 图片' }}</span>
            <span class="upload-sub">{{ files.length ? '点击继续添加（图片最多 9 张）' : '支持 PDF、PNG、JPEG、GIF、WebP、BMP' }}</span>
          </button>
          <ul v-if="files.length" class="file-list">
            <li v-for="(f, i) in files" :key="`${i}-${f.name}`" class="file-item">
              <span class="file-name">{{ f.name }}</span>
              <button type="button" class="file-remove" @click="removeFile(i)">移除</button>
            </li>
          </ul>
        </template>
        <van-field
          v-else
          v-model="textInput"
          type="textarea"
          rows="8"
          autosize
          maxlength="60000"
          show-word-limit
          placeholder="粘贴或输入要分析的文本，例如产品资料、新闻、研报摘要…"
          class="soft-field text-input"
        />

        <div class="form-field">
          <label>收件邮箱</label>
          <van-field v-model="email" placeholder="name@example.com（多个用逗号分隔）" type="text" class="soft-field" />
        </div>

        <van-collapse v-model="openPrompt" class="prompt-collapse">
          <van-collapse-item title="分析 Prompt（可自定义）" name="prompt">
            <textarea v-model="prompt" rows="7" spellcheck="false" placeholder="留空则使用后台默认 Prompt"></textarea>
            <div class="prompt-actions">
              <button type="button" class="link-btn" :disabled="!defaultPrompt" @click="restorePrompt">恢复默认</button>
              <span class="faint small">留空时使用后台默认 Prompt</span>
            </div>
          </van-collapse-item>
        </van-collapse>

        <van-button
          block
          round
          type="primary"
          size="large"
          class="submit-btn"
          :loading="submitting"
          :disabled="!email || (inputMode === 'file' ? !files.length : !textInput.trim())"
          @click="submit"
        >
          开始分析
        </van-button>
      </section>

      <section v-if="current" class="card">
        <div class="row-between">
          <div class="row" style="gap: 8px">
            <span class="job-id">#{{ current.id }}</span>
            <StatusBadge :status="current.status" />
          </div>
          <span class="faint small">{{ current.filename }}</span>
        </div>
        <div class="step">
          <span v-if="current.status === 'queued' || current.status === 'running'" class="spinner"></span>
          <span>{{
            current.status === 'queued'
              ? '排队中…'
              : current.status === 'running'
              ? current.step || '分析中…'
              : current.status === 'succeeded'
              ? '已完成，报告已发送到邮箱'
              : '失败'
          }}</span>
        </div>
        <p v-if="current.error" class="err-text" style="margin-top: 8px">{{ current.error }}</p>
        <div v-if="current.status === 'succeeded'" class="step-actions">
          <van-button size="small" type="primary" plain @click="openReport(current)">查看报告</van-button>
          <van-button size="small" plain @click="downloadPdf(current)">下载 PDF</van-button>
          <span class="faint small">已发送至 {{ current.email }}</span>
        </div>
      </section>

      <section class="card">
        <div class="card-title">
          <span>分析历史</span>
          <button type="button" class="link-btn" :disabled="loading" @click="loadHistory">刷新</button>
        </div>
        <div v-if="!history.length" class="empty-box">暂无分析记录</div>
        <div v-else class="hist-list">
          <div v-for="row in history" :key="row.id" class="hist-item">
            <div class="hist-main">
              <div class="hist-title">
                <span class="job-id">#{{ row.id }}</span>
                <span class="kind">{{ kindLabel(row.kind) }}</span>
                <StatusBadge :status="row.status" />
              </div>
              <div class="hist-file">{{ row.filename }}</div>
              <div class="faint small">{{ row.created_at }} · {{ row.email }}</div>
            </div>
            <div class="hist-actions">
              <van-button
                size="mini"
                plain
                type="primary"
                :disabled="row.status !== 'succeeded'"
                @click="openReport(row)"
              >
                报告
              </van-button>
              <van-button
                size="mini"
                plain
                :disabled="row.status !== 'succeeded'"
                @click="downloadPdf(row)"
              >
                PDF
              </van-button>
            </div>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue';
import { showToast } from 'vant';
import AppNav from '@/components/AppNav.vue';
import StatusBadge from '@/components/StatusBadge.vue';
import { useAuthStore } from '@/stores/auth';
import {
  analyzeDoc,
  analyzeDocText,
  getDocAiAccess,
  getDocAiJob,
  getDocAiPrompts,
  listDocAiJobs,
  reportPdfUrl,
  reportUrl,
} from '@/api/docai';

const auth = useAuthStore();

const checked = ref(false);
const allowed = ref(false);
const fileInput = ref<HTMLInputElement | null>(null);
const files = ref<File[]>([]);
const inputMode = ref<'file' | 'text'>('file');

const MAX_IMAGES = 9;
const MAX_FILE_BYTES = 30 * 1024 * 1024;
const MAX_TOTAL_BYTES = 100 * 1024 * 1024;
const textInput = ref('');
const email = ref('');
const prompt = ref('');
const defaultPrompt = ref('');
const openPrompt = ref<string[]>([]);
const submitting = ref(false);
const loading = ref(false);
const history = ref<any[]>([]);
const current = ref<any>(null);
let timer: any = null;

function onFile(e: Event) {
  const input = e.target as HTMLInputElement;
  const picked = Array.from(input.files || []);
  input.value = '';
  if (!picked.length) return;
  files.value = [...files.value, ...picked];
}

function removeFile(i: number) {
  files.value.splice(i, 1);
}

const isPdf = (f: File) => /\.pdf$/i.test(f.name) || f.type === 'application/pdf';

function validateFiles(): string {
  if (!files.value.length) return '请选择文件';
  if (files.value.some((f) => f.size > MAX_FILE_BYTES)) return '单个文件不能超过 30MB';
  if (files.value.reduce((s, f) => s + f.size, 0) > MAX_TOTAL_BYTES) return '文件总大小不能超过 100MB';
  const pdfCount = files.value.filter(isPdf).length;
  if (files.value.length > 1 && pdfCount > 0) return '暂不支持 PDF 与图片混传，或多份 PDF 一起上传';
  if (files.value.length > MAX_IMAGES) return `图片最多 ${MAX_IMAGES} 张`;
  return '';
}

async function loadHistory() {
  loading.value = true;
  try {
    const res = await listDocAiJobs();
    history.value = res?.data || [];
  } catch (e: any) {
    showToast(e?.message || '加载失败');
  } finally {
    loading.value = false;
  }
}

async function loadPrompts() {
  try {
    const res = await getDocAiPrompts();
    defaultPrompt.value = res?.data?.prompt || '';
    prompt.value = defaultPrompt.value;
  } catch {
    defaultPrompt.value = '';
  }
}

function restorePrompt() {
  if (!defaultPrompt.value) return;
  prompt.value = defaultPrompt.value;
  showToast('已恢复默认 Prompt');
}

function poll(id: number) {
  if (timer) clearInterval(timer);
  timer = setInterval(async () => {
    try {
      const res = await getDocAiJob(id);
      current.value = res?.data || current.value;
      if (current.value?.status === 'succeeded' || current.value?.status === 'failed') {
        clearInterval(timer);
        timer = null;
        submitting.value = false;
        loadHistory();
        if (current.value.status === 'succeeded') showToast({ type: 'success', message: '分析完成，报告已发送到邮箱' });
        else showToast('分析失败，请查看错误信息');
      }
    } catch {
      /* keep polling */
    }
  }, 2500);
}

function kindLabel(k: string) {
  return ({ pdf: 'PDF', image: '图片', text: '文本' } as any)[k] || k;
}

function textPreview() {
  const line = textInput.value.split(/\r?\n/).map((s) => s.trim()).find(Boolean) || '文本输入';
  return `文本：${line.slice(0, 40)}`;
}

async function submit() {
  if (!email.value.trim()) return showToast('请填写收件邮箱');
  const isText = inputMode.value === 'text';
  if (isText && !textInput.value.trim()) return showToast('请输入要分析的文本');
  if (!isText) {
    const err = validateFiles();
    if (err) return showToast(err);
  }
  submitting.value = true;
  try {
    const res = isText
      ? await analyzeDocText(textInput.value, email.value.trim(), prompt.value)
      : await analyzeDoc(files.value, email.value.trim(), prompt.value);
    const data = res?.data || {};
    current.value = {
      id: data.id,
      filename: isText
        ? textPreview()
        : files.value.length > 1
        ? `${files.value.length} 张图片`
        : files.value[0].name,
      status: 'queued',
      step: 'queued',
      email: email.value.trim(),
    };
    showToast({ type: 'success', message: '已提交，正在分析…' });
    poll(data.id);
    loadHistory();
  } catch (e: any) {
    submitting.value = false;
    showToast(e?.message || '提交失败');
  }
}

function openReport(row: any) {
  window.open(reportUrl(row.id), '_blank');
}

function downloadPdf(row: any) {
  window.open(reportPdfUrl(row.id), '_blank');
}

onMounted(async () => {
  email.value = auth.user?.email || '';
  try {
    const res = await getDocAiAccess();
    allowed.value = !!res?.data?.allowed;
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

<style scoped>
.docai {
  padding-bottom: calc(30px + var(--app-safe-bottom));
}
.mode-switch {
  display: flex;
  gap: 8px;
  margin-bottom: 14px;
}
.mode-switch button {
  flex: 1;
  padding: 8px 0;
  border-radius: 10px;
  border: 1px solid var(--app-border-strong);
  background: var(--app-card-2);
  color: var(--app-muted);
  font-size: 13px;
  cursor: pointer;
}
.mode-switch button.active {
  background: var(--app-primary);
  border-color: var(--app-primary);
  color: #fff;
  font-weight: 600;
}
.text-input {
  margin-bottom: 16px;
}
.upload-box {
  width: 100%;
  border: 1.5px dashed var(--app-border-strong);
  border-radius: 16px;
  background: var(--app-bg-soft);
  color: var(--app-muted);
  padding: 22px 16px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  margin-bottom: 16px;
}
.upload-title {
  font-size: 14px;
  color: var(--app-text);
  font-weight: 600;
  word-break: break-all;
}
.upload-sub {
  font-size: 11.5px;
  color: var(--app-faint);
  text-align: center;
}
.file-list {
  list-style: none;
  margin: 0 0 16px;
  padding: 0;
  border: 1px solid var(--app-border);
  border-radius: 12px;
  overflow: hidden;
}
.file-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 9px 12px;
  border-bottom: 1px solid var(--app-border);
  background: var(--app-card-2);
}
.file-item:last-child {
  border-bottom: none;
}
.file-name {
  min-width: 0;
  font-size: 12.5px;
  color: var(--app-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.file-remove {
  flex-shrink: 0;
  background: none;
  border: none;
  color: var(--app-primary);
  font-size: 12px;
  cursor: pointer;
  padding: 0;
}
.form-field {
  margin-bottom: 14px;
}
.form-field label {
  display: block;
  margin: 0 0 8px 4px;
  font-size: 12px;
  color: var(--app-muted);
}
.soft-field {
  background: var(--app-card-2);
  border: 1px solid var(--app-border-strong);
  border-radius: 12px;
  padding: 10px 12px;
}
.prompt-collapse {
  margin-bottom: 14px;
  border: 1px solid var(--app-border);
  border-radius: 12px;
  overflow: hidden;
}
.prompt-collapse :deep(.van-collapse-item__title),
.prompt-collapse :deep(.van-collapse-item__content) {
  background: var(--app-card-2);
  color: var(--app-text);
}
.prompt-collapse textarea {
  width: 100%;
  resize: vertical;
  border-radius: 10px;
  border: 1px solid var(--app-border);
  background: var(--app-bg-soft);
  color: var(--app-text);
  font: inherit;
  font-size: 12.5px;
  line-height: 1.6;
  padding: 9px 10px;
  outline: none;
}
.prompt-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 10px;
}
.link-btn {
  background: none;
  border: none;
  color: var(--app-primary);
  font-size: 12.5px;
  cursor: pointer;
  padding: 0;
}
.link-btn:disabled {
  opacity: 0.4;
}
.submit-btn {
  height: 48px;
}
.job-id {
  font-size: 12px;
  color: var(--app-faint);
}
.step {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
  font-size: 13px;
  color: var(--app-text);
}
.step-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
  flex-wrap: wrap;
}
.spinner {
  width: 13px;
  height: 13px;
  border-radius: 50%;
  border: 2px solid rgba(120, 170, 255, 0.25);
  border-top-color: #6fb4ff;
  animation: spin 0.8s linear infinite;
  display: inline-block;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}
.hist-list {
  display: flex;
  flex-direction: column;
}
.hist-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 11px 2px;
  border-bottom: 1px solid var(--app-border);
}
.hist-item:last-child {
  border-bottom: none;
}
.hist-main {
  min-width: 0;
}
.hist-actions {
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex-shrink: 0;
}
.hist-title {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
}
.kind {
  font-size: 10.5px;
  padding: 2px 7px;
  border-radius: 999px;
  border: 1px solid var(--app-border-strong);
  color: var(--app-muted);
}
.hist-file {
  margin-top: 4px;
  font-size: 12.5px;
  color: var(--app-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 220px;
}
</style>
