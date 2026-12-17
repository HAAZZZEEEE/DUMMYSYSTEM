import { api } from './api.js';

const names = new Map([['dev', '日常开发'], ['ops', '操盘手'], ['all', '全部'], ['unclassified', '未分类']]);

function matches({tags}, {all = [], any = [], none = []}) {
  return all.every(t => tags.includes(t)) && (!any.length || any.some(t => tags.includes(t)))
    && !none.some(t => tags.includes(t));
}

export function renderInventory(panel, inventory, state, node) {
  const selected = new Set(), expanded = new Set();
  const bar = node('div', 'ov-server-controls'), views = node('div', 'ov-server-controls');
  const status = node('span', 'ov-caption');
  status.setAttribute('role', 'status');
  function button(label, click) {
    const el = node('button', 'ov-filter', label);
    el.type = 'button'; el.onclick = click;
    return el;
  }
  function input(label) {
    const el = node('input');
    el.placeholder = label; el.setAttribute('aria-label', label);
    return el;
  }
  if (!Object.hasOwn(inventory.views, state.view)) {
    state.view = inventory.servers.some(s => s.tags.some(t => t.startsWith('scope:'))) ? 'dev' : 'all';
  }
  const search = input('搜索名称、设备或 IP');
  search.type = 'search';
  const picker = node('select');
  picker.setAttribute('aria-label', '添加筛选标签');
  const chips = node('div', 'ov-server-controls');
  const offline = button('显示无法连接的服务器', () => {
    state.showAll = !state.showAll; refresh();
  });
  const count = node('span', 'ov-caption');
  const scroll = node('div', 'ov-server-scroll');
  scroll.tabIndex = 0; scroll.setAttribute('aria-label', '服务器列表，可横向滚动');
  const table = node('table', 'ov-server-table');
  const head = table.createTHead().insertRow(), body = table.createTBody();
  for (const title of ['选择', '名字', '标签', 'IP / 端口', '账号', '代际', '产品', '芯片', '密码获取']) {
    const th = node('th', '', title); th.scope = 'col'; head.append(th);
  }
  scroll.append(table);
  const manage = node('details');
  const actions = node('div', 'ov-server-controls');
  manage.append(node('summary', '', '管理标签与视图'), actions);
  const tag = input('输入一个标签'), title = input('新视图名称');
  const add = button('添加标签', () => change('add'));
  const remove = button('移除标签', () => change('remove'));
  const save = button('保存标签条件为视图', () => change('save'));
  const num = node('span', 'ov-caption');
  actions.append(num, tag, add, remove, title, save);
  bar.append(search, picker, offline, count);
  panel.append(views, bar, chips, manage, status, scroll);
  let busy = false;
  function enable() {
    num.textContent = '已选 ' + selected.size;
    add.disabled = remove.disabled = busy || !selected.size || !tag.value.trim();
    save.disabled = busy || !inventory.views_version || !title.value.trim()
      || !!search.value || !(state.tags.length || state.view !== 'all');
  }
  async function change(action) {
    if (busy) return;
    const current = inventory.views[state.view];
    const rule = {...current, all: [...new Set([...(current.all || []), ...state.tags])]};
    const payload = action === 'save'
      ? {action, rule, name: title.value.trim(), version: inventory.views_version}
      : {action, aliases: [...selected], tag: tag.value.trim(), version: inventory.version};
    busy = true; enable(); status.textContent = '正在保存…';
    try {
      const next = await api('server-inventory', {body: payload});
      if (!next.available) throw new Error('请刷新服务器档案。');
      Object.assign(inventory, next);
      if (action === 'save') { state.view = payload.name; state.tags = []; title.value = ''; }
      tag.value = ''; status.textContent = '已保存'; refresh();
    } catch (e) { status.textContent = e.message; }
    finally { busy = false; enable(); }
  }
  function endpoint(s) {
    const row = body.insertRow(), check = node('input');
    check.type = 'checkbox'; check.setAttribute('aria-label', '选择 ' + s.name);
    check.checked = selected.has(s.name);
    check.onchange = () => {
      if (check.checked) selected.add(s.name); else selected.delete(s.name);
      enable();
    };
    row.insertCell().append(check);
    row.insertCell().textContent = s.name;
    const labels = row.insertCell();
    for (const t of s.tags.filter(t => !t.startsWith('group-'))) {
      const chip = button(t, () => include(t));
      chip.title = '按标签筛选'; labels.append(chip);
    }
    for (const value of [s.ip ? s.ip + ':' + s.port : '', s.account, s.generation, s.product, s.chip, s.password_access]) {
      const cell = row.insertCell();
      cell.title = value || '未登记'; cell.textContent = [s.generation, s.product, s.chip].includes(value) ? cell.title.replace(/（[^）]*）/g, '') : cell.title;
    }
  }
  function include(t) {
    if (t && !state.tags.includes(t)) state.tags.push(t);
    refresh();
  }
  picker.onchange = () => include(picker.value);
  search.oninput = refresh; tag.oninput = title.oninput = enable;
  function refresh() {
    selected.clear(); enable(); views.replaceChildren(); chips.replaceChildren(); body.replaceChildren();
    const keys = [...names.keys(), ...Object.keys(inventory.views).filter(key => !names.has(key))];
    for (const key of keys) {
      const rule = inventory.views[key];
      const n = inventory.servers.filter(s => matches(s, rule)).length;
      if (key === 'unclassified' && !n && key !== state.view) continue;
      const tab = button((names.get(key) || key) + ' ' + n, () => {
        state.view = key; state.tags = []; state.showAll = key !== 'dev'; search.value = '';
        expanded.clear(); refresh();
      });
      tab.setAttribute('aria-pressed', String(key === state.view));
      views.append(tab);
    }
    for (const t of state.tags) chips.append(button(t + ' ×', () => {
      state.tags = state.tags.filter(v => v !== t); refresh();
    }));
    const pool = inventory.servers.filter(s => matches(s, inventory.views[state.view]));
    const tags = [...new Set(pool.flatMap(s => s.tags))].sort();
    picker.replaceChildren(new Option('筛选标签', ''));
    for (const t of tags) if (!state.tags.includes(t)) picker.add(new Option(t, t));
    offline.setAttribute('aria-pressed', String(!!state.showAll));
    const q = search.value.trim().toLowerCase();
    const filtered = pool.filter(s => matches(s, {all: state.tags})
      && [s.name, s.device_id, s.ip].some(x => x.toLowerCase().includes(q)));
    const visible = filtered.filter(s => state.showAll || s.reachable);
    const groups = new Map();
    for (const s of visible) {
      if (!groups.has(s.device_id)) groups.set(s.device_id, []);
      groups.get(s.device_id).push(s);
    }
    count.textContent = '显示 ' + visible.length + ' / ' + filtered.length + ' 个端点 · ' + groups.size + ' 组';
    for (const [key, rows] of groups) {
      if (state.view === 'ops' && rows.length > 1) {
        const cell = body.insertRow().insertCell(); cell.colSpan = head.cells.length;
        const members = [];
        const fold = button((expanded.has(key) ? '▾ ' : '▸ ') + key + ' · ' + rows.length + ' 个端点', () => {
          if (expanded.has(key)) expanded.delete(key); else expanded.add(key);
          for (const member of members) member.hidden = !expanded.has(key);
          fold.setAttribute('aria-expanded', String(expanded.has(key)));
          fold.textContent = (expanded.has(key) ? '▾ ' : '▸ ') + key + ' · ' + rows.length + ' 个端点';
        });
        fold.setAttribute('aria-expanded', String(expanded.has(key))); cell.append(fold);
        for (const s of rows) {
          endpoint(s);
          members.push(body.lastElementChild);
          body.lastElementChild.hidden = !expanded.has(key);
        }
      } else rows.forEach(endpoint);
    }
    if (!visible.length) {
      const cell = body.insertRow().insertCell(); cell.colSpan = head.cells.length;
      cell.textContent = filtered.length ? '没有连接成功记录，可打开上方开关查看全部。' : '没有符合筛选条件的端点。';
    }
    if (!inventory.views_version) status.textContent = '自定义视图不可读，请检查视图文件。';
  }
  refresh();
}
