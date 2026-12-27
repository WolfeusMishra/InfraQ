function initDesigner() {
  // Native browser drag-and-drop sends rack placement to the Python validator.
  const form = document.querySelector('#drag-form');
  document.querySelectorAll('[data-rack]').forEach(rack => {
    rack.addEventListener('dragstart', event => {
      event.dataTransfer.setData('text/plain', rack.dataset.rack);
      event.dataTransfer.effectAllowed = 'move';
    });
  });
  document.querySelectorAll('.floor-cell.empty').forEach(cell => {
    cell.addEventListener('dragover', event => {
      event.preventDefault();
      cell.classList.add('drop-target');
    });
    cell.addEventListener('dragleave', () => cell.classList.remove('drop-target'));
    cell.addEventListener('drop', event => {
      event.preventDefault();
      form.elements.namedItem('rack').value = event.dataTransfer.getData('text/plain');
      form.elements.namedItem('x').value = cell.dataset.x;
      form.elements.namedItem('y').value = cell.dataset.y;
      form.requestSubmit();
    });
  });
  document.querySelectorAll('.installed').forEach(device => {
    device.addEventListener('click', () => {
      const details = document.querySelector(device.hash);
      if (details) details.open = true;
    });
  });
}
if (!document.getElementById("workspace")) initDesigner();
