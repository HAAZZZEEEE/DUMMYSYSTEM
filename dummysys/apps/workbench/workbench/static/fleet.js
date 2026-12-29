// MA retains ownership of machines, authorization and leases. This view only reads local snapshots.
import { api } from './api.js';
import { icon } from './icons.js';

const priority = 'long-term-preferred';
const pending = m => m.tags.includes('needs-review');
const preferred = m => m.tags.includes(priority) && !pending(m);
const chip = m => m.chip || '芯片待核';
const product = m => m.tags.includes('850e') ? 'Atlas 850E' : m.tags.includes('850') ? 'Atlas 850'
  : (m.family && m.family !== 'unknown' ? m.family : '');
const pool = m => m.tags.includes('pool') ? '池化' : m.tags.includes('loan') ? '外借'
  : m.tags.includes('independent') ? '独立' : '未分组';
const compare = new Intl.Collator('zh-CN', {numeric: true}).compare;
const tagNames = new Map([[priority, '长期授权'], ['blue', '蓝区'], ['pool', 'A5 池化'],
  ['loan', 'A5 外借'], ['independent', '独立'], ['needs-review', '待核']]);
const gib = mb => mb == null ? '—' : Number((mb / 1024).toFixed(1)) + ' GiB';
const pct = n => n == null ? '—' : Math.round(n) + '%';
const hbm = d => d.used == null || !d.total ? null : 100 * d.used / d.total;
const warned = d => d.health && !['ok', 'unknown'].includes(d.health.toLowerCase());
const stamp = value => new Date(value).toLocaleString('zh-CN', {year:'numeric', month:'2-digit',
  day:'2-digit', hour:'2-digit', minute:'2-digit', hour12:false});

function button(text, cls, fn, glyph) {
  const b = document.createElement('button');
  b.className = 'ma-button ' + cls; b.type = 'button'; b.onclick = fn;
  if (glyph) b.append(icon(glyph));
  b.append(text);
  return b;
}

function describe(m) {
  if (pending(m)) return '地址待核';
  if (!m.checked) return '未探测';
  if (m.reachable === false) return '上次未连通';
  if (m.devices.some(warned)) return '有告警记录';
  if (!m.devices.length) return '无逐卡数据';
  const observed = m.devices.filter(d => d.busy != null);
  return observed.length === m.devices.length
    ? '上次占用 ' + observed.filter(d => d.busy).length + ' / ' + observed.length
    : '有设备快照';
}

function plot(container, m, state, node) {
  const head = node('div', 'ma-line');
  const chart = node('div', 'ma-chart');
  const details = node('div', 'ma-readout');
  details.setAttribute('aria-live', 'polite');
  const options = node('div', 'ma-switch');
  let current = m.devices.find(d => d.id === state.device) || m.devices.find(warned) || m.devices[0];
  function select(d) {
    current = d; state.device = d.id;
    for (const b of chart.children) b.setAttribute('aria-pressed', String(b.dataset.id === String(d.id)));
    const status = d.busy === true ? '占用' : d.busy === false ? '未见占用' : '占用未知';
    const health = node('strong', warned(d) ? 'ma-warning' : '', d.health || '健康未知');
    details.replaceChildren(node('strong', '', 'NPU ' + d.id), health, node('span', '', status),
      node('span', '', 'HBM ' + gib(d.used) + ' / ' + gib(d.total)),
      node('span', '', 'AI Core ' + pct(d.util)),
      node('span', '', d.temperature == null ? '温度未知' : d.temperature + ' °C'),
      node('span', '', d.power == null ? '功耗未知' : d.power + ' W'));
  }
  function paint(mode) {
    state.metric = mode;
    for (const b of options.children) b.setAttribute('aria-pressed', String(b.textContent === mode));
    chart.replaceChildren();
    for (const d of m.devices) {
      const value = mode === 'HBM' ? hbm(d) : d.util;
      const b = button('', 'ma-device', () => select(d));
      b.dataset.id = d.id;
      b.setAttribute('aria-label', 'NPU ' + d.id + '，' + mode + ' ' + pct(value) + '，' + (d.health || '未知'));
      b.classList.toggle('ma-alarm', !!warned(d));
      const bar = node('span', 'ma-bar');
      if (value == null) bar.classList.add('ma-no-sample');
      else {
        const fill = node('span'); fill.style.height = value + '%'; bar.append(fill);
      }
      b.append(node('strong', '', pct(value)), bar, node('span', '', (warned(d) ? '! ' : '') + d.id));
      chart.append(b);
    }
    select(current);
  }
  for (const metric of ['HBM', 'AI Core']) options.append(button(metric, '', () => paint(metric)));
  head.append(node('h4', '', '逐卡用量'), options);
  paint(state.metric || 'HBM');
  container.append(head, chart, details);
}

function comparison(matches, node, open) {
  const scroll = node('div', 'ma-compare');
  scroll.tabIndex = 0; scroll.setAttribute('aria-label', '比较选中分组的主机快照');
  const table = node('table'); table.setAttribute('aria-label', '机器对比');
  const head = table.createTHead().insertRow();
  for (const text of ['主机 / 分组', '芯片', '逐卡 HBM', '探测记录']) {
    const th = node('th', '', text); th.scope = 'col'; head.append(th);
  }
  const body = table.createTBody();
  for (const m of matches) {
    const row = body.insertRow();
    const name = button(m.alias, 'ma-link', () => open(m));
    if (preferred(m)) name.prepend(node('span', 'ma-star', '★'));
    const first = row.insertCell();
    first.append(name, node('small', '', pool(m)));
    const model = row.insertCell();
    model.textContent = chip(m) + (m.count ? ' × ' + m.count : '');
    if (product(m)) model.append(node('small', '', product(m)));
    const graph = row.insertCell();
    if (m.devices.length && !pending(m)) {
      const cells = node('div', 'ma-mini');
      for (const d of m.devices) {
        const use = hbm(d);
        const bar = node('span', 'ma-bar');
        bar.title = 'NPU ' + d.id + ' · ' + pct(use) + ' · ' + (d.health || '未知');
        bar.setAttribute('role', 'img'); bar.setAttribute('aria-label', bar.title);
        if (warned(d)) bar.classList.add('ma-hot');
        if (use == null) bar.classList.add('ma-no-sample');
        else {
          const fill = node('span'); fill.style.height = use + '%'; bar.append(fill);
        }
        cells.append(bar);
      }
      graph.append(cells);
    } else graph.textContent = '—';
    const last = row.insertCell();
    last.append(node('span', m.devices.some(warned) || m.reachable === false ? 'ma-warning' : '', describe(m)));
    if (m.checked) last.append(node('small', '', stamp(m.checked)));
  }
  scroll.append(table);
  return scroll;
}

function loginControls(m, node, copy, reload) {
  const block = node('div', 'ma-login');
  const account = node('div', 'ma-login-user');
  const user = button(m.login.user, 'ma-link', () => copy(m.login.user, '已复制账号'), 'copy');
  user.title = '复制 SSH 账号'; user.setAttribute('aria-label', '复制 SSH 账号 ' + m.login.user);
  const change = button('修改账号', 'ma-link', () => edit('account'));
  account.append(node('span', '', 'SSH 账号'), user, change);
  const status = node('span', 'ma-password-state');
  status.setAttribute('role', 'status');
  const actions = node('div', 'ma-login-actions');
  const fields = node('div', 'ma-login-fields');
  block.append(account, node('span', 'ma-binding', m.login.bound ? 'MA 认证已绑定' : 'MA 未指定认证'), status, actions, fields);
  let saved = false, timer;
  const {alias, address, port} = m;
  const send = (action, data = {}) => api('mindie/login', {
    body: {alias, address, port, user: m.login.user, action, ...data}
  });
  function clear() {
    clearTimeout(timer);
    for (const input of fields.querySelectorAll('input')) input.value = '';
    fields.replaceChildren();
    actions.replaceChildren();
    change.disabled = true;
  }
  function render(message) {
    clear();
    change.disabled = false;
    status.textContent = message || (saved ? '密码  ••••••••' : '密码未保存');
    if (saved) actions.append(button('查看密码', 'ma-link', reveal));
    actions.append(button(saved ? '修改密码' : '保存密码', 'ma-link', () => edit(saved ? 'update' : 'add')));
  }
  function failed(error) {
    if (!block.isConnected) return;
    clear(); status.textContent = error.message;
    actions.append(button('重试', 'ma-link', check));
  }
  async function check() {
    clear(); status.textContent = '读取 MA…';
    try {
      const response = await send('status');
      if (!block.isConnected) return;
      saved = response.status === 'saved';
      render();
    } catch (error) { failed(error); }
  }
  async function reveal() {
    clear(); status.textContent = '正在读取…';
    try {
      const result = await send('show');
      if (!block.isConnected || block.closest('[hidden]') || document.hidden) { render(); return; }
      const value = node('input', 'ma-login-input');
      value.readOnly = true; value.autocomplete = 'off'; value.spellcheck = false;
      value.setAttribute('aria-label', '当前机器密码');
      value.value = result.password;
      status.textContent = 'MA 已保存';
      fields.append(value, button('隐藏密码', 'ma-link', () => render()));
      timer = setTimeout(() => render(), 30000);
      value.focus(); value.select();
    } catch (error) { failed(error); }
  }
  function edit(action) {
    clear();
    const isUser = action === 'account';
    status.textContent = isUser ? '修改 SSH 账号' : '只更新本机 MA';
    const input = node('input', 'ma-login-input');
    input.type = isUser ? 'text' : 'password';
    input.autocomplete = isUser ? 'off' : 'new-password';
    input.spellcheck = false;
    input.maxLength = isUser ? 128 : 4096;
    input.placeholder = isUser ? '新的 SSH 账号' : '输入系统登录密码';
    input.setAttribute('aria-label', input.placeholder);
    if (isUser) input.value = m.login.user;
    const save = button('保存到 MA', 'ma-link', async () => {
      if (!input.value || (isUser && input.value === m.login.user)) { input.focus(); return; }
      save.disabled = cancel.disabled = input.disabled = true;
      status.textContent = '保存中…';
      try {
        await send(action, isUser ? {new_user:input.value} : {password:input.value});
        input.value = '';
        if (isUser) { clear(); await reload(); return; }
        saved = true; render('密码已保存');
      } catch (error) { input.value = ''; failed(error); }
    });
    const cancel = button('取消', 'ma-link', () => render());
    input.onkeydown = e => {
      if (e.key === 'Escape' || e.key === 'Enter') {
        e.preventDefault(); e.stopPropagation();
        (e.key === 'Escape' ? cancel : save).click();
      }
    };
    fields.append(input, save, cancel);
    if (isUser) fields.append(node('small', '', '切换账号不会改动服务器。旧密码仍归原账号，原账号的认证绑定会解除。'));
    input.focus(); input.select();
  }
  void check();
  return block;
}

function machinePanel(m, state, node, reload) {
  const panel = node('article', 'ma-info');
  panel.setAttribute('aria-label', '机器详情');
  const line = node('div', 'ma-line ma-title');
  const count = m.count ? ' × ' + m.count : '';
  line.append(node('h3', '', chip(m) + count), node('span', 'ma-model', [pool(m), product(m)].filter(Boolean).join(' · ')));
  const address = node('div', 'ma-address');
  const endpoint = (m.address.includes(':') ? '[' + m.address + ']' : m.address) + ':' + m.port;
  const feedback = node('span', 'ma-feedback');
  feedback.setAttribute('role', 'status');
  const fallback = node('textarea', 'ma-fallback');
  fallback.hidden = true; fallback.readOnly = true; fallback.setAttribute('aria-label', '手动复制');
  async function copy(value, message) {
    fallback.hidden = true;
    try {
      await navigator.clipboard.writeText(value);
      feedback.textContent = message;
    } catch {
      if (!panel.isConnected) return;
      fallback.hidden = false; fallback.value = value; fallback.focus(); fallback.select();
      feedback.textContent = '请手动复制所选内容';
    }
  }
  const copyIP = button('', 'ma-copy', () => copy(m.address, '已复制地址'), 'copy');
  copyIP.setAttribute('aria-label', '复制主机地址'); copyIP.title = '复制主机地址';
  address.append(node('code', '', endpoint), copyIP);
  if (preferred(m)) address.append(node('span', 'ma-badge', '长期授权 · 优先'));
  const source = node('div', 'ma-source');
  source.append(icon('clock'), m.checked ? stamp(m.checked) + ' · ' + describe(m) : '尚无 MA 探测记录');
  if (m.reachable === false || m.devices.some(warned)) source.classList.add('ma-warning');
  panel.append(line, address, source);
  if (m.login && !pending(m)) panel.append(loginControls(m, node, copy, reload));
  if (pending(m)) {
    panel.append(node('p', 'ov-notice', '此地址尚需核对，暂不用于自动选机或探测。'));
  } else if (m.devices.length) plot(panel, m, state, node);
  else {
    const empty = node('div', 'ma-unsampled');
    const rack = node('div', 'ma-rack');
    for (let i = 0; i < 3; i++) rack.append(node('i'));
    empty.append(rack, node('strong', '', m.reachable === false ? '上次探测未连通' : '还没有逐卡快照'),
      node('span', '', '通过 MA 完成探测后，刷新即可查看显存和 AI Core 用量。'));
    panel.append(empty);
  }
  const meta = node('div', 'ma-resources');
  for (const [label, value] of [['CPU', m.cores ? m.cores + ' 核' : '—'], ['主机内存', gib(m.memory)], ['CANN', m.cann || '—']]) {
    const block = node('div'); block.append(node('span', '', label), node('b', '', value)); meta.append(block);
  }
  const actions = node('div', 'ma-actions');
  const prompt = '请用 MindIE Agent 只读检查已登记的机器 ' + m.alias +
    '。核实目标和网络后，刷新该机的逐卡负载、显存、健康状态和租约，汇报可用情况。不要申请租约或启动作业。';
  if (!pending(m)) {
    const request = button('复制检查请求', 'ma-link', () => copy(prompt, '已复制，可发给 Codex'), 'copy');
    request.title = prompt; actions.append(request);
  }
  actions.append(
    button('复制别名', 'ma-link', () => copy(m.alias, '已复制别名')), feedback);
  const tags = node('div', 'ma-tags');
  for (const tag of m.tags.filter(t => !t.startsWith('npu-count:') && ![priority, 'pool', 'independent', 'loan', '850', '850e', 'needs-review', chip(m).toLowerCase()].includes(t))) {
    const label = node('span', '', tagNames.get(tag) || tag);
    label.title = tag;
    tags.append(label);
  }
  panel.append(meta, tags, actions, fallback);
  return panel;
}

export function renderFleet(host, data, state, node, reload) {
  const rows = [...data.machines].sort((a, b) => Number(preferred(b)) - Number(preferred(a)) || compare(a.alias, b.alias));
  const priorityCount = rows.filter(preferred).length;
  const waiting = rows.filter(pending).length;
  const registered = rows.length - waiting;
  const header = node('header', 'ma-line ma-header');
  const title = node('div', 'ma-brand');
  title.append(node('span', 'ov-kicker', 'MindIE Agent'), node('h2', '', '昇腾算力'));
  const refresh = button('刷新快照', 'ma-refresh', async () => {
    refresh.disabled = true; refresh.lastChild.textContent = '读取中…';
    await reload();
  }, 'refresh');
  refresh.title = '重新读取本机 MA 登记和探测缓存，不连接远程主机';
  const tools = node('div', 'ma-actions');
  const toggle = button('', 'ma-refresh', () => {
    state.compare = !state.compare; update();
  }, 'list');
  if (rows.length) tools.append(toggle);
  tools.append(refresh);
  header.append(title, tools); host.append(header);
  if (data.warning) host.append(node('p', 'ov-notice', data.warning));
  if (!rows.length) {
    if (!data.warning) host.append(node('p', 'ov-empty', '尚无登记，请先通过 MindIE Agent 添加主机。'));
    return;
  }
  if (!state.view || (state.view === 'favorite' && !priorityCount) ||
      (state.view === 'pending' && !waiting) || (state.view === 'all' && !registered)) {
    state.view = priorityCount ? 'favorite' : registered ? 'all' : 'pending';
  }
  const toolbar = node('div', 'ma-controls');
  const tabs = node('div', 'ma-switch');
  function tab(label, count, key) {
    const b = button(label + ' ' + count, '', () => {
      if (key === 'pending' || state.view === 'pending') resetFilters();
      state.view = key; update();
    });
    b.dataset.view = key;
    if (count) tabs.append(b);
    return b;
  }
  tab('长期授权', priorityCount, 'favorite');
  const all = tab('已登记', registered, 'all');
  const review = tab('待核', waiting, 'pending');
  const box = node('label', 'ma-search'); const search = node('input');
  search.type = 'search'; search.setAttribute('aria-label', '搜索 MA 机器');
  search.placeholder = '简称、IP 或标签'; search.value = state.query || '';
  box.append(icon('search'), search);
  function filter(label, values, key) {
    const select = node('select');
    select.setAttribute('aria-label', label); select.add(new Option(label, ''));
    for (const value of [...new Set(values)].sort(compare)) select.add(new Option(value, value));
    select.value = state[key] || ''; if (!select.value) select.value = state[key] = '';
    select.onchange = () => { state[key] = select.value; update(); };
    return select;
  }
  const chips = filter('全部芯片', rows.map(chip), 'chip');
  const pools = filter('全部分组', rows.map(pool), 'pool');
  function resetFilters() {
    state.query = search.value = state.chip = chips.value = state.pool = pools.value = '';
  }
  toolbar.append(tabs, box, chips, pools);
  search.oninput = () => { state.query = search.value; update(); };
  const body = node('div', 'ma-split');
  const list = node('div', 'ma-list'); list.setAttribute('role', 'group'); list.setAttribute('aria-label', '机器列表');
  const detail = node('div', 'ma-detail');
  const result = node('span'); result.setAttribute('role', 'status');
  const foot = node('div', 'ma-line ma-footer');
  foot.append(result, node('span', '', '本机快照 · 使用前需核实实时占用和租约'));
  host.append(toolbar, body, foot);
  function update() {
    toggle.lastChild.textContent = state.compare ? '单机详情' : '多机对比';
    toggle.setAttribute('aria-pressed', String(!!state.compare));
    for (const b of tabs.children) b.setAttribute('aria-pressed', String(b.dataset.view === state.view));
    const terms = search.value.toLowerCase().trim().split(/\s+/);
    const filtered = rows.filter(m => {
      const text = [m.alias, m.address, chip(m), product(m), pool(m), ...m.tags, ...m.tags.map(t => tagNames.get(t))].join(' ').toLowerCase();
      return pending(m) === (state.view === 'pending') && (!state.chip || chip(m) === state.chip)
        && (!state.pool || pool(m) === state.pool) && terms.every(t =>
          /^([.]\d+|[.]?\d+[.]\d+)$/.test(t) ? m.address.endsWith(t.startsWith('.') ? t : '.' + t) : text.includes(t));
    });
    const matches = state.view === 'favorite' ? filtered.filter(preferred) : filtered;
    result.textContent = '显示 ' + matches.length + ' / ' + (state.view === 'pending' ? waiting : registered) + ' 台';
    body.replaceChildren();
    if (!matches.length) {
      const empty = node('div', 'ma-empty');
      if (filtered.length) {
        empty.append('长期授权组内无匹配', button('查看已登记中的 ' + filtered.length + ' 台', 'ma-link', () => {
          state.view = 'all'; update(); all.focus();
        }));
      } else empty.append('没有符合条件的机器', button('查看全部', 'ma-link', () => {
        resetFilters(); state.view = registered ? 'all' : 'pending';
        update(); (registered ? all : review).focus();
      }));
      body.append(empty); return;
    }
    if (state.compare) {
      body.append(comparison(matches, node, m => {
        state.compare = false; state.alias = m.alias; state.device = null;
        update(); list.querySelector('[aria-pressed=true]').focus();
      }));
      return;
    }
    list.replaceChildren(); body.append(list, detail);
    function choose(machine) {
      if (state.alias !== machine.alias) state.device = null;
      state.alias = machine.alias;
      for (const b of list.children) b.setAttribute('aria-pressed', String(b.dataset.alias === machine.alias));
      detail.replaceChildren(machinePanel(machine, state, node, reload));
    }
    for (const m of matches) {
      const b = button('', 'ma-host', () => choose(m));
      b.dataset.alias = m.alias;
      const name = node('strong', '', m.alias);
      if (preferred(m)) {
        const star = node('span', 'ma-star', '★'); star.setAttribute('aria-label', '长期授权'); name.prepend(star);
      }
      const sub = node('span', 'ma-sub', (m.chip || product(m) || chip(m)) + ' · ' + pool(m));
      const hint = node('small', '', describe(m));
      if (m.reachable === false || m.devices.some(warned)) hint.className = 'ma-warning';
      b.append(name, sub, hint); b.title = m.address;
      list.append(b);
    }
    choose(matches.find(m => m.alias === state.alias) || matches[0]);
    const selected = list.querySelector('[aria-pressed=true]');
    list.scrollTop = Math.max(0, selected.offsetTop + selected.offsetHeight - list.clientHeight + 10);
    list.scrollLeft = Math.max(0, selected.offsetLeft + selected.offsetWidth - list.clientWidth + 6);
  }
  update();
}
