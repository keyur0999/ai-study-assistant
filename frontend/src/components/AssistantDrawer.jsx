import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { X, Sparkles, Send, ArrowRight, CheckCircle2, AlertCircle, GitBranch } from 'lucide-react';
import { api } from '../services/api.js';
import CitationChips from './CitationChips.jsx';

const SUGGESTIONS = [
  'Show my progress and weak topics',
  'Quiz me on key concepts from my PDFs',
  'Build a study plan for this week',
  'Summarize the main topic in my notes',
];

export default function AssistantDrawer({ open, onClose }) {
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  if (!open) return null;

  const runRoute = async (text) => {
    const q = (text ?? query).trim();
    if (!q) return;
    setLoading(true);
    setError('');
    try {
      const res = await api.assistant.route({ query: q });
      setResult(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    runRoute(query);
  };

  const openDestination = () => {
    if (!result) return;
    onClose();
    if (result.capability === 'tutor') navigate('/chat');
    else if (result.capability === 'quiz') navigate('/quizzes');
    else if (result.capability === 'progress') navigate('/progress');
    else if (result.capability === 'planner') navigate('/planner');
    else navigate('/quizzes');
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="absolute inset-0 bg-[#101828]/50 backdrop-blur-[2px]" onClick={onClose} />
      <aside className="relative z-10 flex h-full w-full max-w-md flex-col bg-[#FFFFFF] shadow-2xl border-l border-[#E2E8F0] dark:bg-[#101828] dark:border-slate-700/80">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#E2E8F0] dark:border-slate-700/80">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#F5F3FF] text-[#8B5CF6] dark:bg-[#8B5CF6]/20 dark:text-[#C4B5FD]">
              <Sparkles className="h-4.5 w-4.5" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-[#172033] dark:text-white">
                Smart Workflow Assistant
              </h2>
              <p className="text-xs text-[#64748B] dark:text-slate-400">
                Routes to Tutor, Quiz, Evaluator, Progress, or Planner
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#F8FAFC] hover:text-[#172033] dark:hover:bg-slate-800 cursor-pointer"
            aria-label="Close assistant drawer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-[#64748B] dark:text-slate-400 mb-2">
              Try a routed request
            </p>
            <div className="grid grid-cols-1 gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => {
                    setQuery(s);
                    runRoute(s);
                  }}
                  className="text-left rounded-xl border border-[#E2E8F0] px-3.5 py-2.5 text-xs font-medium text-[#172033] hover:border-[#8B5CF6] hover:bg-[#F5F3FF] dark:border-slate-700 dark:text-slate-200 dark:hover:bg-[#8B5CF6]/15 dark:hover:border-[#8B5CF6]/60 cursor-pointer"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>

          {error && (
            <div className="flex items-start gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3 text-xs text-[#B91C1C] dark:border-[#DC2626]/40 dark:bg-[#DC2626]/15 dark:text-red-300">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-[#DC2626]" />
              <span>{error}</span>
            </div>
          )}

          {result && (
            <div className="space-y-4">
              <div className="rounded-2xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 dark:border-slate-700/80 dark:bg-[#172033]">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#8B5CF6] px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-white">
                    {result.capability}
                  </span>
                  <span className="inline-flex items-center gap-1 font-mono text-[11px] text-[#64748B] dark:text-slate-400">
                    <GitBranch className="h-3 w-3" />
                    {result.engine}
                  </span>
                </div>
                <p className="text-sm text-[#172033] dark:text-slate-100 whitespace-pre-wrap leading-relaxed">
                  {result.summary}
                </p>

                {result.payload?.citations?.length > 0 && (
                  <CitationChips citations={result.payload.citations} />
                )}

                <button
                  onClick={openDestination}
                  className="mt-3.5 inline-flex items-center gap-1.5 text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8] dark:text-[#60A5FA] cursor-pointer"
                >
                  Open {result.capability} workspace
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>

              <div>
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B] dark:text-slate-400 mb-2">
                  Workflow Execution Trace
                </h3>
                <ol className="space-y-2">
                  {(result.trace || []).map((t, idx) => (
                    <li
                      key={`${t.step}-${idx}`}
                      className="flex items-start gap-2.5 rounded-xl border border-[#E2E8F0] bg-[#FFFFFF] p-2.5 text-xs dark:border-slate-700/80 dark:bg-[#172033]"
                    >
                      {t.status === 'error' ? (
                        <AlertCircle className="h-4 w-4 text-[#DC2626] shrink-0 mt-0.5" />
                      ) : (
                        <CheckCircle2 className="h-4 w-4 text-[#16A34A] shrink-0 mt-0.5" />
                      )}
                      <div>
                        <span className="font-mono font-semibold text-[#172033] dark:text-slate-100">
                          {t.step}
                        </span>
                        <p className="text-[#64748B] dark:text-slate-400 mt-0.5">{t.detail}</p>
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
            </div>
          )}
        </div>

        <form
          onSubmit={handleSubmit}
          className="border-t border-[#E2E8F0] p-4 flex items-center gap-2 dark:border-slate-700/80"
        >
          <input
            type="text"
            className="input-field"
            placeholder="Ask, quiz me, check progress, or plan..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button type="submit" disabled={loading || !query.trim()} className="btn-primary px-3.5">
            <Send className="h-4 w-4" />
          </button>
        </form>
      </aside>
    </div>
  );
}
