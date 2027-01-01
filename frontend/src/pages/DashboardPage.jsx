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
      accent: 'text-[#2563EB] bg-[#EFF6FF] dark:bg-[#2563EB]/20 dark:text-blue-300',
    },
    {
      label: 'Quiz Accuracy',
      value: progress ? `${progress.overall_accuracy_pct.toFixed(0)}%` : '0%',
      sub: `${progress?.total_questions_answered ?? 0} questions answered`,
      Icon: Target,
      accent: 'text-[#16A34A] bg-[#F0FDF4] dark:bg-[#16A34A]/20 dark:text-green-300',
    },
    {
      label: 'Weak Topics',
      value: progress ? progress.weak_topics.length : 0,
      sub: 'Backed by min. attempts',
      Icon: AlertTriangle,
      accent: 'text-[#DC2626] bg-[#FEF2F2] dark:bg-[#DC2626]/20 dark:text-red-300',
    },
    {
      label: 'Open Plan Tasks',
      value: plans.reduce((acc, p) => acc + Math.max(0, p.total_tasks - p.completed_tasks), 0),
      sub: `${plans.length} study plan(s)`,
      Icon: CalendarRange,
      accent: 'text-[#F59E0B] bg-[#FFFBEB] dark:bg-[#F59E0B]/20 dark:text-amber-300',
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#172033] dark:text-white">
            Welcome back, {user?.name?.split(' ')[0] || 'Student'}
          </h1>
          <p className="mt-1 text-sm text-[#64748B] dark:text-slate-400">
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
        <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-sm text-[#B91C1C] dark:border-[#DC2626]/40 dark:bg-[#DC2626]/15 dark:text-red-300">
          {error}
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {stats.map(({ label, value, sub, Icon, accent }) => (
          <div key={label} className="card p-5 flex items-start justify-between">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wide text-[#64748B] dark:text-slate-400">
                {label}
              </div>
              <div className="mt-2 text-3xl font-bold text-[#172033] dark:text-white">
                {loading ? '—' : value}
              </div>
              <div className="mt-1 text-xs text-[#64748B] dark:text-slate-400">{sub}</div>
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
            iconClass: 'bg-[#EFF6FF] text-[#2563EB] dark:bg-[#2563EB]/20 dark:text-blue-300',
          },
          {
            to: '/chat',
            title: '2. Ask with Citations',
            desc: 'Receive grounded answers pointing directly to supporting pages.',
            Icon: MessageSquareText,
            iconClass: 'bg-[#F5F3FF] text-[#8B5CF6] dark:bg-[#8B5CF6]/20 dark:text-[#C4B5FD]',
          },
          {
            to: '/quizzes',
            title: '3. Practice & Diagnose',
            desc: 'Generate validated MCQs and short answers to reveal weak topics.',
            Icon: ClipboardCheck,
            iconClass: 'bg-[#F5F3FF] text-[#8B5CF6] dark:bg-[#8B5CF6]/20 dark:text-[#C4B5FD]',
          },
        ].map(({ to, title, desc, Icon, iconClass }) => (
          <Link
            key={to}
            to={to}
            className="card p-5 group hover:border-[#2563EB] dark:hover:border-[#3B82F6] transition-colors"
          >
            <div className="flex items-center justify-between">
              <div className={`rounded-xl p-2 ${iconClass}`}>
                <Icon className="h-5 w-5" />
              </div>
              <ArrowRight className="h-4 w-4 text-[#64748B] group-hover:text-[#2563EB] group-hover:translate-x-0.5 transition-all" />
            </div>
            <h2 className="mt-3.5 text-sm font-semibold text-[#172033] dark:text-white">{title}</h2>
            <p className="mt-1 text-xs text-[#64748B] dark:text-slate-400 leading-relaxed">{desc}</p>
          </Link>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Recent Documents */}
        <section className="card p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-[#172033] dark:text-white">
              Recent Study Documents
            </h2>
            <Link
              to="/documents"
              className="text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8] hover:underline dark:text-[#60A5FA]"
            >
              View all
            </Link>
          </div>
          {loading ? (
            <div className="text-sm text-[#64748B] py-6 text-center">Loading documents...</div>
          ) : docs.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#E2E8F0] p-6 text-center dark:border-slate-700">
              <p className="text-sm font-medium text-[#172033] dark:text-slate-200">
                No PDFs uploaded yet
              </p>
              <p className="text-xs text-[#64748B] mt-1">
                Upload lecture notes or textbooks to unlock RAG chat and quizzes.
              </p>
              <Link to="/documents" className="btn-primary mt-4 text-xs">
                Upload your first PDF
              </Link>
            </div>
          ) : (
            <ul className="divide-y divide-[#E2E8F0] dark:divide-slate-700/80">
              {docs.slice(0, 5).map((doc) => (
                <li key={doc.id} className="flex items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium text-[#172033] dark:text-slate-100">
                      {doc.filename}
                    </div>
                    <div className="text-xs text-[#64748B] dark:text-slate-400">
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
              <h2 className="text-base font-semibold text-[#172033] dark:text-white">
                Topics Needing Revision
              </h2>
              <Link
                to="/progress"
                className="text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8] hover:underline dark:text-[#60A5FA]"
              >
                Progress details
              </Link>
            </div>
            {progress?.weak_topics?.length ? (
              <div className="space-y-2">
                {progress.weak_topics.slice(0, 3).map((t) => (
                  <div
                    key={t.topic}
                    className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3 dark:border-[#DC2626]/40 dark:bg-[#DC2626]/15"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-[#172033] dark:text-white">
                        {t.topic}
                      </span>
                      <span className="text-xs font-bold text-[#DC2626] dark:text-red-300">
                        {t.accuracy_pct.toFixed(0)}%
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-[#64748B] dark:text-slate-300">{t.evidence}</p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-[#64748B] dark:text-slate-400 rounded-xl bg-[#F8FAFC] p-3.5 dark:bg-[#101828]">
                No confirmed weak topics yet. {progress?.weak_topic_rule}
              </p>
            )}
          </div>

          <div className="border-t border-[#E2E8F0] pt-4 dark:border-slate-700/80">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-[#172033] dark:text-white">
                Upcoming Revision Tasks
              </h2>
              <Link
                to="/planner"
                className="text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8] hover:underline dark:text-[#60A5FA]"
              >
                Open planner
              </Link>
            </div>
            {activeTasks.length ? (
              <ul className="space-y-2">
                {activeTasks.map((t) => (
                  <li
                    key={t.id}
                    className="flex items-center justify-between gap-2 rounded-xl border border-[#E2E8F0] px-3 py-2 text-xs dark:border-slate-700/80"
                  >
                    <div className="min-w-0">
                      <span className="font-semibold text-[#172033] dark:text-slate-100">
                        {t.topic}
                      </span>
                      <span className="text-[#64748B] dark:text-slate-400">
                        {' '}
                        · {t.estimated_minutes}m · due {t.due_date}
                      </span>
                    </div>
                    <StatusBadge status={t.priority} />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-[#64748B] dark:text-slate-400">
                Create a personalized revision plan to schedule weak topics around your deadlines.
              </p>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
