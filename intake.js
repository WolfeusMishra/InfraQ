const form = document.querySelector('form');
function refresh() {
  const ai = form.elements.ai.value === 'yes' || form.elements.workload.value === 'ai';
  const existing = form.elements.project.value === 'upgrade';
  for (const [id, visible] of [['ai-inputs', ai], ['existing-inputs', existing], ['proposed-inputs', !existing]]) {
    const section = document.getElementById(id);
    section.hidden = !visible;
    section.querySelectorAll('input, select').forEach(control => control.disabled = !visible);
  }
  form.elements.gpus_per_node.disabled = !ai || form.elements.cluster.value !== 'yes';
}
form.addEventListener('change', refresh);
refresh();
