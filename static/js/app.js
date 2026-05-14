/**
 * FaceFolder — Single Page Application Logic
 */

// ─── State ───────────────────────────────────────────────────────────────────
const state = {
  currentView: 'landing',
  folderPath: '',
  imageCount: 0,
  clusters: [],
  stats: {},
  selectedCluster: null,
  theme: localStorage.getItem('ff-theme') || 'light',
  sseSource: null,
};

// ─── Init ─────────────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  applyTheme(state.theme);
  showView('landing');
  setupDragDrop();
});

// ─── Theme ────────────────────────────────────────────────────────────────────
function toggleTheme() {
  state.theme = state.theme === 'dark' ? 'light' : 'dark';
  localStorage.setItem('ff-theme', state.theme);
  applyTheme(state.theme);
}

function applyTheme(theme) {
  const html = document.documentElement;
  if (theme === 'dark') {
    html.classList.add('dark');
    document.getElementById('theme-icon-light').classList.remove('hidden');
    document.getElementById('theme-icon-dark').classList.add('hidden');
  } else {
    html.classList.remove('dark');
    document.getElementById('theme-icon-light').classList.add('hidden');
    document.getElementById('theme-icon-dark').classList.remove('hidden');
  }
}

// ─── View Management ─────────────────────────────────────────────────────────
function showView(viewName) {
  document.querySelectorAll('.view').forEach(v => v.classList.add('hidden'));
  const target = document.getElementById(`view-${viewName}`);
  if (target) {
    target.classList.remove('hidden');
    // Re-trigger animation
    target.style.animation = 'none';
    requestAnimationFrame(() => {
      target.style.animation = '';
    });
  }
  state.currentView = viewName;
  updateBreadcrumb(viewName);

  // View-specific init
  if (viewName === 'gallery') {
    loadGallery();
  } else if (viewName === 'export') {
    loadExportPreview();
  }
}

function updateBreadcrumb(viewName) {
  const nav = document.getElementById('breadcrumb');
  const crumbs = [];
  if (viewName !== 'landing') crumbs.push({ label: 'Home', action: "showView('landing')" });
  if (viewName === 'gallery' || viewName === 'detail' || viewName === 'export') {
    crumbs.push({ label: 'Gallery', action: "showView('gallery')" });
  }
  if (viewName === 'detail' && state.selectedCluster) {
    const name = state.selectedCluster.name || state.selectedCluster.id;
    crumbs.push({ label: name, action: null });
  }
  if (viewName === 'export') {
    crumbs.push({ label: 'Export', action: null });
  }

  if (crumbs.length === 0) {
    nav.classList.add('hidden');
    return;
  }
  nav.classList.remove('hidden');
  nav.innerHTML = crumbs.map((c, i) => {
    const sep = i > 0 ? '<span class="mx-1">/</span>' : '';
    if (c.action) {
      return `${sep}<button onclick="${c.action}" class="hover:text-brand-600 dark:hover:text-brand-400 transition-colors">${c.label}</button>`;
    }
    return `${sep}<span class="text-gray-700 dark:text-gray-200 font-medium">${c.label}</span>`;
  }).join('');
}

// ─── Drag & Drop setup ───────────────────────────────────────────────────────
function setupDragDrop() {
  const zone = document.getElementById('drop-zone');
  if (!zone) return;

  zone.addEventListener('dragover', e => {
    e.preventDefault();
    zone.classList.add('border-brand-500', 'bg-brand-50', 'dark:bg-brand-900/20');
  });
  zone.addEventListener('dragleave', () => {
    zone.classList.remove('border-brand-500', 'bg-brand-50', 'dark:bg-brand-900/20');
  });
  zone.addEventListener('drop', e => {
    e.preventDefault();
    zone.classList.remove('border-brand-500', 'bg-brand-50', 'dark:bg-brand-900/20');
    const items = e.dataTransfer.items;
    for (const item of items) {
      if (item.kind === 'file') {
        const file = item.getAsFile();
        // We can't get full folder path from drag-drop due to browser security
        // Prompt user to type path
        showToast('Drag-drop path detection is limited. Please paste the full folder path in the input.', 'info');
        break;
      }
    }
  });
}

// ─── Folder Validation ────────────────────────────────────────────────────────
async function validateFolder() {
  const pathInput = document.getElementById('folder-path-input');
  const folderPath = pathInput.value.trim();
  if (!folderPath) {
    showToast('Please enter a folder path', 'warning');
    return;
  }

  try {
    const res = await fetch('/api/upload-folder', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ folder_path: folderPath })
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || 'Error validating folder', 'error');
      return;
    }

    state.folderPath = data.folder_path;
    state.imageCount = data.image_count;

    // Show info box
    document.getElementById('folder-info-path').textContent = data.folder_path;
    document.getElementById('folder-info-count').textContent = `${data.image_count} images found`;
    document.getElementById('folder-info').classList.remove('hidden');

    // Enable start button
    const startBtn = document.getElementById('start-btn');
    startBtn.disabled = false;
    startBtn.textContent = `Analyze ${data.image_count} Photos`;

    showToast(`Found ${data.image_count} images`, 'success');
  } catch (err) {
    showToast('Network error: ' + err.message, 'error');
  }
}

// Allow pressing Enter in path input
document.addEventListener('DOMContentLoaded', () => {
  const pathInput = document.getElementById('folder-path-input');
  if (pathInput) {
    pathInput.addEventListener('keydown', e => {
      if (e.key === 'Enter') validateFolder();
    });
  }
});

// ─── Processing ───────────────────────────────────────────────────────────────
async function startProcessing() {
  if (!state.folderPath) {
    showToast('Please validate a folder first', 'warning');
    return;
  }

  const eps = parseFloat(document.getElementById('setting-eps').value) || 0.5;
  const minSamples = parseInt(document.getElementById('setting-min-samples').value) || 2;

  try {
    const res = await fetch('/api/process', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ folder_path: state.folderPath, eps, min_samples: minSamples })
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || 'Failed to start processing', 'error');
      return;
    }

    showView('processing');
    resetProgressUI();
    connectSSE();
  } catch (err) {
    showToast('Error: ' + err.message, 'error');
  }
}

function resetProgressUI() {
  document.getElementById('progress-bar').style.width = '0%';
  document.getElementById('progress-current').textContent = '0';
  document.getElementById('progress-total').textContent = '0';
  document.getElementById('progress-percent').textContent = '0';
  document.getElementById('progress-stage-label').textContent = 'Initializing...';
  document.getElementById('progress-message').textContent = 'Starting up the AI pipeline';

  // Reset stage dots
  ['scanning','detecting','embedding','clustering','done'].forEach(s => {
    const el = document.getElementById(`stage-${s}`);
    if (el) {
      el.classList.remove('active', 'done', 'error');
    }
  });
}

// ─── SSE Progress ─────────────────────────────────────────────────────────────
function connectSSE() {
  if (state.sseSource) {
    state.sseSource.close();
  }
  state.sseSource = new EventSource('/api/progress');
  state.sseSource.onmessage = (e) => {
    try {
      const event = JSON.parse(e.data);
      updateProgress(event);
    } catch (err) {
      console.error('SSE parse error:', err);
    }
  };
  state.sseSource.onerror = () => {
    // Try to reconnect after a moment
    setTimeout(() => {
      if (state.currentView === 'processing') connectSSE();
    }, 3000);
  };
}

const STAGE_ORDER = ['scanning', 'detecting', 'embedding', 'clustering', 'done'];
const STAGE_LABELS = {
  scanning: 'Scanning Images',
  detecting: 'Detecting Faces',
  embedding: 'Building Embeddings',
  clustering: 'Clustering Faces',
  done: 'Complete!',
  error: 'Error',
  heartbeat: 'Processing...',
  connected: 'Connected'
};

function updateProgress(event) {
  const { stage, current, total, message, percent } = event;

  if (stage === 'heartbeat' || stage === 'connected') return;

  // Update labels
  const stageLabel = STAGE_LABELS[stage] || stage;
  document.getElementById('progress-stage-label').textContent = stageLabel;
  if (message) document.getElementById('progress-message').textContent = message;

  // Update numbers
  if (total > 0) {
    document.getElementById('progress-current').textContent = current;
    document.getElementById('progress-total').textContent = total;
    document.getElementById('progress-percent').textContent = percent || 0;
    document.getElementById('progress-bar').style.width = (percent || 0) + '%';
  }

  // Update stage dots
  const stageIdx = STAGE_ORDER.indexOf(stage);
  STAGE_ORDER.forEach((s, i) => {
    const el = document.getElementById(`stage-${s}`);
    if (!el) return;
    el.classList.remove('active', 'done', 'error');
    if (i < stageIdx) el.classList.add('done');
    else if (i === stageIdx) el.classList.add('active');
  });

  if (stage === 'error') {
    const el = document.getElementById('stage-done');
    if (el) el.classList.add('error');
    showToast('Pipeline error. Check console for details.', 'error');
    if (state.sseSource) state.sseSource.close();
  }

  if (stage === 'done') {
    document.getElementById('progress-bar').style.width = '100%';
    document.getElementById('progress-percent').textContent = '100';
    STAGE_ORDER.forEach(s => {
      const el = document.getElementById(`stage-${s}`);
      if (el) { el.classList.remove('active', 'error'); el.classList.add('done'); }
    });
    if (state.sseSource) state.sseSource.close();
    setTimeout(() => {
      showView('gallery');
      showToast('Processing complete!', 'success');
    }, 800);
  }
}

// ─── Gallery ──────────────────────────────────────────────────────────────────
async function loadGallery() {
  try {
    const res = await fetch('/api/clusters');
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || 'Failed to load clusters', 'error');
      return;
    }
    state.clusters = data.clusters || [];
    state.stats = data.stats || {};
    renderStats(state.stats);
    renderClusterGallery(state.clusters);
  } catch (err) {
    showToast('Error loading gallery: ' + err.message, 'error');
  }
}

function renderStats(stats) {
  document.getElementById('stat-images').textContent = (stats.total_images ?? '—').toLocaleString();
  document.getElementById('stat-faces').textContent = (stats.total_faces ?? '—').toLocaleString();
  document.getElementById('stat-people').textContent = (stats.total_clusters ?? '—').toLocaleString();
  document.getElementById('stat-unknown').textContent = (stats.unknown_faces ?? '—').toLocaleString();
}

function renderClusterGallery(clusters) {
  const grid = document.getElementById('cluster-grid');
  grid.innerHTML = '';

  if (clusters.length === 0) {
    grid.innerHTML = `
      <div class="col-span-full text-center py-20 text-gray-400 dark:text-gray-600">
        <svg class="w-16 h-16 mx-auto mb-4 opacity-40" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1" d="M9.172 16.172a4 4 0 015.656 0M9 10h.01M15 10h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
        </svg>
        <p class="text-lg font-medium">No clusters found</p>
        <p class="text-sm mt-1">Try adjusting the DBSCAN settings or check your photo folder</p>
      </div>`;
    return;
  }

  clusters.forEach(cluster => {
    const card = document.createElement('div');
    card.className = `cluster-card${cluster.is_unknown ? ' unknown-card' : ''}`;
    card.dataset.clusterId = cluster.id;

    const displayName = cluster.name || (cluster.is_unknown ? 'Unknown' : `Person ${cluster.id}`);
    const thumbUrl = cluster.thumbnail ? `/static/${cluster.thumbnail}` : '';

    card.innerHTML = `
      <img class="thumb" src="${thumbUrl}" alt="${displayName}"
        onerror="this.src='data:image/svg+xml,<svg xmlns=\\'http://www.w3.org/2000/svg\\' width=\\'200\\' height=\\'200\\'><rect fill=\\'%23e2e8f0\\' width=\\'200\\' height=\\'200\\'/><text x=\\'50%\\' y=\\'50%\\' font-size=\\'60\\' text-anchor=\\'middle\\' dominant-baseline=\\'middle\\' fill=\\'%2394a3b8\\'>?</text></svg>'" />
      <div class="card-body">
        <div class="card-name">${escapeHtml(displayName)}</div>
        <div class="card-meta">${cluster.size} photo${cluster.size !== 1 ? 's' : ''} &bull; ${cluster.face_count} face${cluster.face_count !== 1 ? 's' : ''}</div>
      </div>`;

    card.addEventListener('click', () => openClusterDetail(cluster.id));
    grid.appendChild(card);
  });
}

// ─── Cluster Detail ───────────────────────────────────────────────────────────
async function openClusterDetail(clusterId) {
  try {
    const res = await fetch(`/api/cluster/${clusterId}`);
    const cluster = await res.json();
    if (!res.ok) {
      showToast(cluster.error || 'Failed to load cluster', 'error');
      return;
    }
    state.selectedCluster = cluster;
    renderClusterDetail(cluster);
    showView('detail');
  } catch (err) {
    showToast('Error: ' + err.message, 'error');
  }
}

function renderClusterDetail(cluster) {
  const displayName = cluster.name || (cluster.is_unknown ? 'Unknown Faces' : `Person ${cluster.id}`);
  document.getElementById('detail-name-display').textContent = displayName;
  document.getElementById('detail-subtitle').textContent =
    `${cluster.size} photos · ${cluster.face_count} face detections`;

  const thumb = document.getElementById('detail-thumb');
  thumb.src = cluster.thumbnail ? `/static/${cluster.thumbnail}` : '';

  document.getElementById('name-input').value = cluster.name || '';
  document.getElementById('name-editor').classList.add('hidden');

  const grid = document.getElementById('detail-photo-grid');
  grid.innerHTML = '';

  (cluster.images || []).forEach(imgData => {
    const wrapper = document.createElement('div');
    wrapper.className = 'photo-wrapper aspect-square';

    const img = document.createElement('img');
    img.src = `/api/photo-thumb/${imgData.id}`;
    img.alt = imgData.path.split('/').pop();
    img.loading = 'lazy';
    img.onerror = () => { img.src = ''; };

    wrapper.appendChild(img);

    // Confidence badge
    if (imgData.faces && imgData.faces.length > 0) {
      const badge = document.createElement('div');
      badge.className = 'confidence-badge';
      const avgConf = imgData.faces.reduce((s, f) => s + (f.confidence || 0), 0) / imgData.faces.length;
      badge.textContent = `${Math.round(avgConf * 100)}%`;
      wrapper.appendChild(badge);
    }

    // Click to open lightbox with full photo
    wrapper.addEventListener('click', () => openLightbox(`/api/photo/${imgData.id}`));

    grid.appendChild(wrapper);
  });
}

// ─── Name Editing ──────────────────────────────────────────────────────────────
function startEditName() {
  document.getElementById('name-editor').classList.remove('hidden');
  document.getElementById('name-input').focus();
}

function cancelEditName() {
  document.getElementById('name-editor').classList.add('hidden');
}

async function saveName() {
  if (!state.selectedCluster) return;
  const name = document.getElementById('name-input').value.trim();
  const clusterId = state.selectedCluster.id;

  try {
    const res = await fetch(`/api/cluster/${clusterId}/name`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name })
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || 'Failed to save name', 'error');
      return;
    }
    state.selectedCluster.name = name;
    const displayName = name || `Person ${clusterId}`;
    document.getElementById('detail-name-display').textContent = displayName;
    document.getElementById('name-editor').classList.add('hidden');

    // Update in state.clusters
    const clusterRef = state.clusters.find(c => c.id === clusterId);
    if (clusterRef) clusterRef.name = name;

    showToast(`Name updated to "${displayName}"`, 'success');
  } catch (err) {
    showToast('Error: ' + err.message, 'error');
  }
}

// Allow Enter to save name
document.addEventListener('DOMContentLoaded', () => {
  const ni = document.getElementById('name-input');
  if (ni) ni.addEventListener('keydown', e => { if (e.key === 'Enter') saveName(); });
});

// ─── Merge ────────────────────────────────────────────────────────────────────
function openMergeModal() {
  if (!state.selectedCluster) return;
  const modal = document.getElementById('merge-modal');
  const list = document.getElementById('merge-target-list');
  list.innerHTML = '';

  const targets = state.clusters.filter(c => c.id !== state.selectedCluster.id && !c.is_unknown);
  if (targets.length === 0) {
    list.innerHTML = '<p class="text-sm text-gray-400 text-center py-4">No other clusters to merge into</p>';
  } else {
    targets.forEach(cluster => {
      const item = document.createElement('div');
      item.className = 'merge-target-item';
      const name = cluster.name || `Person ${cluster.id}`;
      item.innerHTML = `
        <img src="${cluster.thumbnail ? `/static/${cluster.thumbnail}` : ''}" alt="${escapeHtml(name)}"
          onerror="this.style.display='none'" />
        <div class="flex-1 min-w-0">
          <div class="font-medium text-sm truncate">${escapeHtml(name)}</div>
          <div class="text-xs text-gray-500">${cluster.size} photos</div>
        </div>
        <svg class="w-4 h-4 text-gray-400 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"/>
        </svg>`;
      item.addEventListener('click', () => doMerge(state.selectedCluster.id, cluster.id, name));
      list.appendChild(item);
    });
  }

  modal.classList.remove('hidden');
  modal.classList.add('flex');
}

function closeMergeModal() {
  const modal = document.getElementById('merge-modal');
  modal.classList.add('hidden');
  modal.classList.remove('flex');
}

async function doMerge(sourceId, targetId, targetName) {
  try {
    const res = await fetch('/api/cluster/merge', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source_id: sourceId, target_id: targetId })
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || 'Merge failed', 'error');
      return;
    }
    closeMergeModal();
    showToast(`Merged into "${targetName}"`, 'success');
    // Remove source from local state
    state.clusters = state.clusters.filter(c => c.id !== sourceId);
    showView('gallery');
  } catch (err) {
    showToast('Error: ' + err.message, 'error');
  }
}

// ─── Ignore Cluster ───────────────────────────────────────────────────────────
async function ignoreCurrentCluster() {
  if (!state.selectedCluster) return;
  const clusterId = state.selectedCluster.id;

  try {
    const res = await fetch(`/api/cluster/${clusterId}`, { method: 'DELETE' });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || 'Failed to ignore cluster', 'error');
      return;
    }
    state.clusters = state.clusters.filter(c => c.id !== clusterId);
    showToast('Cluster ignored', 'info');
    showView('gallery');
  } catch (err) {
    showToast('Error: ' + err.message, 'error');
  }
}

// ─── Export ───────────────────────────────────────────────────────────────────
function loadExportPreview() {
  const list = document.getElementById('export-folder-list');
  list.innerHTML = '';
  const active = state.clusters.filter(c => !c.is_unknown);

  if (active.length === 0) {
    list.innerHTML = '<p class="text-sm text-gray-400">No clusters to export</p>';
    return;
  }

  active.forEach(cluster => {
    const name = cluster.name || `Person_${cluster.id}`;
    const item = document.createElement('div');
    item.className = 'export-folder-item';
    item.innerHTML = `
      <span class="export-folder-name">${escapeHtml(name)}/</span>
      <span class="export-folder-count">${cluster.size} photo${cluster.size !== 1 ? 's' : ''}</span>`;
    list.appendChild(item);
  });
}

async function exportFolders() {
  const outputPath = document.getElementById('export-path-input').value.trim();
  if (!outputPath) {
    showToast('Please enter an output directory path', 'warning');
    return;
  }

  try {
    const res = await fetch('/api/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ output_path: outputPath })
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || 'Export failed', 'error');
      return;
    }

    document.getElementById('export-result').classList.remove('hidden');
    document.getElementById('export-result-title').textContent =
      `Exported ${data.total_photos} photos into ${data.folders_created} folder${data.folders_created !== 1 ? 's' : ''}`;
    document.getElementById('export-result-detail').textContent =
      `Saved to: ${data.output_path}`;

    showToast(`Export complete! ${data.total_photos} photos exported.`, 'success');
  } catch (err) {
    showToast('Error: ' + err.message, 'error');
  }
}

async function exportReport() {
  const outputPath = document.getElementById('export-path-input').value.trim() || '~';
  try {
    const res = await fetch('/api/export-report', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ output_path: outputPath })
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || 'Report failed', 'error');
      return;
    }
    showToast(`Report saved to: ${data.report_path}`, 'success');
  } catch (err) {
    showToast('Error: ' + err.message, 'error');
  }
}

// ─── AI Name Suggestions ──────────────────────────────────────────────────────
async function suggestNames() {
  if (state.clusters.length === 0) {
    showToast('No clusters to name', 'warning');
    return;
  }

  showToast('Asking Claude for name suggestions...', 'info');

  const clustersInfo = state.clusters.filter(c => !c.is_unknown).map(c => ({
    id: c.id,
    size: c.size,
    face_count: c.face_count
  }));

  try {
    const res = await fetch('/api/suggest-names', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ clusters: clustersInfo })
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || 'AI suggestion failed', 'error');
      return;
    }
    if (data.success && data.suggestions) {
      // Apply suggestions
      let applied = 0;
      for (const s of data.suggestions) {
        const cluster = state.clusters.find(c => c.id === s.cluster_id);
        if (cluster && s.suggested_name) {
          cluster.name = s.suggested_name;
          // Also persist to server
          await fetch(`/api/cluster/${s.cluster_id}/name`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: s.suggested_name })
          });
          applied++;
        }
      }
      renderClusterGallery(state.clusters);
      showToast(`Applied ${applied} AI name suggestions!`, 'success');
    } else {
      showToast('Could not get suggestions. Is ANTHROPIC_API_KEY set?', 'warning');
    }
  } catch (err) {
    showToast('Error: ' + err.message, 'error');
  }
}

// ─── Lightbox ─────────────────────────────────────────────────────────────────
function openLightbox(src) {
  const lb = document.getElementById('lightbox');
  const img = document.getElementById('lightbox-img');
  img.src = src;
  lb.classList.remove('hidden');
  lb.classList.add('flex');
  document.body.style.overflow = 'hidden';
}

function closeLightbox() {
  const lb = document.getElementById('lightbox');
  lb.classList.add('hidden');
  lb.classList.remove('flex');
  document.body.style.overflow = '';
}

// Keyboard shortcuts
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    closeLightbox();
    closeMergeModal();
  }
});

// ─── Toast Notifications ──────────────────────────────────────────────────────
function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');

  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;

  const icons = {
    success: '<svg class="w-5 h-5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/></svg>',
    error: '<svg class="w-5 h-5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg>',
    warning: '<svg class="w-5 h-5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/></svg>',
    info: '<svg class="w-5 h-5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>',
  };

  toast.innerHTML = `${icons[type] || icons.info}<span class="flex-1">${escapeHtml(message)}</span>`;
  container.appendChild(toast);

  // Auto-remove after 4s
  const timeout = setTimeout(() => {
    toast.classList.add('toast-fade-out');
    setTimeout(() => toast.remove(), 400);
  }, 4000);

  // Click to dismiss
  toast.addEventListener('click', () => {
    clearTimeout(timeout);
    toast.classList.add('toast-fade-out');
    setTimeout(() => toast.remove(), 400);
  });
}

// ─── Utilities ────────────────────────────────────────────────────────────────
function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}
