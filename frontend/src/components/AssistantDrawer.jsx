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
      <div className="absolute inset-0 bg-slate-900/40 backdrop-blur-[2px]" onClick={onClose} />
      <aside className="relative z-10 flex h-full w-full max-w-md flex-col bg-white shadow-2xl border-l border-slate-200 dark:bg-[#0F172A] dark:border-slate-800">
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-50 text-teal-700 dark:bg-teal-950/70 dark:text-teal-300">
              <Sparkles className="h-4.5 w-4.5" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                Smart Workflow Assistant
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Routes to Tutor, Quiz, Evaluator, Progress, or Planner
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
            aria-label="Close assistant drawer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400 mb-2">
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
                  className="text-left rounded-xl border border-slate-200 px-3.5 py-2.5 text-xs font-medium text-slate-700 hover:border-teal-400 hover:bg-teal-50/40 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800 cursor-pointer"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>

          {error && (
            <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {result && (
            <div className="space-y-4">
              <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-900/60">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#0F3557] px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-white dark:bg-teal-600">
                    {result.capability}
                  </span>
                  <span className="inline-flex items-center gap-1 font-mono text-[11px] text-slate-500 dark:text-slate-400">
                    <GitBranch className="h-3 w-3" />
                    {result.engine}
                  </span>
                </div>
                <p className="text-sm text-slate-800 dark:text-slate-100 whitespace-pre-wrap leading-relaxed">
                  {result.summary}
                </p>

                {result.payload?.citations?.length > 0 && (
                  <CitationChips citations={result.payload.citations} />
                )}

                <button
                  onClick={openDestination}
                  className="mt-3.5 inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700 hover:text-teal-800 dark:text-teal-400 cursor-pointer"
                >
                  Open {result.capability} workspace
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>

              <div>
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-2">
                  Workflow Execution Trace
                </h3>
                <ol className="space-y-2">
                  {(result.trace || []).map((t, idx) => (
                    <li
                      key={`${t.step}-${idx}`}
                      className="flex items-start gap-2.5 rounded-xl border border-slate-200/80 bg-white p-2.5 text-xs dark:border-slate-800 dark:bg-slate-900"
                    >
                      {t.status === 'error' ? (
                        <AlertCircle className="h-4 w-4 text-rose-500 shrink-0 mt-0.5" />
                      ) : (
                        <CheckCircle2 className="h-4 w-4 text-teal-600 shrink-0 mt-0.5" />
                      )}
                      <div>
                        <span className="font-mono font-semibold text-slate-800 dark:text-slate-100">
                          {t.step}
                        </span>
                        <p className="text-slate-600 dark:text-slate-400 mt-0.5">{t.detail}</p>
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
          className="border-t border-slate-200 p-4 flex items-center gap-2 dark:border-slate-800"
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
