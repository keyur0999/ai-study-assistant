import React, { useEffect, useRef, useState } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import {
  Send,
  Plus,
  Trash2,
  MessageSquareText,
  FileText,
  AlertTriangle,
  Loader2,
  Info,
} from 'lucide-react';
import { api } from '../services/api.js';
import CitationChips from '../components/CitationChips.jsx';

const QUICK_PROMPTS = [
  'Summarize this PDF',
  'List all topics covered in my PDF',
  'Explain page 1',
];

export default function ChatPage() {
  const { health } = useOutletContext() || {};
  const isOfflineMode = health?.privacy?.ai_provider === 'local';
  const bottomRef = useRef(null);
  const [docs, setDocs] = useState([]);
  const [selectedDocIds, setSelectedDocIds] = useState([]);
  const [difficulty, setDifficulty] = useState('intermediate');
  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');

  const refreshSidebar = async () => {
    const [docRes, convRes] = await Promise.all([
      api.documents.list(),
      api.chat.listConversations(),
    ]);
    setDocs((docRes.documents || []).filter((d) => d.status === 'completed'));
    setConversations(convRes || []);
  };

  useEffect(() => {
    refreshSidebar().catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const loadConversation = async (convId) => {
    setError('');
    try {
      const detail = await api.chat.getConversation(convId);
      setActiveConvId(detail.id);
      setMessages(detail.messages || []);
      setSelectedDocIds(detail.document_ids || []);
    } catch (err) {
      setError(err.message);
    }
  };

  const startNewChat = () => {
    setActiveConvId(null);
    setMessages([]);
    setError('');
  };

  const deleteConv = async (e, convId) => {
    e.stopPropagation();
    try {
      await api.chat.deleteConversation(convId);
      if (activeConvId === convId) startNewChat();
      await refreshSidebar();
    } catch (err) {
      setError(err.message);
    }
  };

  const toggleDocScope = (docId) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]
    );
  };

  const sendQuestion = async (rawQuestion) => {
    const question = rawQuestion.trim();
    if (!question || sending) return;

    setError('');
    setInput('');
    setSending(true);
    const optimisticUser = {
      id: `temp-${Date.now()}`,
      role: 'user',
      content: question,
      citations: [],
    };
    setMessages((prev) => [...prev, optimisticUser]);

    try {
      const res = await api.chat.send({
        message: question,
        document_ids: selectedDocIds,
        conversation_id: activeConvId,
        difficulty_level: difficulty,
      });
      setActiveConvId(res.conversation_id);
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== optimisticUser.id),
        { id: res.user_message_id, role: 'user', content: question, citations: [] },
        {
          id: res.assistant_message_id,
          role: 'assistant',
          content: res.answer,
          citations: res.citations || [],
          insufficient_context: res.insufficient_context,
          provider_used: res.provider_used,
        },
      ]);
      await refreshSidebar();
    } catch (err) {
      setError(err.message);
      setMessages((prev) => prev.filter((m) => m.id !== optimisticUser.id));
    } finally {
      setSending(false);
    }
  };

  const handleSend = (e) => {
    e.preventDefault();
    sendQuestion(input);
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 min-h-[calc(100vh-8.5rem)]">
      {/* Left Sidebar: Conversations & Document Scope */}
      <div className="lg:col-span-4 xl:col-span-3 flex flex-col gap-4">
        <div className="card p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
              Document Scope
            </h2>
            {selectedDocIds.length > 0 && (
              <button
                onClick={() => setSelectedDocIds([])}
                className="text-[11px] font-medium text-teal-700 hover:underline dark:text-teal-400 cursor-pointer"
              >
                All docs
              </button>
            )}
          </div>
          {docs.length === 0 ? (
            <p className="text-xs text-slate-500">
              No completed PDFs yet. Upload one in Documents to ground answers.
            </p>
          ) : (
            <div className="space-y-1.5 max-h-44 overflow-y-auto pr-1">
              {docs.map((doc) => {
                const checked = selectedDocIds.includes(doc.id);
                return (
                  <label
                    key={doc.id}
                    className={`flex items-center gap-2 rounded-lg border px-2.5 py-2 text-xs cursor-pointer ${
                      checked
                        ? 'border-teal-500 bg-teal-50/70 dark:bg-teal-950/40 dark:border-teal-700'
                        : 'border-slate-200 hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800/60'
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleDocScope(doc.id)}
                      className="rounded accent-teal-600"
                    />
                    <FileText className="h-3.5 w-3.5 shrink-0 text-slate-500" />
                    <span className="truncate flex-1">{doc.filename}</span>
                  </label>
                );
              })}
            </div>
          )}
          <div className="pt-2 border-t border-slate-100 dark:border-slate-800">
            <label className="label-text" htmlFor="depth-select">
              Explanation Level
            </label>
            <select
              id="depth-select"
              value={difficulty}
              onChange={(e) => setDifficulty(e.target.value)}
              className="input-field py-2 text-xs"
            >
              <option value="beginner">Beginner (concise & clear)</option>
              <option value="intermediate">Intermediate (balanced)</option>
              <option value="advanced">Advanced (detailed)</option>
            </select>
          </div>
        </div>

        <div className="card p-4 flex-1 flex flex-col min-h-[220px]">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
              Conversations
            </h2>
            <button onClick={startNewChat} className="btn-secondary px-2.5 py-1 text-xs">
              <Plus className="h-3.5 w-3.5" />
              New
            </button>
          </div>
          {conversations.length === 0 ? (
            <p className="text-xs text-slate-500 py-4 text-center">No saved chats yet.</p>
          ) : (
            <ul className="space-y-1.5 overflow-y-auto flex-1 pr-1">
              {conversations.map((c) => (
                <li
                  key={c.id}
                  onClick={() => loadConversation(c.id)}
                  className={`group flex items-center justify-between gap-2 rounded-xl px-3 py-2 text-xs cursor-pointer ${
                    activeConvId === c.id
                      ? 'bg-[#0F3557] text-white dark:bg-teal-600'
                      : 'text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
                  }`}
                >
                  <span className="truncate font-medium">{c.title}</span>
                  <button
                    onClick={(e) => deleteConv(e, c.id)}
                    className={`opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-black/10 cursor-pointer ${
                      activeConvId === c.id ? 'text-white' : 'text-slate-400 hover:text-rose-500'
                    }`}
                    title="Delete conversation"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* Main Chat Panel */}
      <div className="lg:col-span-8 xl:col-span-9 card flex flex-col overflow-hidden min-h-[540px]">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2.5">
            <MessageSquareText className="h-5 w-5 text-teal-600" />
            <div>
              <h1 className="text-sm font-semibold text-slate-900 dark:text-white">
                Grounded RAG Study Chat
              </h1>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                {selectedDocIds.length === 0
                  ? 'Searching across all completed PDFs'
                  : `Scoped to ${selectedDocIds.length} selected document(s)`}
              </p>
            </div>
          </div>
          {isOfflineMode && (
            <Link
              to="/settings"
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:border-teal-400 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
              title="Add GEMINI_API_KEY or OPENAI_API_KEY in .env for full generative tutoring"
            >
              <Info className="h-3 w-3 text-teal-600" />
              Local extractive mode
            </Link>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center py-12 max-w-md mx-auto">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-navy-50 text-[#0F3557] dark:bg-slate-800 dark:text-teal-300">
                <MessageSquareText className="h-6 w-6" />
              </div>
              <h2 className="mt-4 text-base font-semibold text-slate-900 dark:text-white">
                Ask anything from your uploaded notes
              </h2>
              <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                Every answer retrieves the most relevant passages and shows verifiable page
                citations. If your PDFs don’t cover a question, the assistant will say so instead
                of guessing.
              </p>
              <div className="mt-5 flex flex-wrap justify-center gap-2">
                {QUICK_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => sendQuestion(prompt)}
                    className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:border-teal-400 hover:bg-teal-50/50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 cursor-pointer"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <div
                key={m.id}
                className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm ${
                    m.role === 'user'
                      ? 'bg-[#0F3557] text-white dark:bg-teal-600'
                      : 'border border-slate-200 bg-slate-50/70 text-slate-800 dark:border-slate-700 dark:bg-slate-900/70 dark:text-slate-100'
                  }`}
                >
                  {m.insufficient_context && (
                    <div className="mb-2 inline-flex items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                      <AlertTriangle className="h-3 w-3" />
                      Insufficient context in uploaded material
                    </div>
                  )}
                  <div className="whitespace-pre-wrap leading-relaxed">{m.content}</div>
                  {m.role === 'assistant' && m.citations?.length > 0 && (
                    <CitationChips citations={m.citations} />
                  )}
                  {m.role === 'assistant' && m.provider_used && (
                    <div className="mt-2 text-[10px] font-mono text-slate-400">
                      provider: {m.provider_used}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}

          {sending && (
            <div className="flex items-center gap-2 text-xs text-slate-500 px-2">
              <Loader2 className="h-4 w-4 animate-spin text-teal-600" />
              Retrieving passages and drafting grounded response...
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {error && (
          <div className="mx-5 mb-2 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
            {error}
          </div>
        )}

        <form
          onSubmit={handleSend}
          className="border-t border-slate-200 p-4 flex items-center gap-2.5 dark:border-slate-800"
        >
          <input
            type="text"
            className="input-field"
            placeholder="Ask a question about your uploaded PDFs..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            maxLength={4000}
          />
          <button type="submit" disabled={sending || !input.trim()} className="btn-primary px-4">
            <Send className="h-4 w-4" />
            <span className="hidden sm:inline">Ask</span>
          </button>
        </form>
      </div>
    </div>
  );
}
