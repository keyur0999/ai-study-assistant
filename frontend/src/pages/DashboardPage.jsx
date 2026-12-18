import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  FileText,
  MessageSquareText,
  ClipboardCheck,
  CalendarRange,
  AlertTriangle,
  ArrowRight,
  Target,
  Upload,
} from 'lucide-react';
import { api } from '../services/api.js';
import StatusBadge from '../components/StatusBadge.jsx';

export default function DashboardPage({ user }) {
  const [docs, setDocs] = useState([]);
  const [progress, setProgress] = useState(null);
  const [plans, setPlans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    Promise.all([api.documents.list(), api.progress.summary(), api.studyPlans.list()])
      .then(([docRes, progRes, planRes]) => {
        setDocs(docRes.documents || []);
        setProgress(progRes);
        setPlans(planRes || []);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const activeTasks = plans
    .flatMap((p) => (p.tasks || []).map((t) => ({ ...t, planTitle: p.title })))
    .filter((t) => t.status !== 'completed')
    .slice(0, 4);

  const stats = [
    {
      label: 'Documents Ready',
      value: progress ? progress.completed_documents : 0,
      sub: `${docs.length} uploaded total`,
      Icon: FileText,
      accent: 'text-[#0F3557] bg-navy-50 dark:bg-navy-900/50 dark:text-sky-300',
    },
    {
      label: 'Quiz Accuracy',
      value: progress ? `${progress.overall_accuracy_pct.toFixed(0)}%` : '0%',
      sub: `${progress?.total_questions_answered ?? 0} questions answered`,
      Icon: Target,
      accent: 'text-teal-700 bg-teal-50 dark:bg-teal-950/60 dark:text-teal-300',
    },
    {
      label: 'Weak Topics',
      value: progress ? progress.weak_topics.length : 0,
      sub: 'Backed by min. attempts',
      Icon: AlertTriangle,
      accent: 'text-rose-700 bg-rose-50 dark:bg-rose-950/50 dark:text-rose-300',
    },
    {
      label: 'Open Plan Tasks',
      value: plans.reduce((acc, p) => acc + Math.max(0, p.total_tasks - p.completed_tasks), 0),
      sub: `${plans.length} study plan(s)`,
      Icon: CalendarRange,
      accent: 'text-amber-700 bg-amber-50 dark:bg-amber-950/50 dark:text-amber-300',
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Welcome back, {user?.name?.split(' ')[0] || 'Student'}
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Track your uploaded material, grounded study chats, quiz accuracy, and revision plan.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Link to="/documents" className="btn-secondary">
            <Upload className="h-4 w-4" />
            Upload PDF
          </Link>
          <Link to="/chat" className="btn-primary">
            <MessageSquareText className="h-4 w-4" />
            Ask Study Chat
          </Link>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {stats.map(({ label, value, sub, Icon, accent }) => (
          <div key={label} className="card p-5 flex items-start justify-between">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                {label}
              </div>
              <div className="mt-2 text-3xl font-bold text-slate-900 dark:text-white">
                {loading ? '—' : value}
              </div>
              <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">{sub}</div>
            </div>
            <div className={`rounded-xl p-2.5 ${accent}`}>
              <Icon className="h-5 w-5" />
            </div>
          </div>
        ))}
      </div>

      {/* Quick Actions */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {[
          {
            to: '/documents',
            title: '1. Upload & Index PDFs',
            desc: 'Extract clean page-by-page text, chunk passages, and index vectors.',
            Icon: FileText,
          },
          {
            to: '/chat',
            title: '2. Ask with Citations',
            desc: 'Receive grounded answers pointing directly to supporting pages.',
            Icon: MessageSquareText,
          },
          {
            to: '/quizzes',
            title: '3. Practice & Diagnose',
            desc: 'Generate validated MCQs and short answers to reveal weak topics.',
            Icon: ClipboardCheck,
          },
        ].map(({ to, title, desc, Icon }) => (
          <Link
            key={to}
            to={to}
            className="card p-5 group hover:border-teal-400 dark:hover:border-teal-600 transition-colors"
          >
            <div className="flex items-center justify-between">
              <div className="rounded-xl bg-teal-50 p-2 text-teal-700 dark:bg-teal-950/60 dark:text-teal-300">
                <Icon className="h-5 w-5" />
              </div>
              <ArrowRight className="h-4 w-4 text-slate-400 group-hover:text-teal-600 group-hover:translate-x-0.5 transition-all" />
            </div>
            <h2 className="mt-3.5 text-sm font-semibold text-slate-900 dark:text-white">{title}</h2>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400 leading-relaxed">{desc}</p>
          </Link>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Recent Documents */}
        <section className="card p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-slate-900 dark:text-white">
              Recent Study Documents
            </h2>
            <Link
              to="/documents"
              className="text-xs font-semibold text-teal-700 hover:underline dark:text-teal-400"
            >
              View all
            </Link>
          </div>
          {loading ? (
            <div className="text-sm text-slate-500 py-6 text-center">Loading documents...</div>
          ) : docs.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 p-6 text-center dark:border-slate-700">
              <p className="text-sm font-medium text-slate-700 dark:text-slate-300">
                No PDFs uploaded yet
              </p>
              <p className="text-xs text-slate-500 mt-1">
                Upload lecture notes or textbooks to unlock RAG chat and quizzes.
              </p>
              <Link to="/documents" className="btn-primary mt-4 text-xs">
                Upload your first PDF
              </Link>
            </div>
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {docs.slice(0, 5).map((doc) => (
                <li key={doc.id} className="flex items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium text-slate-800 dark:text-slate-100">
                      {doc.filename}
                    </div>
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      {doc.page_count} page(s) · {doc.chunk_count} chunk(s)
                    </div>
                  </div>
                  <StatusBadge status={doc.status} />
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Weak Topics & Plan Tasks */}
        <section className="card p-5 space-y-5">
          <div>
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-semibold text-slate-900 dark:text-white">
                Topics Needing Revision
              </h2>
              <Link
                to="/progress"
                className="text-xs font-semibold text-teal-700 hover:underline dark:text-teal-400"
              >
                Progress details
              </Link>
            </div>
            {progress?.weak_topics?.length ? (
              <div className="space-y-2">
                {progress.weak_topics.slice(0, 3).map((t) => (
                  <div
                    key={t.topic}
                    className="rounded-xl border border-rose-200/70 bg-rose-50/50 p-3 dark:border-rose-900/50 dark:bg-rose-950/30"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-slate-900 dark:text-white">
                        {t.topic}
                      </span>
                      <span className="text-xs font-bold text-rose-700 dark:text-rose-300">
                        {t.accuracy_pct.toFixed(0)}%
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">{t.evidence}</p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500 dark:text-slate-400 rounded-xl bg-slate-50 p-3.5 dark:bg-slate-800/50">
                No confirmed weak topics yet. {progress?.weak_topic_rule}
              </p>
            )}
          </div>

          <div className="border-t border-slate-100 pt-4 dark:border-slate-800">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                Upcoming Revision Tasks
              </h2>
              <Link
                to="/planner"
                className="text-xs font-semibold text-teal-700 hover:underline dark:text-teal-400"
              >
                Open planner
              </Link>
            </div>
            {activeTasks.length ? (
              <ul className="space-y-2">
                {activeTasks.map((t) => (
                  <li
                    key={t.id}
                    className="flex items-center justify-between gap-2 rounded-xl border border-slate-200/80 px-3 py-2 text-xs dark:border-slate-800"
                  >
                    <div className="min-w-0">
                      <span className="font-semibold text-slate-800 dark:text-slate-100">
                        {t.topic}
                      </span>
                      <span className="text-slate-500 dark:text-slate-400">
                        {' '}
                        · {t.estimated_minutes}m · due {t.due_date}
                      </span>
                    </div>
                    <StatusBadge status={t.priority} />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Create a personalized revision plan to schedule weak topics around your deadlines.
              </p>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
