/* 洛谷错题本 —— 前端逻辑（原生 JS，通过 pywebview 调用 Python 接口） */

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
));

const STATUSES = ['WA', 'AC', 'TLE', 'RE', '未AC', '待重做'];
const DIFFICULTIES = ['', '入门', '普及-', '普及', '普及/提高-', '提高+/省选-', '省选/NOI-', 'NOI/NOI+'];
const LANGUAGES = [
  ['cpp', 'C++'], ['c', 'C'], ['python', 'Python'], ['java', 'Java'],
  ['pascal', 'Pascal'], ['javascript', 'JavaScript'], ['text', '纯文本'],
];
const KIND_LABELS = {
  attempt: '做题记录', cause: '错因', solution: '解析补充', question: '提问/答疑', note: '笔记',
};

const state = {
  view: 'list',
  filters: { search: '', status: '', sort: 'updated' },
  problems: [],
  current: null,
  detailId: null,
  stats: null,
  reviewQueue: [],
  reviewPos: 0,
  reviewShown: false,
  ocrTarget: null,
  booted: false,
  staticBound: false,
};

function todayStr() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function api(name, ...args) {
  if (!window.pywebview || !window.pywebview.api || !window.pywebview.api[name]) {
    return Promise.reject(new Error(`接口未就绪：${name}`));
  }
  return window.pywebview.api[name](...args);
}

/* ---------------- Toast ---------------- */
let toastTimer = null;
function toast(message, isError = false) {
  const el = $('#toast');
  el.textContent = message;
  el.classList.toggle('error', !!isError);
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, isError ? 4200 : 2200);
}

/* ---------------- 启动 ---------------- */
window.addEventListener('pywebviewready', boot);
document.addEventListener('DOMContentLoaded', () => {
  bindStatic();
  if (window.pywebview && window.pywebview.api) boot();
});

async function boot() {
  if (state.booted) return;
  state.booted = true;
  bindStatic();
  try {
    const data = await api('bootstrap');
    setDueBadge(data.due_count || 0);
    const css = await api('highlight_css');
    const style = document.createElement('style');
    style.textContent = css;
    document.head.appendChild(style);
  } catch (err) {
    toast(`初始化失败：${err.message || err}`, true);
  }
  await loadList();
  switchView('list');
}

function bindStatic() {
  if (state.staticBound) return;
  state.staticBound = true;
  $$('.nav-item').forEach((btn) => {
    btn.addEventListener('click', () => {
      const view = btn.dataset.view;
      if (view === 'review') loadReview();
      if (view === 'stats') loadStats();
      if (view === 'list') loadList();
      switchView(view);
    });
  });

  $('#new-btn').addEventListener('click', () => openEditor(null));
  $('#search-input').addEventListener('input', debounce(() => {
    state.filters.search = $('#search-input').value;
    loadList();
  }, 220));
  $('#status-filter').addEventListener('change', () => {
    state.filters.status = $('#status-filter').value;
    loadList();
  });
  $('#sort-select').addEventListener('change', () => {
    state.filters.sort = $('#sort-select').value;
    loadList();
  });
  $('#clear-filter').addEventListener('click', () => {
    state.filters = { search: '', status: '', sort: 'updated' };
    $('#search-input').value = '';
    $('#status-filter').value = '';
    $('#sort-select').value = 'updated';
    loadList();
  });
  $('#export-btn').addEventListener('click', async () => {
    try {
      const res = await api('export_markdown');
      toast(`已导出：${res.path}`);
    } catch (err) {
      toast(`导出失败：${err.message || err}`, true);
    }
  });
  $('#export-mobile-btn').addEventListener('click', async () => {
    try {
      const res = await api('export_mobile');
      const mb = (res.size / 1024 / 1024).toFixed(1);
      toast(`已导出 ${res.count} 道题（${mb}MB）：${res.path}`);
    } catch (err) {
      toast(`导出失败：${err.message || err}`, true);
    }
  });
  $('#open-dir-btn').addEventListener('click', () => api('open_data_dir'));
  $('#mobile-btn').addEventListener('click', openMobileModal);
  $('#mobile-close').addEventListener('click', () => { $('#mobile-modal').hidden = true; });
  $('#mobile-copy').addEventListener('click', async () => {
    const url = $('#mobile-url').value;
    try {
      await navigator.clipboard.writeText(url);
    } catch (err) {
      $('#mobile-url').select();
      document.execCommand('copy');
    }
    toast('地址已复制');
  });
  $('#ocr-file-input').addEventListener('change', handleOcrFile);
}

async function openMobileModal() {
  try {
    const res = await api('start_mobile_server');
    $('#mobile-url').value = res.url;
    $('#mobile-modal').hidden = false;
    setTimeout(() => $('#mobile-url').select(), 60);
  } catch (err) {
    toast(`启动失败：${err.message || err}`, true);
  }
}

function debounce(fn, wait) {  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}

function setDueBadge(count) {
  const badge = $('#due-badge');
  badge.textContent = count;
  badge.hidden = !count;
}

/* ---------------- 视图切换 ---------------- */
function switchView(view) {
  state.view = view;
  $$('.view').forEach((el) => { el.hidden = el.id !== `view-${view}`; });
  $$('.nav-item').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.view === view || (view === 'detail' && btn.dataset.view === 'list'));
  });
  $('.main').scrollTop = 0;
}

/* ---------------- 列表 ---------------- */
async function loadList() {
  try {
    state.problems = await api('list_problems', state.filters);
  } catch (err) {
    toast(`读取失败：${err.message || err}`, true);
    return;
  }
  renderList();
}

function renderList() {
  const box = $('#list-container');
  const sub = $('#list-sub');
  const total = state.problems.length;
  const bits = [];
  if (state.filters.status) bits.push(`状态 ${state.filters.status}`);
  if (state.filters.search) bits.push(`搜索「${state.filters.search}」`);
  sub.textContent = total ? `共 ${total} 道题${bits.length ? ' · ' + bits.join(' · ') : ''}` : '没有匹配的题目';

  if (!total) {
    box.innerHTML = `
      <div class="empty">
        <strong>${bits.length ? '没有符合条件的题目' : '还没有题目'}</strong>
        ${bits.length ? '换个筛选条件试试' : '点右上角「记一道题」，把做错或没吃透的题目记下来'}
      </div>`;
    return;
  }

  box.innerHTML = state.problems.map((p) => {
    return `
      <article class="problem-card" data-id="${p.id}">
        <div class="pc-main">
          <div class="pc-title-row">
            ${p.pid ? `<span class="pid">${esc(p.pid)}</span>` : ''}
            <span class="pc-title">${esc(p.title)}</span>
            <span class="status status-${esc(p.status)}">${esc(p.status)}</span>
          </div>
          <div class="pc-sub">
            ${p.difficulty ? `<span>${esc(p.difficulty)}</span>` : ''}
            ${p.error_analysis ? `<span class="dot">${esc(truncate(p.error_analysis, 46))}</span>` : ''}
            <span class="dot">更新于 ${esc((p.updated_at || '').slice(0, 10))}</span>
          </div>
        </div>
        <div class="pc-side">
          ${dueLabel(p.review)}
          <span class="due-tag">掌握 ${p.mastery}/5</span>
        </div>
      </article>`;
  }).join('');

  $$('.problem-card', box).forEach((card) => {
    card.addEventListener('click', () => openDetail(Number(card.dataset.id)));
  });
}

function truncate(text, len) {
  const value = String(text || '').replace(/\s+/g, ' ');
  return value.length > len ? value.slice(0, len) + '…' : value;
}

function dueLabel(review) {
  if (!review || !review.due_date) return '<span class="due-tag">未加入复习</span>';
  const today = todayStr();
  if (review.due_date <= today) {
    return '<span class="due-tag overdue">今天复习</span>';
  }
  const days = Math.round((new Date(review.due_date) - new Date(today)) / 86400000);
  return `<span class="due-tag">${days} 天后复习</span>`;
}

/* ---------------- 详情 ---------------- */
async function openDetail(id) {
  const problem = await api('get_problem', id);
  if (!problem) {
    toast('题目不存在', true);
    return;
  }
  state.current = problem;
  state.detailId = id;
  switchView('detail');
  await renderDetail(problem);
}

async function renderDetail(p) {
  const [answerHtml, myAnswerHtml, errorHtml, takeHtml, timelineHtml, images] = await Promise.all([
    p.answer ? api('highlight_code', p.answer, p.language) : '',
    p.my_answer ? api('highlight_code', p.my_answer, p.language) : '',
    p.error_analysis ? api('render_note', p.error_analysis) : '',
    p.takeaways ? api('render_note', p.takeaways) : '',
    Promise.all((p.timeline || []).map(async (item) => ({
      ...item,
      html: item.content ? await api('render_markdown', item.content) : '',
    }))),
    Promise.all((p.images || []).map(async (img) => ({ ...img, src: await api('get_image', img.id) }))),
  ]);

  const timelineBlocks = timelineHtml.map((item) => `
    <div class="tl-item" data-entry="${item.id}">
      <div class="tl-head">
        <span class="tl-kind ${esc(item.kind)}">${KIND_LABELS[item.kind] || '记录'}</span>
        ${item.title ? `<span class="tl-title">${esc(item.title)}</span>` : ''}
        <span class="tl-time">${esc(item.created_at)}</span>
      </div>
      ${item.html ? `<div class="tl-body"><div class="md">${item.html}</div></div>` : ''}
      <div class="tl-actions">
        <button data-act="del-tl">删除</button>
      </div>
    </div>`).join('');

  const imageBlocks = images.map((img) => `
    <div class="thumb" data-img="${img.id}">
      <img src="${img.src}" alt="${esc(img.filename)}">
      <button class="del" data-act="del-img" data-id="${img.id}" title="删除">×</button>
    </div>`).join('');

  const review = p.review;
  const reviewInfo = review ? `
    <div class="kv"><span>下次复习</span><span>${esc(review.due_date || '—')}</span></div>
    <div class="kv"><span>当前间隔</span><span>${review.interval === 0 ? '今天' : review.interval + ' 天'}</span></div>
    <div class="kv"><span>已复习</span><span>${review.repetitions} 次</span></div>
    <div class="kv"><span>遗忘次数</span><span>${review.lapses} 次</span></div>`
    : '<p class="hint">还没有加入间隔重复复习。点下面的评级即可开始。</p>';

  $('#view-detail').innerHTML = `
    <header class="page-head">
      <div style="display:flex;gap:14px;align-items:flex-start">
        <button class="ghost-btn" id="back-btn">← 返回</button>
        <div>
          <h1>${p.pid ? `<span class="pid" style="font-size:13px;vertical-align:middle">${esc(p.pid)}</span> ` : ''}${esc(p.title)}</h1>
          <p class="sub">
            <span class="status status-${esc(p.status)}">${esc(p.status)}</span>
            ${p.difficulty ? ` · ${esc(p.difficulty)}` : ''}
            ${p.url ? ` · <button class="link-btn" id="open-url">打开洛谷原题</button>` : ''}
          </p>
        </div>
      </div>
      <div class="head-actions">
        <button class="ghost-btn" id="edit-btn">编辑</button>
        <button class="ghost-btn danger" id="del-btn">删除</button>
      </div>
    </header>

    <div class="detail-grid">
      <div>
        ${p.answer ? `<section class="card"><h3>题目答案 <span class="count">${esc(langName(p.language))}</span></h3><div class="code-wrap">${answerHtml}</div></section>` : ''}
        ${p.my_answer ? `<section class="card"><h3>我的答案 <span class="count">${esc(langName(p.language))}</span></h3><div class="code-wrap">${myAnswerHtml}</div></section>` : ''}
        ${p.error_analysis ? `<section class="card"><h3>错误点解析</h3><div class="md md-lg">${errorHtml}</div></section>` : ''}
        ${p.takeaways ? `<section class="card"><h3>收获知识点</h3><div class="md md-lg">${takeHtml}</div></section>` : ''}

        <section class="card">
          <h3>记录时间线 <span class="count">${(p.timeline || []).length} 条</span></h3>
          <div class="timeline">${timelineBlocks || '<p class="hint">每一次尝试、每一个想不通的点，都值得记一笔。</p>'}</div>

          <div style="margin-top:16px;border-top:1px dashed var(--line);padding-top:14px">
            <div class="form-grid">
              <div class="field">
                <label>类型</label>
                <select id="tl-kind">
                  ${Object.entries(KIND_LABELS).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}
                </select>
              </div>
              <div class="field"><label>标题（可选）</label><input id="tl-title" placeholder="例如：WA on #3 是因为没开 long long"></div>
              <div class="field full"><label>内容（支持 Markdown）</label><textarea id="tl-content" placeholder="记录这次的尝试、卡住的点、或者想问的问题…"></textarea></div>
            </div>
            <div class="row-actions"><button class="primary-btn" id="add-tl">添加记录</button></div>
          </div>
        </section>
      </div>

      <aside>
        <section class="card side-card">
          <h3>复习状态</h3>
          <div class="kv"><span>掌握度</span><span>${p.mastery}/5</span></div>
          ${reviewInfo}
          <div class="grade-row">
            <button class="grade-btn again" data-grade="again">忘记</button>
            <button class="grade-btn hard" data-grade="hard">困难</button>
            <button class="grade-btn good" data-grade="good">一般</button>
            <button class="grade-btn easy" data-grade="easy">容易</button>
          </div>
        </section>

        <section class="card side-card">
          <h3>截图 <span class="count">${(p.images || []).length}</span></h3>
          <div class="thumbs" id="thumb-box">${imageBlocks || '<p class="hint">粘贴的截图可以存到这里</p>'}</div>
          <button class="ghost-btn" style="width:100%;margin-top:10px" id="add-img">＋ 添加截图</button>
        </section>
      </aside>
    </div>`;

  $('#back-btn').addEventListener('click', () => {
    loadList();
    switchView('list');
  });
  $('#edit-btn').addEventListener('click', () => openEditor(p.id));
  $('#del-btn').addEventListener('click', async () => {
    if (!confirm(`确定删除「${p.title}」及其所有记录吗？此操作不可撤销。`)) return;
    await api('delete_problem', p.id);
    toast('已删除');
    await loadList();
    switchView('list');
  });
  const openUrlBtn = $('#open-url');
  if (openUrlBtn) openUrlBtn.addEventListener('click', () => api('open_url', p.url));

  $$('.grade-btn').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const next = await api('grade', p.id, btn.dataset.grade);
      toast(`已记录，下次复习：${next.due_date}`);
      await openDetail(p.id);
      const due = await api('due_list');
      setDueBadge(due.counts.due);
    });
  });

  $('#add-tl').addEventListener('click', async () => {
    const content = $('#tl-content').value.trim();
    if (!content) { toast('写点什么再添加吧', true); return; }
    await api('add_timeline', p.id, $('#tl-kind').value, $('#tl-title').value.trim(), content);
    toast('已添加');
    await openDetail(p.id);
  });

  $$('[data-act="del-tl"]').forEach((btn) => {
    btn.addEventListener('click', async (event) => {
      event.stopPropagation();
      const entryId = Number(btn.closest('.tl-item').dataset.entry);
      if (!confirm('删除这条记录？')) return;
      await api('delete_timeline', entryId);
      await openDetail(p.id);
    });
  });

  $$('.thumb').forEach((thumb) => {
    thumb.addEventListener('click', (event) => {
      if (event.target.closest('[data-act="del-img"]')) return;
      showImageViewer(thumb.querySelector('img').src);
    });
  });
  $$('[data-act="del-img"]').forEach((btn) => {
    btn.addEventListener('click', async (event) => {
      event.stopPropagation();
      if (!confirm('删除这张截图？')) return;
      await api('delete_image', Number(btn.dataset.id));
      await openDetail(p.id);
    });
  });
  $('#add-img').addEventListener('click', () => pickImageForProblem(p.id));
}

function langName(code) {
  const found = LANGUAGES.find((l) => l[0] === code);
  return found ? found[1] : code;
}

function showImageViewer(src) {
  const wrap = document.createElement('div');
  wrap.className = 'img-viewer';
  wrap.innerHTML = `<img src="${src}" alt="截图">`;
  wrap.addEventListener('click', () => wrap.remove());
  document.body.appendChild(wrap);
}

/* ---------------- 编辑器 ---------------- */
async function openEditor(id) {
  let p = {
    id: null, pid: '', title: '', difficulty: '', url: '', language: 'cpp',
    status: 'WA', answer: '', my_answer: '', error_analysis: '', takeaways: '',
    mastery: 0,
  };
  if (id) {
    p = await api('get_problem', id);
    if (!p) { toast('题目不存在', true); return; }
  }
  switchView('editor');

  const ocrBtn = (target) => `<button class="link-btn" type="button" data-ocr="${target}">粘贴截图识别</button>`;

  $('#view-editor').innerHTML = `
    <header class="page-head">
      <div>
        <h1>${id ? '编辑题目' : '记一道题'}</h1>
        <p class="sub">四个格子都支持截图识别：点右上角按钮，或点进框里按 Ctrl+V</p>
      </div>
      <div class="head-actions">
        <button class="ghost-btn" id="cancel-btn">取消</button>
        <button class="primary-btn" id="save-btn">保存</button>
      </div>
    </header>

    <section class="card">
      <div class="form-grid">
        <div class="field"><label>题号</label><input id="f-pid" placeholder="P2249" value="${esc(p.pid)}"></div>
        <div class="field"><label>标题</label><input id="f-title" placeholder="【深基13.例1】查找" value="${esc(p.title)}"></div>
        <div class="field">
          <label>难度</label>
          <select id="f-difficulty">
            ${DIFFICULTIES.map((d) => `<option value="${esc(d)}" ${d === p.difficulty ? 'selected' : ''}>${d || '未选择'}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label>状态</label>
          <select id="f-status">
            ${STATUSES.map((s) => `<option value="${esc(s)}" ${s === p.status ? 'selected' : ''}>${esc(s)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>洛谷链接</label><input id="f-url" placeholder="https://www.luogu.com.cn/problem/P1001" value="${esc(p.url)}"></div>
        <div class="field"><label>掌握度自评</label>
          <select id="f-mastery">
            ${[0, 1, 2, 3, 4, 5].map((n) => `<option value="${n}" ${n === p.mastery ? 'selected' : ''}>${n} / 5</option>`).join('')}
          </select>
        </div>

        <div class="field full">
          <label>题目答案 <span style="display:flex;gap:10px">${ocrBtn('f-answer')}</span></label>
          <textarea id="f-answer" class="tall" placeholder="标准答案 / 正确解法，也可以直接粘贴截图…">${esc(p.answer)}</textarea>
        </div>

        <div class="field full">
          <label>我的答案 <span style="display:flex;gap:10px;align-items:center">
            <select id="f-language" style="height:26px;padding:0 6px;border:1px solid var(--line);border-radius:6px;background:#fff">
              ${LANGUAGES.map(([v, n]) => `<option value="${v}" ${v === p.language ? 'selected' : ''}>${n}</option>`).join('')}
            </select>
            ${ocrBtn('f-my-answer')}
          </span></label>
          <textarea id="f-my-answer" class="mono tall" placeholder="你提交的代码或自己的答案（代码建议直接粘贴文本）…">${esc(p.my_answer)}</textarea>
        </div>

        <div class="field full">
          <label>错误点解析 <span style="display:flex;gap:10px">${ocrBtn('f-error')}</span></label>
          <textarea id="f-error" class="tall" placeholder="错在哪一步？为什么错？比如：二分上界写成 n 而不是 n-1…">${esc(p.error_analysis)}</textarea>
        </div>

        <div class="field full">
          <label>收获知识点 <span style="display:flex;gap:10px">${ocrBtn('f-takeaways')}</span></label>
          <textarea id="f-takeaways" class="tall" placeholder="这题带来的知识点，例如：二分答案的边界处理、前缀和下标从 1 开始">${esc(p.takeaways)}</textarea>
        </div>
      </div>
    </section>`;

  $('#cancel-btn').addEventListener('click', () => { id ? openDetail(id) : (loadList(), switchView('list')); });
  $('#save-btn').addEventListener('click', () => saveEditor(id));
  $$('[data-ocr]').forEach((btn) => {
    btn.addEventListener('click', () => requestOcr(btn.dataset.ocr));
  });

  $$('#view-editor textarea').forEach((box) => {
    box.addEventListener('paste', handlePasteImage);
    box.addEventListener('focus', () => { state.ocrTarget = box.id; });
  });

  if (!id) $('#f-title').focus();
}

async function saveEditor(id) {
  const payload = {
    pid: $('#f-pid').value.trim(),
    title: $('#f-title').value.trim(),
    difficulty: $('#f-difficulty').value,
    url: $('#f-url').value.trim(),
    status: $('#f-status').value,
    language: $('#f-language').value,
    answer: $('#f-answer').value,
    my_answer: $('#f-my-answer').value,
    error_analysis: $('#f-error').value,
    takeaways: $('#f-takeaways').value.trim(),
    mastery: Number($('#f-mastery').value),
  };
  if (!payload.title) { toast('至少写个标题吧', true); $('#f-title').focus(); return; }
  if (id) payload.id = id;

  const btn = $('#save-btn');
  btn.disabled = true;
  try {
    const res = await api('save_problem', payload);
    toast('已保存');
    await loadList();
    await openDetail(res.id);
  } catch (err) {
    toast(`保存失败：${err.message || err}`, true);
  } finally {
    btn.disabled = false;
  }
}

/* ---------------- OCR ---------------- */
function requestOcr(targetId) {
  state.ocrTarget = targetId;
  const input = $('#ocr-file-input');
  input.value = '';
  input.click();
}

async function handleOcrFile(event) {
  const file = event.target.files && event.target.files[0];
  if (!file) return;
  const dataUrl = await readAsDataUrl(file);
  await runOcr(dataUrl);
}

function handlePasteImage(event) {
  const items = event.clipboardData && event.clipboardData.items;
  if (!items) return;
  for (const item of items) {
    if (item.type && item.type.startsWith('image/')) {
      event.preventDefault();
      const file = item.getAsFile();
      if (!file) return;
      state.ocrTarget = event.target.id;
      const dataUrl = awaitReadFile(file).then((url) => runOcr(url));
      return;
    }
  }
}

function awaitReadFile(file) {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.readAsDataURL(file);
  });
}

const readAsDataUrl = awaitReadFile;

async function runOcr(dataUrl) {
  const targetId = state.ocrTarget || 'f-answer';
  toast('正在识别截图，请稍候…');
  try {
    const res = await api('ocr_image', dataUrl);
    if (!res.ok) { toast(res.error || '识别失败', true); return; }
    const text = (res.text || '').trim();
    if (!text) { toast('没有识别出文字，试试更清晰的截图', true); return; }
    const box = document.getElementById(targetId);
    if (!box) { toast('找不到输入框', true); return; }
    const start = box.selectionStart ?? box.value.length;
    const end = box.selectionEnd ?? box.value.length;
    const prefix = box.value.slice(0, start);
    const suffix = box.value.slice(end);
    const glueBefore = prefix && !prefix.endsWith('\n') ? '\n' : '';
    box.value = prefix + glueBefore + text + suffix;
    box.dispatchEvent(new Event('input'));
    // 识别结果通常较长，滚动回顶部，避免只看到末尾以为没识别全
    requestAnimationFrame(() => { box.scrollTop = 0; });
    toast('识别完成，记得检查一下');
  } catch (err) {
    toast(`识别失败：${err.message || err}`, true);
  }
}

/* ---------------- 截图（题目附图） ---------------- */
let imagePickTarget = null;
function pickImageForProblem(problemId) {
  imagePickTarget = problemId;
  const input = document.createElement('input');
  input.type = 'file';
  input.accept = 'image/*';
  input.onchange = async () => {
    const file = input.files && input.files[0];
    if (!file) return;
    const dataUrl = await readAsDataUrl(file);
    await api('save_image', imagePickTarget, dataUrl, file.name || '截图.png');
    toast('截图已保存');
    await openDetail(imagePickTarget);
  };
  input.click();
}

/* ---------------- 复习 ---------------- */
async function loadReview() {
  const data = await api('due_list');
  state.reviewQueue = data.items || [];
  state.reviewPos = 0;
  state.reviewShown = false;
  setDueBadge(data.counts.due);
  await renderReview();
}

async function renderReview() {
  const box = $('#view-review');
  const queue = state.reviewQueue;

  if (!queue.length) {
    box.innerHTML = `
      <header class="page-head"><div><h1>今日复习</h1><p class="sub">按遗忘曲线安排，今天没有到期的题目</p></div></header>
      <div class="empty"><strong>今天的复习已完成</strong>去列表里再记几道题吧</div>`;
    return;
  }

  if (state.reviewPos >= queue.length) {
    box.innerHTML = `
      <header class="page-head"><div><h1>今日复习</h1><p class="sub">本轮完成</p></div></header>
      <div class="empty"><strong>本轮复习完成，共 ${queue.length} 道</strong>
        <button class="ghost-btn" id="restart-review" style="margin-top:12px">再来一轮</button>
      </div>`;
    $('#restart-review').addEventListener('click', loadReview);
    return;
  }

  const p = queue[state.reviewPos];
  const myAnswerHtml = p.my_answer ? await api('highlight_code', p.my_answer, p.language) : '';
  let bodyHtml = '';
  if (state.reviewShown) {
    const [answerHtml, errorHtml, takeHtml] = await Promise.all([
      p.answer ? api('highlight_code', p.answer, p.language) : Promise.resolve(''),
      p.error_analysis ? api('render_note', p.error_analysis) : Promise.resolve(''),
      p.takeaways ? api('render_note', p.takeaways) : Promise.resolve(''),
    ]);
    bodyHtml = `
      ${p.answer ? `<h4>题目答案</h4><div class="code-wrap">${answerHtml}</div>` : ''}
      ${p.error_analysis ? `<h4>错误点解析</h4><div class="md md-lg">${errorHtml}</div>` : ''}
      ${p.takeaways ? `<h4>收获知识点</h4><div class="md md-lg">${takeHtml}</div>` : ''}
      <div class="review-answer">
        <p class="hint">现在，诚实地给自己评个级</p>
        <div class="grade-row">
          <button class="grade-btn again" data-grade="again">忘记</button>
          <button class="grade-btn hard" data-grade="hard">困难</button>
          <button class="grade-btn good" data-grade="good">一般</button>
          <button class="grade-btn easy" data-grade="easy">容易</button>
        </div>
      </div>`;
  }

  box.innerHTML = `
    <header class="page-head">
      <div><h1>今日复习</h1><p class="sub">先自己想一遍，再展开答案</p></div>
      <div class="head-actions"><button class="ghost-btn" id="review-exit">结束复习</button></div>
    </header>
    <div class="review-wrap">
      <div class="review-card">
        <div class="review-meta">
          ${p.pid ? `<span class="pid">${esc(p.pid)}</span>` : ''}
          <span class="status status-${esc(p.status)}">${esc(p.status)}</span>
          ${p.difficulty ? `<span class="due-tag">${esc(p.difficulty)}</span>` : ''}
        </div>
        <div class="review-q">${esc(p.title)}</div>
        ${myAnswerHtml ? `<h4 style="margin-top:20px">我的答案</h4><div class="code-wrap">${myAnswerHtml}</div>` : ''}

        <div class="review-body" ${state.reviewShown ? '' : 'hidden'}>${bodyHtml}</div>
        <div id="review-reveal" ${state.reviewShown ? 'hidden' : ''} style="margin-top:18px">
          <button class="primary-btn" id="reveal-btn">显示答案与解析</button>
          <button class="ghost-btn" id="open-problem" style="margin-left:8px">打开题目</button>
        </div>
      </div>
      <div class="review-progress">第 ${state.reviewPos + 1} / ${queue.length} 题</div>
    </div>`;

  $('#review-exit').addEventListener('click', () => { loadList(); switchView('list'); });
  $('#open-problem').addEventListener('click', () => openDetail(p.id));
  const revealBtn = $('#reveal-btn');
  if (revealBtn) {
    revealBtn.addEventListener('click', async () => {
      state.reviewShown = true;
      await renderReview();
    });
  }
  $$('#review-body .grade-btn').forEach((btn) => {
    btn.addEventListener('click', () => gradeReview(p.id, btn.dataset.grade));
  });
}

async function gradeReview(problemId, grade) {
  await api('grade', problemId, grade);
  state.reviewPos += 1;
  state.reviewShown = false;
  await renderReview();
  const due = await api('due_list');
  setDueBadge(due.counts.due);
}

/* ---------------- 统计 ---------------- */
async function loadStats() {
  state.stats = await api('stats');
  renderStats(state.stats);
}

function renderStats(s) {
  const acCount = (s.by_status || []).find((x) => x.status === 'AC');
  const remembered = s.review_total ? Math.round((s.review_remembered / s.review_total) * 100) : 0;
  const maxStatus = Math.max(1, ...(s.by_status || []).map((x) => x.count));

  const statusBars = (s.by_status || []).map((x) => `
    <div class="bar-row">
      <span>${esc(x.status)}</span>
      <div class="bar-track"><div class="bar-fill" style="width:${(x.count / maxStatus) * 100}%"></div></div>
      <span class="bar-num">${x.count}</span>
    </div>`).join('') || '<p class="hint">暂无数据</p>';

  const heat = buildHeatmap(s.review_days || []);

  $('#view-stats').innerHTML = `
    <header class="page-head">
      <div><h1>统计</h1><p class="sub">看看自己最近把时间花在了哪里</p></div>
    </header>

    <div class="stat-grid">
      <div class="stat accent"><div class="num">${s.total}</div><div class="lbl">题目总数</div></div>
      <div class="stat"><div class="num">${acCount ? acCount.count : 0}</div><div class="lbl">已 AC</div></div>
      <div class="stat"><div class="num">${s.scheduled.due}</div><div class="lbl">今天待复习</div></div>
      <div class="stat"><div class="num">${remembered}%</div><div class="lbl">复习记忆率（${s.review_total} 次）</div></div>
    </div>

    <section class="card"><h3>状态分布</h3>${statusBars}</section>

    <section class="card">
      <h3>最近 30 天复习</h3>
      ${heat}
    </section>

    <section class="card">
      <h3>数据</h3>
      <div class="kv"><span>数据目录</span><span style="font-size:12px;color:var(--muted)">${esc(s.data_dir)}</span></div>
      <p class="hint" style="margin:10px 0 0">备份时直接复制整个数据目录即可；换电脑时把目录拷回去就能继续用。</p>
    </section>`;
}

function buildHeatmap(days) {
  const map = {};
  days.forEach((d) => { map[d.day] = d.count; });
  const cells = [];
  const today = new Date();
  for (let i = 29; i >= 0; i -= 1) {
    const d = new Date(today.getTime() - i * 86400000);
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    const count = map[key] || 0;
    const level = count === 0 ? 0 : count <= 2 ? 1 : count <= 5 ? 2 : count <= 9 ? 3 : 4;
    cells.push(`<div class="heat-cell" data-level="${level}" title="${key}：${count} 次"></div>`);
  }
  return `<div class="heatmap">${cells.join('')}</div>
    <div class="heat-legend">少
      <i style="background:#edf2ef"></i><i style="background:#cde8d8"></i>
      <i style="background:#96d0ae"></i><i style="background:#57b382"></i><i style="background:#2f9e63"></i>
    多</div>`;
}
