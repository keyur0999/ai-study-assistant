import React from 'react';
import { CheckCircle2, Clock, Loader2, AlertCircle, AlertTriangle, TrendingUp } from 'lucide-react';

const STATUS_MAP = {
  completed: {
    label: 'Completed',
    classes: 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-900',
    Icon: CheckCircle2,
  },
  processing: {
    label: 'Processing',
    classes: 'bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-950/50 dark:text-sky-300 dark:border-sky-900',
    Icon: Loader2,
    spin: true,
  },
  queued: {
    label: 'Queued',
    classes: 'bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
    Icon: Clock,
  },
  failed: {
    label: 'Failed',
    classes: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-900',
    Icon: AlertCircle,
  },
  needs_revision: {
    label: 'Needs Revision',
    classes: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-900',
    Icon: AlertTriangle,
  },
  developing: {
    label: 'Developing',
    classes: 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-900',
    Icon: TrendingUp,
  },
  strong: {
    label: 'Strong',
    classes: 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-900',
    Icon: CheckCircle2,
  },
  insufficient_data: {
    label: 'More Practice Needed',
    classes: 'bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
    Icon: Clock,
  },
  high: {
    label: 'High',
    classes: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-900',
  },
  medium: {
    label: 'Medium',
    classes: 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-900',
  },
  low: {
    label: 'Low',
    classes: 'bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
  },
};

export default function StatusBadge({ status, labelOverride }) {
  const cfg = STATUS_MAP[status] || {
    label: status || 'Unknown',
    classes: 'bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
  };
  const Icon = cfg.Icon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${cfg.classes}`}
    >
      {Icon && <Icon className={`h-3.5 w-3.5 ${cfg.spin ? 'animate-spin' : ''}`} />}
      {labelOverride || cfg.label}
    </span>
  );
}
