/* ═══════════════════════════════════════════════════════
   Manage — 知识库管理 (仪表盘/文档表格/批量操作/上传进度)
   ═══════════════════════════════════════════════════════ */

const ManageState = {
  currentKbId: null,
  selectedDocs: new Set(),
  sortField: 'created_at',
  sortDir: 'desc',
  statusFilter: 'all',
};

const Manage = {
  _bound: false,

  /* ─── Init ──────────────────────────── */
  async init() {
    await this._loadStats();
    await this._loadKbList();
    if (!this._bound) {
      this._bindEvents();
      this._bound = true;
    }
  },

  /* ─── Dashboard Stats ──────────────── */
  async _loadStats() {
    try {
      const allKbs = await kbs.list();
      const kbCount = allKbs.length;
      const docCount = allKbs.reduce((s, k) => s + (k.document_count || 0), 0);

      // Chat count – fetch from all KBs' sessions
      let chatCount = 0;
      try {
        for (const kb of allKbs) {
          const slist = await sessions.list(kb.id).catch(() => []);
          chatCount += slist.length;
        }
      } catch { /* ignore */ }

      // Storage: rough estimate (assuming 512-dim vectors, ~2KB per doc)
      const storageMB = ((docCount * 2) / 1024).toFixed(1);

      this._animateStat('stat-kb-count', kbCount);
      this._animateStat('stat-doc-count', docCount);
      this._animateStat('stat-chat-count', chatCount);
      document.getElementById('stat-storage').textContent = storageMB + ' MB';
    } catch (err) {
      if (err.status === 401) { clearToken(); Router.navigate('auth'); }
    }
  },

  _animateStat(id, target) {
    const el = document.getElementById(id);
    if (!el) return;
    const start = parseInt(el.textContent) || 0;
    if (start === target) { el.textContent = target; return; }
    const duration = 600;
    const step = Math.max(1, Math.ceil(Math.abs(target - start) / 30));
    let current = start;
    const timer = setInterval(() => {
      current += step * (target > start ? 1 : -1);
      if ((target > start && current >= target) || (target < start && current <= target)) {
        current = target;
        clearInterval(timer);
      }
      el.textContent = current;
    }, duration / 30);
  },

  /* ─── KB List ───────────────────────── */
  async _loadKbList() {
    const container = document.getElementById('kb-list');
    if (!container) return;

    try {
      const list = await kbs.list();
      if (!list.length) {
        container.innerHTML = '<div class="empty-state"><svg viewBox="0 0 80 80" fill="none"><rect x="10" y="15" width="60" height="45" rx="6" stroke="currentColor" stroke-width="2"/><path d="M20 44h40M20 35h30M20 53h20" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg><h4>还没有知识库</h4><p>在上面创建一个知识库，然后上传文档</p></div>';
        return;
      }
      container.innerHTML = list.map(kb => `
        <div class="kb-card card" data-id="${kb.id}">
          <div class="kb-info" style="flex:1">
            <div class="kb-name" style="font-weight:600">📚 ${this._escape(kb.name)}</div>
            <div class="kb-meta" style="font-size:.85em;color:var(--text-secondary);margin-top:2px">
              ${kb.description || '无描述'} · ${kb.document_count || 0} 个文档
            </div>
          </div>
          <div class="kb-actions" style="display:flex;gap:8px">
            <button class="btn btn-primary btn-sm" data-action="details" data-id="${kb.id}">📄 文档</button>
            <button class="btn btn-secondary btn-sm" data-action="delete" data-id="${kb.id}">删除</button>
          </div>
        </div>
      `).join('');

      container.querySelectorAll('[data-action]').forEach(btn => {
        btn.addEventListener('click', async e => {
          e.stopPropagation();
          const id = parseInt(btn.dataset.id);
          if (btn.dataset.action === 'details') await this._showDetails(id);
          if (btn.dataset.action === 'delete') await this._deleteKb(id);
        });
      });
    } catch (err) {
      if (err.status === 401) { clearToken(); Router.navigate('auth'); }
    }
  },

  async _createKb() {
    const nameEl = document.getElementById('new-kb-name');
    const descEl = document.getElementById('new-kb-desc');
    const name = nameEl.value.trim();
    if (!name) return toast('请输入知识库名称', 'error');

    try {
      await kbs.create({ name, description: descEl.value.trim() || null });
      nameEl.value = '';
      descEl.value = '';
      toast('知识库创建成功');
      await this._loadKbList();
      await this._loadStats();
    } catch (err) { toast(err.message, 'error'); }
  },

  async _deleteKb(id) {
    if (!confirm('删除知识库将同时删除所有文档和向量数据，确定继续？')) return;
    try {
      await kbs.delete(id);
      toast('知识库已删除');
      // Hide detail area if this KB was selected
      if (ManageState.currentKbId === id) {
        ManageState.currentKbId = null;
        document.getElementById('kb-detail-area').classList.add('hidden');
      }
      await this._loadKbList();
      await this._loadStats();
    } catch (err) { toast(err.message, 'error'); }
  },

  /* ─── Document Details ──────────────── */
  async _showDetails(kbId) {
    ManageState.currentKbId = kbId;
    ManageState.selectedDocs.clear();

    try {
      const kb = await kbs.get(kbId);
      document.getElementById('detail-kb-name').textContent = kb.name;
      document.getElementById('kb-detail-area').classList.remove('hidden');
      document.getElementById('upload-area').dataset.kbId = kbId;
      await this._loadDocTable(kbId);
    } catch (err) { toast(err.message, 'error'); }
  },

  async _loadDocTable(kbId) {
    const tbody = document.getElementById('doc-table-body');
    if (!tbody) return;

    try {
      let list = await docs.list(kbId);

      // Filter by status
      if (ManageState.statusFilter !== 'all') {
        list = list.filter(d => d.status === ManageState.statusFilter);
      }

      // Sort
      list.sort((a, b) => {
        const valA = a[ManageState.sortField] || '';
        const valB = b[ManageState.sortField] || '';
        const cmp = typeof valA === 'string' ? valA.localeCompare(valB) : valA - valB;
        return ManageState.sortDir === 'asc' ? cmp : -cmp;
      });

      if (!list.length) {
        tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;padding:32px;color:var(--text-tertiary)">暂无文档</td></tr>';
        return;
      }

      const statusMap = {
        uploaded: '待处理', processing: '处理中', completed: '已入库', failed: '失败',
      };

      tbody.innerHTML = list.map(d => `
        <tr class="${ManageState.selectedDocs.has(d.id) ? 'selected' : ''}" data-doc-id="${d.id}">
          <td class="col-checkbox">
            <input type="checkbox" ${ManageState.selectedDocs.has(d.id) ? 'checked' : ''}>
          </td>
          <td>
            <div class="doc-name-cell">
              <span class="doc-icon">${this._fileIcon(d.file_type)}</span>
              <span>${this._escape(d.filename)}</span>
            </div>
          </td>
          <td data-label="类型">${d.file_type || '?'}</td>
          <td data-label="状态">
            <span class="badge badge-${d.status}">
              <span class="dot dot-${d.status}"></span>
              ${statusMap[d.status] || d.status}
            </span>
          </td>
          <td data-label="时间">${new Date(d.created_at).toLocaleString('zh-CN')}</td>
          <td class="col-actions">
            <button class="btn btn-ghost btn-xs btn-danger" data-action="delete-doc" data-id="${d.id}">🗑</button>
          </td>
        </tr>
      `).join('');

      // Bind checkboxes
      tbody.querySelectorAll('input[type="checkbox"]').forEach(cb => {
        cb.addEventListener('change', e => {
          e.stopPropagation();
          const docId = parseInt(cb.closest('tr').dataset.docId);
          if (cb.checked) ManageState.selectedDocs.add(docId);
          else ManageState.selectedDocs.delete(docId);
          this._updateBatchBar();
        });
      });

      // Bind row click to toggle
      tbody.querySelectorAll('tr').forEach(tr => {
        tr.addEventListener('click', e => {
          if (e.target.tagName === 'BUTTON' || e.target.closest('button')) return;
          const cb = tr.querySelector('input[type="checkbox"]');
          if (cb) { cb.checked = !cb.checked; cb.dispatchEvent(new Event('change')); }
        });
      });

      // Bind delete buttons
      tbody.querySelectorAll('[data-action="delete-doc"]').forEach(btn => {
        btn.addEventListener('click', async e => {
          e.stopPropagation();
          await this._deleteDoc(kbId, parseInt(btn.dataset.id));
        });
      });

      this._updateBatchBar();
      this._updateSortIndicators();
    } catch (err) { toast(err.message, 'error'); }
  },

  async _deleteDoc(kbId, docId) {
    if (!confirm('确定删除此文档？')) return;
    try {
      await docs.delete(kbId, docId);
      toast('文档已删除');
      await this._loadDocTable(kbId);
      await this._loadStats();
    } catch (err) { toast(err.message, 'error'); }
  },

  async _batchDelete() {
    if (!ManageState.currentKbId || !ManageState.selectedDocs.size) return;
    const count = ManageState.selectedDocs.size;
    if (!confirm(`确定删除选中的 ${count} 个文档？此操作不可撤销。`)) return;

    const kbId = ManageState.currentKbId;
    const ids = [...ManageState.selectedDocs];

    try {
      const res = await docs.batchDelete(kbId, ids);
      toast(res.failed > 0 ? `${res.deleted} 个已删除，${res.failed} 个失败` : `${res.deleted} 个文档已删除`);
    } catch (err) {
      // 后端批量接口不可用时回退为逐条删除
      for (const docId of ids) {
        await docs.delete(kbId, docId);
      }
      toast(`${ids.length} 个文档已删除`);
    }
    ManageState.selectedDocs.clear();
    await this._loadDocTable(kbId);
    await this._loadStats();
  },

  _updateBatchBar() {
    const bar = document.getElementById('batch-bar');
    if (!bar) return;
    const count = ManageState.selectedDocs.size;
    if (count > 0) {
      bar.classList.remove('hidden');
      bar.querySelector('.selected-count').textContent = `已选 ${count} 项`;
    } else {
      bar.classList.add('hidden');
    }
  },

  /* ─── Sorting ───────────────────────── */
  _handleSort(field) {
    if (ManageState.sortField === field) {
      ManageState.sortDir = ManageState.sortDir === 'asc' ? 'desc' : 'asc';
    } else {
      ManageState.sortField = field;
      ManageState.sortDir = 'asc';
    }
    if (ManageState.currentKbId) this._loadDocTable(ManageState.currentKbId);
  },

  _updateSortIndicators() {
    document.querySelectorAll('.doc-table th[data-sort]').forEach(th => {
      const field = th.dataset.sort;
      const arrow = th.querySelector('.sort-arrow');
      if (arrow) {
        if (field === ManageState.sortField) {
          arrow.textContent = ManageState.sortDir === 'asc' ? '▲' : '▼';
          arrow.style.color = 'var(--accent)';
        } else {
          arrow.textContent = '⇅';
          arrow.style.color = '';
        }
      }
    });
  },

  /* ─── Upload ────────────────────────── */
  async _uploadFiles(files) {
    const kbId = parseInt(document.getElementById('upload-area')?.dataset.kbId);
    if (!kbId) return toast('请先选择知识库', 'error');
    if (!files || !files.length) return;

    const progressEl = document.getElementById('upload-progress');
    const progressFill = document.getElementById('upload-progress-fill');
    const progressLabel = document.getElementById('upload-progress-label');

    for (const file of files) {
      try {
        if (progressEl) progressEl.classList.add('show');
        await docs.upload(kbId, file, ({ percent }) => {
          if (progressFill) progressFill.style.width = percent + '%';
          if (progressLabel) progressLabel.textContent = `${file.name} — ${percent}%`;
        });
        toast(`${file.name} 上传成功，正在后台处理…`);
      } catch (err) {
        toast(`${file.name}: ${err.message}`, 'error');
      }
    }

    // Reset
    if (progressEl) progressEl.classList.remove('show');
    if (progressFill) progressFill.style.width = '0%';

    await this._pollUntilProcessed(kbId);
    await this._loadDocTable(kbId);
    await this._loadStats();
  },

  /* 上传后轮询文档处理状态（最长 90 秒） */
  async _pollUntilProcessed(kbId, timeoutMs = 90000) {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      const list = await docs.list(kbId);
      const pending = list.filter(d => d.status === 'uploaded' || d.status === 'processing');
      if (!pending.length) return;
      await new Promise(resolve => setTimeout(resolve, 2000));
    }
  },

  /* ─── Helpers ───────────────────────── */
  _fileIcon(type) {
    const icons = { pdf: '📕', docx: '📘', doc: '📘', md: '📝', txt: '📄' };
    return icons[(type || '').toLowerCase()] || '📄';
  },

  _escape(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  },

  /* ─── Events ────────────────────────── */
  _bindEvents() {
    // Create KB
    document.getElementById('btn-create-kb')?.addEventListener('click', () => Manage._createKb());

    // Upload
    const uploadArea = document.getElementById('upload-area');
    const fileInput = document.getElementById('file-input');
    if (uploadArea && fileInput) {
      uploadArea.addEventListener('click', () => fileInput.click());
      fileInput.addEventListener('change', e => { Manage._uploadFiles(e.target.files); e.target.value = ''; });

      // Drag & drop
      uploadArea.addEventListener('dragover', e => { e.preventDefault(); uploadArea.classList.add('dragover'); });
      uploadArea.addEventListener('dragleave', () => uploadArea.classList.remove('dragover'));
      uploadArea.addEventListener('drop', e => {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
        Manage._uploadFiles(e.dataTransfer.files);
      });
    }

    // Batch delete
    document.getElementById('btn-batch-delete')?.addEventListener('click', () => Manage._batchDelete());

    // Clear selection
    document.getElementById('btn-clear-selection')?.addEventListener('click', () => {
      ManageState.selectedDocs.clear();
      if (ManageState.currentKbId) Manage._loadDocTable(ManageState.currentKbId);
    });

    // Status filter
    document.getElementById('doc-status-filter')?.addEventListener('change', e => {
      ManageState.statusFilter = e.target.value;
      if (ManageState.currentKbId) Manage._loadDocTable(ManageState.currentKbId);
    });

    // Sort headers
    document.querySelectorAll('.doc-table th[data-sort]').forEach(th => {
      th.addEventListener('click', () => Manage._handleSort(th.dataset.sort));
    });
  }
};
