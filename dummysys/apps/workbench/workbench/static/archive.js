import { api } from './api.js';
import { icon } from './icons.js';

export function createArchive(nav, flash) {
  const pane = document.getElementById('archive-pane');
  const close = document.getElementById('archive-close');
  const layout = document.getElementById('workspace-layout');
  let request = 0, context, trigger;
  close.prepend(icon('back'));

  function dismiss(restore = false) {
    request++;
    pane.querySelector('iframe')?.remove();
    pane.classList.add('hidden');
    pane.parentElement.classList.remove('reading-archive');
    if (restore) trigger?.focus({ preventScroll: true });
    context = trigger = null;
  }
  close.onclick = () => dismiss(true);
  document.getElementById('btn-back').addEventListener('click', (event) => {
    if (!pane.classList.contains('hidden')) {
      event.stopImmediatePropagation();
      dismiss(true);
    }
  }, true);
  for (const id of ['btn-project-home', 'btn-project-content']) {
    document.getElementById(id).addEventListener('click', () => dismiss());
  }
  nav.subscribe(() => { if (context && !context.valid()) dismiss(); });

  return async (target, button) => {
    if (nav.state.loading || nav.state.target?.project_id !== target.project_id) return;
    const version = ++request;
    const ctx = context = nav.context();
    trigger = button;
    button.disabled = true;
    try {
      const data = await api('model-archive?' + new URLSearchParams(target), { signal: ctx.signal });
      if (!ctx.valid() || version !== request) return;
      const frame = document.createElement('iframe');
      frame.title = '模型运行档案';
      frame.setAttribute('sandbox', '');
      frame.src = data.url;
      pane.querySelector('iframe')?.remove();
      pane.append(frame);
      pane.parentElement.classList.add('reading-archive');
      pane.classList.remove('hidden');
      layout.dataset.mobileView = 'browser';
      close.focus({ preventScroll: true });
    } catch (error) {
      if (ctx.valid() && version === request) flash(error.message);
    } finally {
      button.disabled = nav.state.loading;
    }
  };
}
