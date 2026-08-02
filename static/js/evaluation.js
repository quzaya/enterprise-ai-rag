/* ═══════════════════════════════════════════════════════
   Evaluation — 评测仪表盘 JS 逻辑
   ═══════════════════════════════════════════════════════ */

const EvalPage = {
  _currentKbId: null,
  _currentDsId: null,
  _pollTimer: null,
  _pollTaskId: null,
  _bound: false,

  async init() {
    if (this._bound) return;
    this._bound = true;

    // KB select change handler
    const kbSelect = document.getElementById('eval-kb-select');
    kbSelect?.addEventListener('change', () => this._onKbChange());

    // Source toggle
    const srcSelect = document.getElementById('new-ds-source');
    srcSelect?.addEventListener('change', () => this._toggleSource());

    // Create dataset
    document.getElementById('btn-create-ds')?.addEventListener('click', () => this._createDataset());

    // Close report
    document.getElementById('btn-close-report')?.addEventListener('click', () => {
      document.getElementById('eval-report-area').classList.add('hidden');
    });

    // Back buttons
    document.getElementById('btn-eval-back-chat')?.addEventListener('click', async e => {
      e.preventDefault();
      Router.navigate('chat');
      if (typeof Chat !== 'undefined') await Chat.refresh();
    });
    document.getElementById('btn-eval-back-manage')?.addEventListener('click', async e => {
      e.preventDefault();
      Router.navigate('manage');
      if (typeof Manage !== 'undefined') await Manage.init();
    });
    document.getElementById('btn-logout3')?.addEventListener('click', () => {
      clearToken();
      Router.navigate('auth');
    });

    // Theme toggle
    document.querySelector('#page-eval .theme-toggle')?.addEventListener('click', () => Theme.toggle());
  },

  _getToken() {
    return getToken();
  },

  _headers() {
    return {
      'Authorization': `Bearer ${this._getToken()}`,
      'Content-Type': 'application/json',
    };
  },

  async onShow() {
    document.getElementById('eval-report-area').classList.add('hidden');
    await this._loadKbList();
  },

  onHide() {
    this._stopPolling();
  },

  // ─── KB List ────────────────────────

  async _loadKbList() {
    const sel = document.getElementById('eval-kb-select');
    if (!sel) return;
    try {
      const resp = await fetch('/api/v1/knowledge-bases', { headers: this._headers() });
      if (!resp.ok) {
        console.error('Load KB list failed:', resp.status);
        sel.innerHTML = '<option value="">— 加载失败，请刷新重试 —</option>';
        return;
      }
      const kbs = await resp.json();

      sel.innerHTML = '<option value="">— 请选择知识库 —</option>';
      kbs.forEach(kb => {
        sel.innerHTML += `<option value="${kb.id}">${kb.name} (${kb.document_count || 0} 篇文档)</option>`;
      });
    } catch (e) {
      console.error('Load KB list failed:', e);
      sel.innerHTML = '<option value="">— 加载失败，请刷新重试 —</option>';
    }
  },

  async _onKbChange() {
    this._currentKbId = parseInt(document.getElementById('eval-kb-select').value) || null;
    this._stopPolling();
    document.getElementById('eval-report-area').classList.add('hidden');

    if (!this._currentKbId) {
      document.getElementById('eval-stats').style.display = 'none';
      document.getElementById('eval-trend').style.display = 'none';
      document.getElementById('eval-kb-name-display').textContent = '请先在左侧选择知识库';
      document.getElementById('eval-ds-list').innerHTML = '<div class="empty-state" style="padding:20px"><p>暂无数据集</p></div>';
      document.getElementById('eval-task-list').innerHTML = '<div class="empty-state" style="padding:20px"><p>暂无评测记录</p></div>';
      return;
    }

    document.getElementById('eval-kb-name-display').textContent = '加载中…';
    await this._loadDashboard();
    await this._loadDatasets();
    await this._loadTasks();
  },

  // ─── Dashboard ──────────────────────

  async _loadDashboard() {
    try {
      const resp = await fetch(`/api/v1/eval/kb/${this._currentKbId}/dashboard`, {
        headers: this._headers(),
      });
      if (!resp.ok) throw new Error('Load dashboard failed');
      const data = await resp.json();

      document.getElementById('eval-kb-name-display').textContent = data.kb_name || '';

      const stats = document.getElementById('eval-stats');
      const trend = document.getElementById('eval-trend');

      if (data.latest_metrics) {
        stats.style.display = '';
        const m = data.latest_metrics;
        this._setStat('eval-overall', m.overall_score);
        this._setStat('eval-faithfulness', m.avg_faithfulness);
        this._setStat('eval-relevancy', m.avg_answer_relevancy);
        this._setStat('eval-precision', m.avg_context_precision);

        // Trend
        if (data.trend && data.trend.overall_change != null) {
          trend.style.display = '';
          const ch = data.trend.overall_change;
          const icon = ch > 0 ? '📈' : ch < 0 ? '📉' : '➡';
          const color = ch > 0 ? 'var(--success)' : ch < 0 ? 'var(--danger)' : 'var(--text-secondary)';
          const sign = ch > 0 ? '+' : '';
          trend.innerHTML = `<span style="font-weight:600">评测趋势：</span>${icon} 综合评分变化 <span style="color:${color};font-weight:600">${sign}${ch.toFixed(3)}</span>（对比上次评测）`;
        } else {
          trend.style.display = 'none';
        }
      } else {
        stats.style.display = 'none';
        trend.style.display = 'none';
      }
    } catch (e) {
      console.error('Dashboard load failed:', e);
      document.getElementById('eval-stats').style.display = 'none';
      document.getElementById('eval-trend').style.display = 'none';
    }
  },

  _setStat(id, val) {
    const el = document.getElementById(id);
    if (val != null && val !== undefined) {
      el.textContent = (val * 100).toFixed(1) + '%';
      // Color coding
      if (val >= 0.80) el.style.color = 'var(--success)';
      else if (val >= 0.60) el.style.color = 'var(--warning)';
      else el.style.color = 'var(--danger)';
    } else {
      el.textContent = '—';
      el.style.color = 'var(--text-secondary)';
    }
  },

  // ─── Source Toggle ──────────────────

  _toggleSource() {
    const src = document.getElementById('new-ds-source').value;
    const countGroup = document.getElementById('ds-count-group');
    const itemsGroup = document.getElementById('ds-items-group');

    if (src === 'ai_generated') {
      countGroup.style.display = '';
      itemsGroup.style.display = 'none';
    } else {
      countGroup.style.display = 'none';
      itemsGroup.style.display = '';
    }
  },

  // ─── Dataset CRUD ───────────────────

  async _loadDatasets() {
    if (!this._currentKbId) return;
    try {
      const resp = await fetch(`/api/v1/eval/kb/${this._currentKbId}/datasets`, {
        headers: this._headers(),
      });
      const datasets = await resp.json();

      const container = document.getElementById('eval-ds-list');
      if (!datasets.length) {
        container.innerHTML = '<div class="empty-state" style="padding:20px"><p>暂无数据集，请创建一个</p></div>';
        return;
      }

      container.innerHTML = datasets.map(ds => `
        <div class="ds-card${this._currentDsId === ds.id ? ' selected' : ''}" data-dsid="${ds.id}">
          <div>
            <div class="ds-name">${this._escape(ds.name)}</div>
            <div class="ds-meta">
              ${ds.source === 'ai_generated' ? '🤖 AI生成' : '✏ 手动'} · ${ds.item_count} 题 · ${new Date(ds.created_at).toLocaleString('zh-CN')}
            </div>
          </div>
          <div class="ds-actions">
            <button class="btn btn-primary btn-xs" data-action="run-eval" data-dsid="${ds.id}">▶ 评测</button>
            <button class="btn btn-xs btn-ghost" data-action="delete-ds" data-dsid="${ds.id}" style="color:var(--danger)">删除</button>
          </div>
        </div>
      `).join('');

      // Event delegation
      container.querySelectorAll('[data-action="run-eval"]').forEach(btn => {
        btn.addEventListener('click', e => {
          e.stopPropagation();
          this._runEvaluation(parseInt(btn.dataset.dsid));
        });
      });
      container.querySelectorAll('[data-action="delete-ds"]').forEach(btn => {
        btn.addEventListener('click', e => {
          e.stopPropagation();
          this._deleteDataset(parseInt(btn.dataset.dsid));
        });
      });
      container.querySelectorAll('.ds-card').forEach(card => {
        card.addEventListener('click', () => {
          this._currentDsId = parseInt(card.dataset.dsid);
          this._loadDatasets();
        });
      });
    } catch (e) {
      console.error('Load datasets failed:', e);
    }
  },

  async _createDataset() {
    const name = document.getElementById('new-ds-name').value.trim();
    const source = document.getElementById('new-ds-source').value;
    const count = parseInt(document.getElementById('new-ds-count').value) || 10;
    const itemsRaw = document.getElementById('new-ds-items').value.trim();

    if (!name) { alert('请输入数据集名称'); return; }
    if (!this._currentKbId) { alert('请先选择知识库'); return; }

    let body;
    if (source === 'ai_generated') {
      body = {
        name,
        source: 'ai_generated',
        items: [{ question: 'placeholder', ground_truth: 'placeholder' }],
        ai_generate_count: count,
      };
    } else {
      if (!itemsRaw) { alert('请输入 JSON 格式的问答对'); return; }
      try {
        const items = JSON.parse(itemsRaw);
        body = { name, source: 'manual', items };
      } catch (e) {
        alert('JSON 格式错误，请检查');
        return;
      }
    }

    try {
      const resp = await fetch(`/api/v1/eval/kb/${this._currentKbId}/datasets`, {
        method: 'POST',
        headers: this._headers(),
        body: JSON.stringify(body),
      });
      if (!resp.ok) {
        const err = await resp.json();
        throw new Error(err.detail || '创建失败');
      }
      await this._loadDatasets();
      document.getElementById('new-ds-name').value = '';
      document.getElementById('new-ds-items').value = '';
      toast('数据集创建成功', 'success');
    } catch (e) {
      alert('创建失败：' + e.message);
    }
  },

  async _deleteDataset(dsId) {
    if (!confirm('确定要删除此数据集？关联的评测任务也会被删除。')) return;
    try {
      await fetch(`/api/v1/eval/datasets/${dsId}`, {
        method: 'DELETE',
        headers: this._headers(),
      });
      await this._loadDatasets();
      if (this._currentDsId === dsId) this._currentDsId = null;
      toast('数据集已删除', 'info');
    } catch (e) {
      alert('删除失败');
    }
  },

  // ─── Evaluation ─────────────────────

  async _runEvaluation(dsId) {
    if (!confirm('开始评测？这将调用 LLM API 逐题生成答案并评分，可能需要几分钟。')) return;

    try {
      const resp = await fetch(`/api/v1/eval/kb/${this._currentKbId}/run`, {
        method: 'POST',
        headers: this._headers(),
        body: JSON.stringify({ dataset_id: dsId }),
      });
      if (!resp.ok) {
        const err = await resp.json();
        throw new Error(err.detail || '启动失败');
      }
      const task = await resp.json();
      toast('评测任务已启动', 'success');
      await this._loadTasks();
      this._startPolling(task.id);
    } catch (e) {
      alert('启动评测失败：' + e.message);
    }
  },

  _startPolling(taskId) {
    this._stopPolling();
    this._pollTaskId = taskId;
    this._pollTimer = setInterval(async () => {
      try {
        const resp = await fetch(`/api/v1/eval/tasks/${taskId}`, {
          headers: this._headers(),
        });
        const task = await resp.json();

        // Update task card in list
        this._updateTaskCard(task);

        if (task.status === 'completed' || task.status === 'failed') {
          this._stopPolling();
          await this._loadDashboard();
          await this._loadTasks();
          if (task.status === 'completed') {
            toast('评测完成！', 'success');
            this._showReport(taskId);
          } else {
            toast('评测失败：' + (task.error_message || '未知错误'), 'error');
          }
        }
      } catch (e) {
        console.error('Poll failed:', e);
      }
    }, 2000);
  },

  _stopPolling() {
    if (this._pollTimer) {
      clearInterval(this._pollTimer);
      this._pollTimer = null;
    }
    this._pollTaskId = null;
  },

  // ─── Tasks ──────────────────────────

  async _loadTasks() {
    if (!this._currentKbId) return;
    try {
      const resp = await fetch(`/api/v1/eval/kb/${this._currentKbId}/tasks`, {
        headers: this._headers(),
      });
      const tasks = await resp.json();

      const container = document.getElementById('eval-task-list');
      const section = document.getElementById('eval-tasks-section');

      if (!tasks.length) {
        container.innerHTML = '<div class="empty-state" style="padding:20px"><p>暂无评测记录</p></div>';
        section.style.display = 'none';
        return;
      }

      section.style.display = '';

      container.innerHTML = tasks.map(t => this._renderTaskCard(t)).join('');

      // Event handlers
      container.querySelectorAll('[data-action="view-report"]').forEach(btn => {
        btn.addEventListener('click', () => this._showReport(parseInt(btn.dataset.taskid)));
      });
      container.querySelectorAll('[data-action="delete-task"]').forEach(btn => {
        btn.addEventListener('click', () => this._deleteTask(parseInt(btn.dataset.taskid)));
      });
    } catch (e) {
      console.error('Load tasks failed:', e);
    }
  },

  _renderTaskCard(t) {
    const statusClass = t.status;
    const statusText = {
      pending: '等待中', running: '运行中', completed: '已完成', failed: '失败'
    }[t.status] || t.status;

    const progress = t.total_items ? `(${t.progress}/${t.total_items})` : '';
    const date = new Date(t.created_at).toLocaleString('zh-CN');

    let scoreHtml = '';
    if (t.overall_score != null) {
      const pct = (t.overall_score * 100).toFixed(1);
      scoreHtml = `<span style="font-weight:700;color:${this._scoreColor(t.overall_score)}">${pct}%</span>`;
    }

    let durHtml = '';
    if (t.duration_seconds) {
      durHtml = `<span class="task-meta">${t.duration_seconds}s</span>`;
    }

    let actionsHtml = '';
    if (t.status === 'completed') {
      actionsHtml = `<button class="btn btn-primary btn-xs" data-action="view-report" data-taskid="${t.id}">查看报告</button>`;
    }
    actionsHtml += `<button class="btn btn-ghost btn-xs" data-action="delete-task" data-taskid="${t.id}" style="color:var(--danger)">删除</button>`;

    return `
      <div class="task-card">
        <div class="task-info">
          <span class="eval-status ${statusClass}">${statusText}</span>
          <span style="margin-left:8px">${progress}</span>
          ${scoreHtml ? `<span style="margin-left:8px">${scoreHtml}</span>` : ''}
        </div>
        <div class="task-meta">${date} ${durHtml}</div>
        <div class="task-actions">${actionsHtml}</div>
      </div>
    `;
  },

  _updateTaskCard(task) {
    const container = document.getElementById('eval-task-list');
    const existing = container.querySelector(`[data-action="view-report"][data-taskid="${task.id}"]`);
    if (existing) {
      const card = existing.closest('.task-card');
      if (card) {
        const statusClass = task.status;
        const statusText = {
          pending: '等待中', running: '运行中', completed: '已完成', failed: '失败'
        }[task.status] || task.status;
        const progress = task.total_items ? `(${task.progress}/${task.total_items})` : '';
        const statusSpan = card.querySelector('.eval-status');
        if (statusSpan) {
          statusSpan.className = `eval-status ${statusClass}`;
          statusSpan.textContent = statusText;
        }
        const infoDiv = card.querySelector('.task-info');
        if (infoDiv) {
          // Update progress
          const existingProgress = infoDiv.querySelector('span:last-child');
          // Simple approach: rebuild
          card.outerHTML = this._renderTaskCard(task);
        }
      }
    } else {
      // Re-render entire list
      this._loadTasks();
    }
  },

  async _deleteTask(taskId) {
    if (!confirm('确定删除此评测任务？')) return;
    try {
      await fetch(`/api/v1/eval/tasks/${taskId}`, {
        method: 'DELETE',
        headers: this._headers(),
      });
      await this._loadTasks();
      await this._loadDashboard();
      document.getElementById('eval-report-area').classList.add('hidden');
      toast('任务已删除', 'info');
    } catch (e) {
      alert('删除失败');
    }
  },

  // ─── Report ─────────────────────────

  async _showReport(taskId) {
    try {
      const resp = await fetch(`/api/v1/eval/tasks/${taskId}/report`, {
        headers: this._headers(),
      });
      if (!resp.ok) throw new Error('Load report failed');
      const report = await resp.json();

      const area = document.getElementById('eval-report-area');
      const content = document.getElementById('eval-report-content');
      area.classList.remove('hidden');

      let html = '';

      // Interpretation
      if (report.interpretation) {
        const interp = report.interpretation;
        html += `<div class="card" style="margin-bottom:16px;padding:14px">
          <strong>📝 自动解读：</strong>
          <div style="margin-top:8px;font-size:.85em;display:flex;flex-direction:column;gap:8px">`;

        if (interp.strength) {
          html += `<div><span style="color:var(--success);font-weight:600">✅ 优势：</span>${interp.strength}</div>`;
        }
        if (interp.weakness) {
          html += `<div><span style="color:var(--danger);font-weight:600">⚠️ 弱点：</span>${interp.weakness}</div>`;
        }
        if (interp.suggestion) {
          html += `<div><span style="color:var(--accent);font-weight:600">💡 建议：</span>${interp.suggestion}</div>`;
        }
        html += `</div></div>`;
      }

      // Score bars
      html += '<div class="card" style="margin-bottom:16px;padding:14px"><strong>各指标得分：</strong><div style="margin-top:12px">';
      const bars = [
        { label: '忠实度', key: 'avg_faithfulness', metrics: report.metrics },
        { label: '答案相关性', key: 'avg_answer_relevancy', metrics: report.metrics },
        { label: '上下文精度', key: 'avg_context_precision', metrics: report.metrics },
        { label: '上下文召回率', key: 'avg_context_recall', metrics: report.metrics },
        { label: '答案正确性', key: 'avg_answer_correctness', metrics: report.metrics },
      ];
      bars.forEach(b => {
        const v = b.metrics[b.key];
        if (v != null) {
          const pct = (v * 100).toFixed(1);
          const cls = v >= 0.8 ? 'green' : v >= 0.6 ? 'amber' : 'red';
          html += `
            <div class="score-bar-wrap">
              <span class="score-label">${b.label}</span>
              <div class="score-bar-bg"><div class="score-bar-fill ${cls}" style="width:${pct}%"></div></div>
              <span class="score-value" style="color:${this._scoreColor(v)}">${pct}%</span>
            </div>`;
        }
      });
      html += '</div></div>';

      // Per-item table
      html += '<div class="doc-table-wrap"><table class="eval-report-table"><thead><tr>' +
        '<th class="col-expand"></th>' +
        '<th>问题</th>' +
        '<th class="col-score">忠实度</th>' +
        '<th class="col-score">相关性</th>' +
        '<th class="col-score">精度</th>' +
        (report.results[0]?.context_recall != null ? '<th class="col-score">召回率</th>' : '') +
        (report.results[0]?.answer_correctness != null ? '<th class="col-score">正确性</th>' : '') +
        '</tr></thead><tbody>';

      report.results.forEach((r, i) => {
        const hasGt = r.context_recall != null;
        html += `<tr>
          <td class="col-expand" data-action="toggle-detail" data-idx="${i}">▶</td>
          <td>${this._escape(r.question)}</td>
          <td class="col-score ${this._scoreClass(r.faithfulness)}">${r.faithfulness != null ? (r.faithfulness*100).toFixed(0)+'%' : '—'}</td>
          <td class="col-score ${this._scoreClass(r.answer_relevancy)}">${r.answer_relevancy != null ? (r.answer_relevancy*100).toFixed(0)+'%' : '—'}</td>
          <td class="col-score ${this._scoreClass(r.context_precision)}">${r.context_precision != null ? (r.context_precision*100).toFixed(0)+'%' : '—'}</td>
          ${hasGt ? `<td class="col-score ${this._scoreClass(r.context_recall)}">${r.context_recall != null ? (r.context_recall*100).toFixed(0)+'%' : '—'}</td>` : ''}
          ${hasGt ? `<td class="col-score ${this._scoreClass(r.answer_correctness)}">${r.answer_correctness != null ? (r.answer_correctness*100).toFixed(0)+'%' : '—'}</td>` : ''}
        </tr>
        <tr class="eval-detail-row hidden" data-detail-idx="${i}">
          <td colspan="${3 + (hasGt ? 2 : 0)}">
            <div class="detail-label">🤖 AI 回答：</div>
            <div class="detail-content">${this._escape(r.answer || '—')}</div>
            <div class="detail-label" style="margin-top:8px">📚 检索上下文：</div>
            <div class="detail-content">${r.contexts ? r.contexts.map((c, j) => `[${j+1}] ${c}`).join('\n\n') : '—'}</div>
            ${r.ground_truth ? `<div class="detail-label" style="margin-top:8px">✅ 参考答案：</div><div class="detail-content">${this._escape(r.ground_truth)}</div>` : ''}
          </td>
        </tr>`;
      });

      html += '</tbody></table></div>';

      content.innerHTML = html;

      // Toggle detail handlers
      content.querySelectorAll('[data-action="toggle-detail"]').forEach(el => {
        el.addEventListener('click', () => {
          const idx = el.dataset.idx;
          const detailRow = content.querySelector(`[data-detail-idx="${idx}"]`);
          if (detailRow) {
            const isHidden = detailRow.classList.contains('hidden');
            detailRow.classList.toggle('hidden');
            el.textContent = isHidden ? '▼' : '▶';
          }
        });
      });

      // Scroll to report
      area.scrollIntoView({ behavior: 'smooth' });
    } catch (e) {
      console.error('Report load failed:', e);
      alert('加载报告失败');
    }
  },

  // ─── Helpers ────────────────────────

  _scoreColor(v) {
    if (v == null) return 'var(--text-secondary)';
    if (v >= 0.8) return 'var(--success)';
    if (v >= 0.6) return 'var(--warning)';
    return 'var(--danger)';
  },

  _scoreClass(v) {
    if (v == null) return '';
    if (v >= 0.8) return 'score-good';
    if (v >= 0.6) return 'score-warn';
    return 'score-bad';
  },

  _escape(s) {
    if (!s) return '';
    const div = document.createElement('div');
    div.textContent = s;
    return div.innerHTML;
  },
};
