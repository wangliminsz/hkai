import { request } from '/@/utils/service';

export function getDocAiAccess() {
	return request({ url: '/api/docai/access/', method: 'get' });
}
export function analyzeDoc(files: File | File[], email: string, prompt = '') {
	const form = new FormData();
	for (const file of Array.isArray(files) ? files : [files]) form.append('file', file);
	form.append('email', email);
	form.append('prompt', prompt);
	return request({
		url: '/api/docai/analyze/',
		method: 'post',
		data: form,
		headers: { 'Content-Type': 'multipart/form-data' },
		timeout: 120000,
	});
}
export function analyzeDocText(text: string, email: string, prompt = '') {
	return request({
		url: '/api/docai/analyze/',
		method: 'post',
		data: { text, email, prompt },
		timeout: 120000,
	});
}
export function getDocAiPrompts() {
	return request({ url: '/api/docai/prompts/', method: 'get' });
}
export function saveDocAiPrompt(prompt: string) {
	return request({ url: '/api/docai/prompts/', method: 'put', data: { prompt } });
}
export function listDocAiJobs() {
	return request({ url: '/api/docai/jobs/', method: 'get' });
}
export function getDocAiJob(id: number) {
	return request({ url: `/api/docai/jobs/${id}/`, method: 'get' });
}
