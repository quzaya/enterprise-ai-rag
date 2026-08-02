/* ═══════════════════════════════════════════════════════
   Chat — 聊天核心逻辑 (流式/停止/重新生成/会话管理/快捷键)
   ═══════════════════════════════════════════════════════ */

const ChatState = {
  currentKbId: null,
  currentSessionId: null,
  isStreaming: false,
  streamAbort: null,
  lastQuestion: '',  // for regenerate
  lastSessionCreated: false,
};

const Chat = {
  _bound: false,

  /* ─── Init ─────────────────────────── */
  async init() {
    await this._loadKbTabs();
    if (!this._bound) {
      this._bindEvents();
      this._bound = true;
    }
  },

  async refresh() {
    await this._loadKbTabs();
    if (ChatState.currentKbId) {
      await this._loadSessions();
    }
  },

  /* ─── KB Tab List ──────────────────── */
  async _loadKbTabs() {
    const container = document.getElementById('kb-tab-list');
    if (!container) return;

    try {
      const list = await kbs.list();
      if (!list.length) {
        container.innerHTML = '<div class="empty-state" style="padding:12px"><p style="font-size:.82em">暂无知识库</p></div>';
        return;
      }
      container.innerHTML = list.map(kb => `
        <div class="kb-tab-item${kb.id === ChatState.currentKbId ? ' active' : ''}" data-kb-id="${kb.id}">
          <span class="kb-tab-icon">📚</span>
          <span class="kb-tab-name">${this._escape(kb.name)}</span>
          <span class="kb-tab-count">${kb.document_count || 0}</span>
        </div>
      `).join('');

      container.querySelectorAll('.kb-tab-item').forEach(el => {
        el.addEventListener('click', () => this._selectKb(parseInt(el.dataset.kbId)));
      });
    } catch (err) {
      if (err.status === 401) { clearToken(); Router.navigate('auth'); }
      else {
        console.error('Load KB tabs failed:', err);
        container.innerHTML = '<div class="empty-state" style="padding:12px"><p style="font-size:.82em">加载失败，请刷新重试</p></div>';
      }
    }
  },

  async _selectKb(kbId) {
    ChatState.currentKbId = kbId;
    ChatState.currentSessionId = null;
    ChatState.lastQuestion = '';

    // Update UI
    document.querySelectorAll('.kb-tab-item').forEach(el => {
      el.classList.toggle('active', parseInt(el.dataset.kbId) === kbId);
    });

    try {
      const kb = await kbs.get(kbId).catch(() => null);
      document.getElementById('current-kb-name').textContent = kb ? kb.name : '知识库';
    } catch { /* ignore */ }

    // Enable chat input
    const input = document.getElementById('chat-input');
    const btn = document.getElementById('btn-send');
    input.disabled = false;
    btn.disabled = false;
    input.placeholder = '输入您的问题… (Enter 发送, Shift+Enter 换行)';

    this._clearMessages();
    await this._loadSessions();

    // Save preference
    localStorage.setItem('lastKbId', kbId);
  },

  /* ─── Sessions ─────────────────────── */
  async _loadSessions() {
    if (!ChatState.currentKbId) return;
    const container = document.getElementById('session-list');

    try {
      const list = await sessions.list(ChatState.currentKbId);
      const searchTerm = (document.getElementById('session-search')?.value || '').toLowerCase();

      const filtered = searchTerm ? list.filter(s =>
        (s.title || '新会话').toLowerCase().includes(searchTerm)
      ) : list;

      if (!filtered.length) {
        container.innerHTML = `<div class="empty-state" style="padding:20px">
          <p style="font-size:.85em">${searchTerm ? '无匹配会话' : '暂无会话，发送第一条消息开始'}</p>
        </div>`;
        return;
      }

      container.innerHTML = filtered.map(s => `
        <div class="session-item${s.id === ChatState.currentSessionId ? ' active' : ''}" data-id="${s.id}">
          <span class="title">${s.title || '新会话'}</span>
          <span class="session-meta">
            <button class="del-btn" data-action="delete" data-id="${s.id}" title="删除">×</button>
          </span>
        </div>
      `).join('');

      // Bind clicks
      container.querySelectorAll('.session-item').forEach(el => {
        el.addEventListener('click', async e => {
          const btn = e.target.closest('[data-action]');
          if (btn && btn.dataset.action === 'delete') {
            e.stopPropagation();
            await this._deleteSession(parseInt(btn.dataset.id));
            return;
          }
          // Double-click to rename
          if (e.detail === 2 && !e.target.closest('[data-action]')) {
            this._startRename(el, parseInt(el.dataset.id));
            return;
          }
          this._switchSession(parseInt(el.dataset.id));
        });
      });
    } catch (err) {
      if (err.status === 401) { clearToken(); Router.navigate('auth'); }
    }
  },

  async _switchSession(sid) {
    ChatState.currentSessionId = sid;
    document.querySelectorAll('.session-item').forEach(el =>
      el.classList.toggle('active', parseInt(el.dataset.id) === sid)
    );
    try {
      const session = await sessions.get(ChatState.currentKbId, sid);
      this._renderMessages(session.messages || []);
    } catch (err) {
      toast(err.message, 'error');
    }
  },

  async _deleteSession(sid) {
    if (!confirm('确定删除此会话？')) return;
    try {
      await sessions.delete(ChatState.currentKbId, sid);
      if (ChatState.currentSessionId === sid) {
        ChatState.currentSessionId = null;
        this._clearMessages();
      }
      await this._loadSessions();
      toast('会话已删除');
    } catch (err) { toast(err.message, 'error'); }
  },

  /* ─── Session Rename (inline edit) ─── */
  _startRename(el, sid) {
    const titleEl = el.querySelector('.title');
    const oldTitle = titleEl.textContent;

    const input = document.createElement('input');
    input.type = 'text';
    input.value = oldTitle === '新会话' ? '' : oldTitle;
    input.className = 'session-rename-input';
    input.style.cssText = 'width:100%;padding:3px 6px;font-size:.88em;border:1px solid var(--accent);border-radius:4px;background:var(--bg-surface);color:var(--text-primary);';

    titleEl.replaceWith(input);
    input.focus();
    input.select();

    const save = async () => {
      const newTitle = input.value.trim() || '新会话';
      input.replaceWith(titleEl);
      try {
        await sessions.update(ChatState.currentKbId, sid, { title: newTitle });
        titleEl.textContent = newTitle;
      } catch (err) { toast(err.message, 'error'); }
    };

    input.addEventListener('blur', save);
    input.addEventListener('keydown', e => {
      if (e.key === 'Enter') { e.preventDefault(); input.blur(); }
      if (e.key === 'Escape') { input.value = oldTitle; input.blur(); }
    });
  },

  /* ─── Messages ──────────────────────── */
  _clearMessages() {
    const msgs = document.getElementById('chat-messages');
    msgs.innerHTML = `
      <div class="empty-chat">
        <svg viewBox="0 0 72 72" fill="none"><rect x="8" y="12" width="56" height="42" rx="8" stroke="currentColor" stroke-width="2.5"/><circle cx="36" cy="33" r="8" stroke="currentColor" stroke-width="2.5"/><path d="M22 52c0-7.7 6.3-14 14-14s14 6.3 14 14" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/></svg>
        <h3>选择一个知识库，开始提问</h3>
        <p>AI 将从您的文档中检索答案，每次回答都会引用知识库内容</p>
      </div>`;
  },

  _renderMessages(messages) {
    const msgs = document.getElementById('chat-messages');
    if (!messages.length) { this._clearMessages(); return; }
    msgs.innerHTML = messages.map((m, i) => this._buildMessageHTML(m, i)).join('');
    this._bindMessageActions();
    this._highlightCode();
    msgs.scrollTop = msgs.scrollHeight;
  },

  _buildMessageHTML(m, index) {
    const time = m.created_at ? new Date(m.created_at).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }) : '';
    const content = m.role === 'assistant' ? marked.parse(m.content) : this._escape(m.content);
    const isLast = index === 0; // will be handled differently in render

    return `
      <div class="msg ${m.role}" data-index="${index}">
        <div class="msg-avatar">${m.role === 'user' ? '👤' : '🤖'}</div>
        <div>
          <div class="msg-content">${content}</div>
          ${m.role === 'assistant' ? `
            <div class="msg-actions">
              <button class="msg-action-btn" data-action="copy" data-index="${index}" title="复制">📋</button>
              <button class="msg-action-btn" data-action="regenerate" data-index="${index}" title="重新生成">🔄</button>
              <button class="msg-action-btn" data-action="like" data-index="${index}" title="有帮助">👍</button>
              <button class="msg-action-btn" data-action="dislike" data-index="${index}" title="无帮助">👎</button>
            </div>
          ` : ''}
          <div class="msg-meta">${time}</div>
        </div>
      </div>`;
  },

  _bindMessageActions() {
    document.querySelectorAll('.msg-action-btn').forEach(btn => {
      btn.addEventListener('click', async e => {
        e.stopPropagation();
        const action = btn.dataset.action;
        if (action === 'copy') this._copyMessage(btn);
        if (action === 'regenerate') this._regenerate();
        if (action === 'like' || action === 'dislike') {
          btn.style.transform = 'scale(1.2)';
          setTimeout(() => btn.style.transform = '', 200);
          toast(action === 'like' ? '感谢反馈！' : '已记录，我们会改进', 'info');
        }
      });
    });
  },

  _copyMessage(btn) {
    const msgDiv = btn.closest('.msg').querySelector('.msg-content');
    const text = msgDiv.textContent;
    navigator.clipboard.writeText(text).then(() => {
      btn.classList.add('copied');
      btn.textContent = '✓';
      setTimeout(() => {
        btn.classList.remove('copied');
        btn.textContent = '📋';
      }, 2000);
    }).catch(() => toast('复制失败', 'error'));
  },

  /* ─── Send Message ──────────────────── */
  async _sendMessage() {
    const input = document.getElementById('chat-input');
    const question = input.value.trim();
    if (!question || !ChatState.currentKbId || ChatState.isStreaming) return;

    ChatState.lastQuestion = question;
    input.value = '';
    input.style.height = 'auto';

    const msgs = document.getElementById('chat-messages');
    // Clear empty state
    if (!msgs.querySelector('.msg')) msgs.innerHTML = '';

    // Add user bubble
    this._appendBubble('user', this._escape(question));

    // Typing indicator
    const typingEl = this._appendBubble('assistant', '<div class="typing-indicator"><span></span><span></span><span></span></div>');
    const typingContent = typingEl.querySelector('.msg-content');

    ChatState.isStreaming = true;
    this._setSendingState(true);

    const { stream, abort } = createAbortableStream(
      ChatState.currentKbId, question, ChatState.currentSessionId
    );
    ChatState.streamAbort = abort;

    try {
      let fullText = '';
      let sources = [];
      let sessionCreated = false;

      for await (const chunk of stream) {
        if (chunk.error) {
          typingContent.innerHTML = `<p style="color:var(--danger)">${this._escape(chunk.error)}</p>`;
          break;
        }
        if (chunk.done) {
          if (!sessionCreated && chunk.session_id) {
            ChatState.currentSessionId = chunk.session_id;
            sessionCreated = true;
            await this._loadSessions();
          }
          break;
        }
        if (chunk.token) {
          fullText += chunk.token;
          typingContent.innerHTML = marked.parse(fullText);
          this._highlightCode(typingContent);
          msgs.scrollTop = msgs.scrollHeight;
        }
        if (chunk.sources) {
          sources = chunk.sources;
        }
      }

      // 渲染引用来源
      if (sources.length) {
        const names = [...new Set(sources.map(s => s.filename).filter(Boolean))];
        if (names.length) {
          const srcEl = document.createElement('div');
          srcEl.className = 'msg-sources';
          srcEl.innerHTML = '<span class="src-label">📎 来源：</span>' +
            names.map(n => `<span class="src-chip">${this._escape(n)}</span>`).join('');
          typingContent.insertAdjacentElement('afterend', srcEl);
        }
      }
    } catch (err) {
      if (err.name === 'AbortError') {
        // User stopped – mark that we have partial content
        if (!typingContent.textContent.trim() || typingContent.querySelector('.typing-indicator')) {
          typingContent.innerHTML = '<p style="color:var(--text-tertiary);font-style:italic">已停止生成</p>';
        }
      } else {
        typingContent.innerHTML = `<p style="color:var(--danger)">发送失败: ${this._escape(err.message)}</p>`;
        toast(err.message, 'error');
      }
    } finally {
      ChatState.isStreaming = false;
      ChatState.streamAbort = null;
      this._setSendingState(false);
      document.getElementById('chat-input').focus();

      // Remove typing indicator container if empty
      const indicator = typingContent.querySelector('.typing-indicator');
      if (indicator) indicator.remove();
    }
  },

  /* ─── Stop Generation ───────────────── */
  _stopGeneration() {
    if (ChatState.streamAbort) {
      ChatState.streamAbort();
      ChatState.streamAbort = null;
    }
  },

  /* ─── Regenerate ────────────────────── */
  async _regenerate() {
    if (!ChatState.lastQuestion) return;
    // Remove last assistant message
    const msgs = document.getElementById('chat-messages');
    const lastAssistant = msgs.querySelector('.msg.assistant:last-of-type');
    if (lastAssistant) lastAssistant.remove();

    // Re-send
    ChatState.isStreaming = false; // ensure not blocked
    await this._simulateSend(ChatState.lastQuestion);
  },

  async _simulateSend(question) {
    const msgs = document.getElementById('chat-messages');
    this._appendBubble('user', this._escape(question));

    const typingEl = this._appendBubble('assistant', '<div class="typing-indicator"><span></span><span></span><span></span></div>');
    const typingContent = typingEl.querySelector('.msg-content');

    ChatState.isStreaming = true;
    this._setSendingState(true);

    const { stream, abort } = createAbortableStream(
      ChatState.currentKbId, question, ChatState.currentSessionId
    );
    ChatState.streamAbort = abort;

    try {
      let fullText = '';
      for await (const chunk of stream) {
        if (chunk.error) { typingContent.innerHTML = `<p style="color:var(--danger)">${this._escape(chunk.error)}</p>`; break; }
        if (chunk.done) break;
        if (chunk.token) {
          fullText += chunk.token;
          typingContent.innerHTML = marked.parse(fullText);
          this._highlightCode(typingContent);
          msgs.scrollTop = msgs.scrollHeight;
        }
      }
    } catch (err) {
      if (err.name !== 'AbortError') {
        typingContent.innerHTML = `<p style="color:var(--danger)">${this._escape(err.message)}</p>`;
      }
    } finally {
      ChatState.isStreaming = false;
      ChatState.streamAbort = null;
      this._setSendingState(false);
    }
  },

  /* ─── Helpers ───────────────────────── */
  _appendBubble(role, content) {
    const msgs = document.getElementById('chat-messages');
    const el = document.createElement('div');
    el.className = `msg ${role}`;
    const time = new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
    el.innerHTML = `
      <div class="msg-avatar">${role === 'user' ? '👤' : '🤖'}</div>
      <div>
        <div class="msg-content">${content}</div>
        <div class="msg-meta">${time}</div>
      </div>`;
    msgs.appendChild(el);
    msgs.scrollTop = msgs.scrollHeight;
    return el;
  },

  _setSendingState(sending) {
    const btn = document.getElementById('btn-send');
    const input = document.getElementById('chat-input');
    if (sending) {
      btn.innerHTML = '■';
      btn.classList.add('stop');
      btn.title = '停止生成 (Esc)';
      input.placeholder = 'AI 正在回答中…';
    } else {
      btn.innerHTML = '➤';
      btn.classList.remove('stop');
      btn.title = '发送 (Enter)';
      input.placeholder = '输入您的问题… (Enter 发送, Shift+Enter 换行)';
    }
  },

  _highlightCode(container) {
    if (typeof hljs === 'undefined') return;
    (container || document).querySelectorAll('pre code').forEach(block => {
      if (!block.dataset.highlighted) {
        // Add code header with language label and copy button
        const pre = block.parentElement;
        const lang = block.className.replace('hljs', '').replace('language-', '').trim() || 'code';

        // Only add header if not already present
        if (!pre.parentElement.querySelector('.code-block-header')) {
          const wrapper = document.createElement('div');
          wrapper.style.position = 'relative';
          pre.parentElement.insertBefore(wrapper, pre);
          wrapper.appendChild(pre);

          const header = document.createElement('div');
          header.className = 'code-block-header';
          header.innerHTML = `<span>${lang}</span><button class="code-copy-btn" title="复制代码">📋 复制</button>`;
          wrapper.insertBefore(header, pre);

          header.querySelector('.code-copy-btn').addEventListener('click', () => {
            navigator.clipboard.writeText(block.textContent).then(() => {
              const btn = header.querySelector('.code-copy-btn');
              btn.textContent = '✓ 已复制';
              btn.classList.add('copied');
              setTimeout(() => { btn.textContent = '📋 复制'; btn.classList.remove('copied'); }, 2000);
            });
          });
        }

        hljs.highlightElement(block);
        block.dataset.highlighted = '1';
      }
    });
  },

  _escape(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  },

  /* ─── Events ────────────────────────── */
  _bindEvents() {
    const input = document.getElementById('chat-input');
    const btn = document.getElementById('btn-send');
    const btnNew = document.getElementById('btn-new-session');
    const btnManage = document.getElementById('btn-manage');
    const btnEval = document.getElementById('btn-eval');
    const btnLogout = document.getElementById('btn-logout');
    const btnBack = document.getElementById('btn-back-chat');
    const toggleSidebar = document.getElementById('btn-toggle-sidebar');
    const searchInput = document.getElementById('session-search');

    // Send / Stop
    btn.addEventListener('click', () => {
      if (ChatState.isStreaming) {
        Chat._stopGeneration();
      } else {
        Chat._sendMessage();
      }
    });

    // Enter to send, Shift+Enter for newline
    input.addEventListener('keydown', e => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        if (ChatState.isStreaming) {
          Chat._stopGeneration();
        } else {
          Chat._sendMessage();
        }
      }
      // Auto-resize
      setTimeout(() => {
        input.style.height = 'auto';
        input.style.height = Math.min(input.scrollHeight, 150) + 'px';
      }, 0);
    });

    // New session
    btnNew.addEventListener('click', async () => {
      if (!ChatState.currentKbId) return toast('请先选择知识库', 'error');
      ChatState.currentSessionId = null;
      ChatState.lastQuestion = '';
      Chat._clearMessages();
      await Chat._loadSessions();
    });

    // Manage page
    btnManage.addEventListener('click', async () => {
      Router.navigate('manage');
      if (typeof Manage !== 'undefined') await Manage.init();
    });
    btnEval.addEventListener('click', async () => {
      Router.navigate('eval');
      if (typeof EvalPage !== 'undefined') await EvalPage.onShow();
    });
    btnBack.addEventListener('click', async () => {
      Router.navigate('chat');
      await Chat.refresh();
    });

    // Logout
    btnLogout.addEventListener('click', () => { clearToken(); Router.navigate('auth'); });
    document.getElementById('btn-logout2')?.addEventListener('click', () => { clearToken(); Router.navigate('auth'); });

    // Toggle sidebar
    if (toggleSidebar) {
      toggleSidebar.addEventListener('click', () => {
        const sidebar = document.querySelector('.sidebar');
        if (window.innerWidth <= 768) {
          // Mobile: toggle open
          sidebar.classList.toggle('mobile-open');
          document.querySelector('.sidebar-overlay')?.classList.toggle('show', sidebar.classList.contains('mobile-open'));
        } else {
          sidebar.classList.toggle('collapsed');
          localStorage.setItem('sidebar-collapsed', sidebar.classList.contains('collapsed'));
        }
      });
    }

    // Session search
    if (searchInput) {
      searchInput.addEventListener('input', () => Chat._loadSessions());
    }

    // Mobile overlay click to close
    const overlay = document.querySelector('.sidebar-overlay');
    if (overlay) {
      overlay.addEventListener('click', () => {
        document.querySelector('.sidebar')?.classList.remove('mobile-open');
        overlay.classList.remove('show');
      });
    }

    // Global keyboard shortcuts
    document.addEventListener('keydown', e => {
      // Only when on chat page
      if (Router._current !== 'chat') return;

      // Ctrl+K / Ctrl+P: focus session search
      if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        document.getElementById('session-search')?.focus();
      }
      // Ctrl+N: new session
      if ((e.ctrlKey || e.metaKey) && e.key === 'n') {
        e.preventDefault();
        document.getElementById('btn-new-session')?.click();
      }
      // Escape: stop generation or blur
      if (e.key === 'Escape') {
        if (ChatState.isStreaming) {
          Chat._stopGeneration();
        }
      }
    });
  }
};
