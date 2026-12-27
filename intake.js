function initIntake() {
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
  // Only show the media/capacity inputs relevant to the selected architecture.
  const media = form.elements.drive_media;
  const arch = form.elements.storage_arch;
  const mode = form.elements.capacity_mode;
  const hint = document.getElementById('media-hint');
  const mediaSets = {
    nvme: '0.96, 1.6, 1.92, 3.2, 3.84, 6.4, 7.68, 12.8, 15.36, 30.72, 61.44, 122.88, 245.76',
    sas_ssd: '0.96, 1.6, 1.92, 3.2, 3.84, 6.4, 7.68, 12.8, 15.36, 30.72',
    sata_ssd: '0.48, 0.96, 1.92, 3.84, 7.68',
    nl_sas: '2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 24',
    sata_hdd: '2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 24',
    sas_10k: '0.3, 0.6, 1.2, 1.8, 2.4',
    sas_15k: '0.3, 0.6, 0.9'
  };
  function fieldVisibility(name, show) {
    const control = form.elements[name];
    control.closest('label').hidden = !show;
    control.disabled = !show;
  }
  function refreshStorage() {
    const hybrid = arch.value === 'hybrid';
    const allowed = arch.value === 'nvme' ? ['auto','nvme'] : hybrid ? ['auto','sas_ssd','sata_ssd'] : Object.keys(mediaSets).concat('auto');
    [...media.options].forEach(option => option.disabled = !allowed.includes(option.value));
    if (!allowed.includes(media.value)) media.value = 'auto';
    fieldVisibility('drive_sizes', mode.value === 'drives');
    fieldVisibility('cold_drive_sizes', mode.value === 'drives' && hybrid);
    fieldVisibility('capacity_target', ['raw','usable'].includes(mode.value));
    fieldVisibility('flash_percent', hybrid);
    fieldVisibility('drive_bays', arch.value === 'internal');
    const selected = media.value === 'auto' ? (arch.value === 'nvme' ? 'nvme' : hybrid ? 'sas_ssd' : (form.elements.ai.value === 'yes' || ['ai','database'].includes(form.elements.workload.value) ? 'nvme' : 'sas_ssd')) : media.value;
    hint.textContent = 'Published primary drive sizes (TB): ' + mediaSets[selected] + (hybrid ? '. Independent capacity tier: ' + mediaSets[selected === 'sata_ssd' ? 'sata_hdd' : 'nl_sas'] : '');
  }
  form.addEventListener('change', refreshStorage);
  refreshStorage();
}
if (!document.getElementById("workspace")) initIntake();
