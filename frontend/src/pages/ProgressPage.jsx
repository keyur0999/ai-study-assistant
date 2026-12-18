import React, { useEffect, useState } from 'react';
import { BarChart3, Info, AlertTriangle } from 'lucide-react';
import { api } from '../services/api.js';
import StatusBadge from '../components/StatusBadge.jsx';

export default function ProgressPage() {
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    api.progress
      .summary()
      .then(setSummary)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="text-sm text-slate-500 py-10">Loading progress analytics...</div>;
  if (error) return <div className="text-sm text-rose-600 py-10">{error}</div>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
          Progress & Weak-Topic Detection
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Topic-level accuracy, recency, and evidence counts across all submitted quizzes.
        </p>
      </div>

      {/* Rule Disclosure */}
      <div className="flex items-start gap-2.5 rounded-2xl border border-teal-200 bg-teal-50/70 p-4 text-xs text-teal-900 dark:border-teal-900 dark:bg-teal-950/40 dark:text-teal-200">
        <Info className="h-4 w-4 shrink-0 mt-0.5 text-teal-600" />
        <span>
          <strong>Weak-topic rule:</strong> {summary.weak_topic_rule}
        </span>
      </div>

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Overall Accuracy', value: `${summary.overall_accuracy_pct.toFixed(1)}%` },
          { label: 'Avg Quiz Score', value: `${summary.average_quiz_score_pct.toFixed(1)}%` },
          { label: 'Quiz Attempts', value: summary.total_attempts },
          { label: 'Questions Answered', value: summary.total_questions_answered },
        ].map((k) => (
          <div key={k.label} className="card p-5">
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
              {k.label}
            </div>
            <div className="mt-2 text-3xl font-bold text-slate-900 dark:text-white">{k.value}</div>
          </div>
        ))}
      </div>

      {/* Score Trend Bar Chart */}
      <div className="card p-6">
        <div className="flex items-center gap-2 mb-4">
          <BarChart3 className="h-4.5 w-4.5 text-teal-600" />
          <h2 className="text-base font-semibold text-slate-900 dark:text-white">
            Quiz Score Trend
          </h2>
        </div>
        {summary.recent_trends.length === 0 ? (
          <p className="text-sm text-slate-500 py-8 text-center">
            Submit a quiz to see your score history chart.
          </p>
        ) : (
          <div className="flex items-end gap-3 h-44 pt-4 px-1 overflow-x-auto">
            {summary.recent_trends.map((pt, i) => (
              <div key={`${pt.date}-${i}`} className="flex flex-col items-center min-w-[48px] flex-1 gap-1.5">
                <span className="text-[11px] font-mono font-semibold text-slate-700 dark:text-slate-200">
                  {pt.score.toFixed(0)}%
                </span>
                <div className="w-full max-w-[44px] h-28 rounded-lg bg-slate-100 dark:bg-slate-800 flex items-end overflow-hidden">
                  <div
                    className={`w-full rounded-t-lg transition-all ${
                      pt.score >= 75
                        ? 'bg-emerald-500'
                        : pt.score >= 50
                        ? 'bg-amber-500'
                        : 'bg-rose-500'
                    }`}
                    style={{ height: `${Math.max(6, pt.score)}%` }}
                    title={`${pt.quiz_title}: ${pt.score}%`}
                  />
                </div>
                <span className="text-[10px] text-slate-400 truncate max-w-[60px]">
                  #{i + 1}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Topic Performance Table */}
      <div className="card overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900 dark:text-white">
            Topic Breakdown ({summary.topics.length})
          </h2>
          {summary.weak_topics.length > 0 && (
            <span className="inline-flex items-center gap-1 text-xs font-semibold text-rose-600 dark:text-rose-400">
              <AlertTriangle className="h-3.5 w-3.5" />
              {summary.weak_topics.length} weak topic(s)
            </span>
          )}
        </div>
        {summary.topics.length === 0 ? (
          <p className="text-sm text-slate-500 p-8 text-center">
            No topic data yet. Take a quiz to start tracking performance.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:bg-slate-900/60 dark:text-slate-400">
                <tr>
                  <th className="px-6 py-3">Topic</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Accuracy</th>
                  <th className="px-6 py-3">Evidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {summary.topics.map((t) => (
                  <tr key={t.topic}>
                    <td className="px-6 py-3.5 font-semibold text-slate-900 dark:text-white">
                      {t.topic}
                    </td>
                    <td className="px-4 py-3.5">
                      <StatusBadge status={t.status_label} />
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex items-center gap-2.5 min-w-[140px]">
                        <div className="h-2 flex-1 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                          <div
                            className={`h-full rounded-full ${
                              t.is_weak
                                ? 'bg-rose-500'
                                : t.accuracy_pct >= 80
                                ? 'bg-emerald-500'
                                : 'bg-teal-500'
                            }`}
                            style={{ width: `${t.accuracy_pct}%` }}
                          />
                        </div>
                        <span className="font-mono text-xs font-semibold w-10 text-right">
                          {t.accuracy_pct.toFixed(0)}%
                        </span>
                      </div>
                    </td>
                    <td className="px-6 py-3.5 text-xs text-slate-600 dark:text-slate-400">
                      {t.evidence}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
