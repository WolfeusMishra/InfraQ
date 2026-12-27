const runtime = 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/';
async function start() {
  importScripts(runtime + 'pyodide.js');
  const py = await loadPyodide({indexURL: runtime});
  const modules = ['__init__', 'benchmarks', 'catalog', 'checklist', 'designer',
    'designer_view', 'engine', 'forecast', 'layout', 'optimizer', 'recovery',
    'report', 'storage', 'workload'];
  const files = ['app.py', 'browser_app.py', ...modules.map(name => 'infraq/' + name + '.py')];
  py.FS.mkdir('infraq');
  await Promise.all(files.map(async path => {
    const response = await fetch('./' + path);
    if (!response.ok) throw new Error('Missing ' + path);
    py.FS.writeFile(path, new Uint8Array(await response.arrayBuffer()));
  }));
  return py.runPython('from browser_app import dispatch\ndispatch');
}

const ready = start();
self.onmessage = async ({data}) => {
  try {
    const dispatch = await ready;
    const result = dispatch(data.path, data.body);
    try {
      const [kind, content] = result.toJs();
      postMessage({kind, content});
    } finally {
      result.destroy();
    }
  } catch (error) {
    const message = error.message.match(/ValueError: ([^\n]+)/);
    postMessage({error: message?.[1] || 'Could not load this view. Check your connection and retry.'});
  }
};
