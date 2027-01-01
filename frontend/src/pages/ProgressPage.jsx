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

  if (loading) return <div className="text-sm text-[#64748B] py-10">Loading progress analytics...</div>;
  if (error) return <div className="text-sm text-[#DC2626] py-10">{error}</div>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-[#172033] dark:text-white">
          Progress & Weak-Topic Detection
        </h1>
        <p className="mt-1 text-sm text-[#64748B] dark:text-slate-400">
          Topic-level accuracy, recency, and evidence counts across all submitted quizzes.
        </p>
      </div>

      {/* Rule Disclosure */}
      <div className="flex items-start gap-2.5 rounded-2xl border border-[#BFDBFE] bg-[#EFF6FF] p-4 text-xs text-[#1E3A8A] dark:border-[#2563EB]/40 dark:bg-[#2563EB]/15 dark:text-blue-200">
        <Info className="h-4 w-4 shrink-0 mt-0.5 text-[#2563EB]" />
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
            <div className="text-xs font-semibold uppercase tracking-wide text-[#64748B] dark:text-slate-400">
              {k.label}
            </div>
            <div className="mt-2 text-3xl font-bold text-[#172033] dark:text-white">{k.value}</div>
          </div>
        ))}
      </div>

      {/* Score Trend Bar Chart */}
      <div className="card p-6">
        <div className="flex items-center gap-2 mb-4">
          <BarChart3 className="h-4.5 w-4.5 text-[#2563EB]" />
          <h2 className="text-base font-semibold text-[#172033] dark:text-white">
            Quiz Score Trend
          </h2>
        </div>
        {summary.recent_trends.length === 0 ? (
          <p className="text-sm text-[#64748B] py-8 text-center">
            Submit a quiz to see your score history chart.
          </p>
        ) : (
          <div className="flex items-end gap-3 h-44 pt-4 px-1 overflow-x-auto">
            {summary.recent_trends.map((pt, i) => (
              <div key={`${pt.date}-${i}`} className="flex flex-col items-center min-w-[48px] flex-1 gap-1.5">
                <span className="text-[11px] font-mono font-semibold text-[#172033] dark:text-slate-200">
                  {pt.score.toFixed(0)}%
                </span>
                <div className="w-full max-w-[44px] h-28 rounded-lg bg-[#F8FAFC] dark:bg-[#101828] flex items-end overflow-hidden border border-[#E2E8F0] dark:border-slate-700/80">
                  <div
                    className={`w-full rounded-t-lg transition-all ${
                      pt.score >= 75
                        ? 'bg-[#16A34A]'
                        : pt.score >= 50
                        ? 'bg-[#F59E0B]'
                        : 'bg-[#DC2626]'
                    }`}
                    style={{ height: `${Math.max(6, pt.score)}%` }}
                    title={`${pt.quiz_title}: ${pt.score}%`}
                  />
                </div>
                <span className="text-[10px] text-[#64748B] truncate max-w-[60px]">
                  #{i + 1}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Topic Performance Table */}
      <div className="card overflow-hidden">
        <div className="px-6 py-4 border-b border-[#E2E8F0] dark:border-slate-700/80 flex items-center justify-between">
          <h2 className="text-base font-semibold text-[#172033] dark:text-white">
            Topic Breakdown ({summary.topics.length})
          </h2>
          {summary.weak_topics.length > 0 && (
            <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#DC2626] dark:text-red-400">
              <AlertTriangle className="h-3.5 w-3.5" />
              {summary.weak_topics.length} weak topic(s)
            </span>
          )}
        </div>
        {summary.topics.length === 0 ? (
          <p className="text-sm text-[#64748B] p-8 text-center">
            No topic data yet. Take a quiz to start tracking performance.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#F8FAFC] text-xs font-semibold uppercase tracking-wide text-[#64748B] dark:bg-[#101828]/70 dark:text-slate-400">
                <tr>
                  <th className="px-6 py-3">Topic</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Accuracy</th>
                  <th className="px-6 py-3">Evidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] dark:divide-slate-700/80">
                {summary.topics.map((t) => (
                  <tr key={t.topic}>
                    <td className="px-6 py-3.5 font-semibold text-[#172033] dark:text-white">
                      {t.topic}
                    </td>
                    <td className="px-4 py-3.5">
                      <StatusBadge status={t.status_label} />
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex items-center gap-2.5 min-w-[140px]">
                        <div className="h-2 flex-1 rounded-full bg-[#E2E8F0] dark:bg-slate-800 overflow-hidden">
                          <div
                            className={`h-full rounded-full ${
                              t.is_weak
                                ? 'bg-[#DC2626]'
                                : t.accuracy_pct >= 80
                                ? 'bg-[#16A34A]'
                                : 'bg-[#2563EB]'
                            }`}
                            style={{ width: `${t.accuracy_pct}%` }}
                          />
                        </div>
                        <span className="font-mono text-xs font-semibold w-10 text-right">
                          {t.accuracy_pct.toFixed(0)}%
                        </span>
                      </div>
                    </td>
                    <td className="px-6 py-3.5 text-xs text-[#64748B] dark:text-slate-400">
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
