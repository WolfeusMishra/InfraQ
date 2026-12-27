const workspace = document.getElementById('workspace');
const input = document.getElementById('import');
const statusBox = document.getElementById('status');
const engine = new Worker('./engine-worker.js');
let dirty = false;
let current;

function request(path, body = null) {
  if (workspace.inert) return;
  current = path;
  workspace.inert = true;
  statusBox.textContent = '';
  engine.postMessage({path, body});
}

function show(html) {
  const page = new DOMParser().parseFromString(html, 'text/html');
  page.querySelectorAll('script').forEach(node => node.remove());
  document.title = page.title;
  workspace.replaceChildren(...page.body.childNodes);
  const badge = workspace.querySelector('header .pill');
  if (badge) badge.textContent = 'In memory';
  const main = workspace.querySelector('main');
  const toolbar = document.createElement('section');
  toolbar.className = 'file-bar';
  toolbar.innerHTML = '<button type="button" id="open-xml">Open XML</button>' +
    '<button type="button" id="save-xml">Save XML</button>' +
    '<span>Work stays in this tab. Save XML to edit later.</span>';
  main.prepend(toolbar);
  document.getElementById('open-xml').onclick = () => input.click();
  const save = document.getElementById('save-xml');
  const intake = workspace.querySelector('form[action="/forecast"]');
  save.disabled = !intake && !workspace.querySelector('a[href^="/report.pdf"]');
  save.onclick = () => {
    if (intake) {
      if (intake.reportValidity()) submit(intake, true);
    } else request('export');
  };
  if (intake) initIntake();
  if (workspace.querySelector('#drag-form')) initDesigner();
  window.scrollTo(0, 0);
}

function download(kind, content) {
  const link = document.createElement('a');
  const file = new Blob([content], {type: 'application/' + kind});
  link.href = URL.createObjectURL(file);
  link.download = 'InfraQ.' + kind;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  if (kind === 'xml') dirty = false;
}

engine.onmessage = ({data}) => {
  workspace.inert = false;
  if (data.error) {
    statusBox.textContent = data.error;
    if (workspace.querySelector('.loading')) workspace.textContent = 'Reload to retry.';
  } else if (data.kind === 'html') {
    show(data.content);
    if (current === 'import') dirty = false;
  } else download(data.kind, data.content);
};
engine.onerror = () => {
  workspace.inert = false;
  statusBox.textContent = 'The planning engine stopped. Reload to retry.';
};

function submit(form, save = false, button) {
  const data = new URLSearchParams(new FormData(form, button));
  dirty = true;
  request(save ? 'save' : form.getAttribute('action'), data.toString());
}

workspace.addEventListener('submit', event => {
  event.preventDefault();
  submit(event.target, false, event.submitter);
});
workspace.addEventListener('input', () => { dirty = true; });
workspace.addEventListener('click', event => {
  const link = event.target.closest('a');
  const href = link?.getAttribute('href');
  if (!href?.startsWith('/')) return;
  event.preventDefault();
  if (href === '/handbook') {
    window.open('./handbook.html', '_blank', 'noopener');
    return;
  }
  if (href === '/#assessment') request('/assessment');
  else request(href);
});
input.onchange = async () => {
  const file = input.files[0];
  input.value = '';
  if (!file) return;
  if (file.size > 4 * 1024 * 1024) {
    statusBox.textContent = 'Choose an InfraQ XML file up to 4 MB.';
    return;
  }
  if (dirty && !confirm('Replace unsaved work with this XML file?')) return;
  try {
    request('import', await file.text());
  } catch {
    statusBox.textContent = 'Unable to read this XML file.';
  }
};
window.addEventListener('beforeunload', event => {
  if (dirty) event.preventDefault();
});
request(location.hash === "#catalog" ? "/catalog" : "/");
