import React from 'react';
import { CheckCircle2, Clock, Loader2, AlertCircle, AlertTriangle, TrendingUp } from 'lucide-react';

const STATUS_MAP = {
  completed: {
    label: 'Completed',
    classes: 'bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0] dark:bg-[#16A34A]/15 dark:text-green-300 dark:border-[#16A34A]/40',
    Icon: CheckCircle2,
  },
  processing: {
    label: 'Processing',
    classes: 'bg-[#EFF6FF] text-[#1D4ED8] border-[#BFDBFE] dark:bg-[#2563EB]/15 dark:text-blue-300 dark:border-[#2563EB]/40',
    Icon: Loader2,
    spin: true,
  },
  queued: {
    label: 'Queued',
    classes: 'bg-[#F8FAFC] text-[#64748B] border-[#E2E8F0] dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
    Icon: Clock,
  },
  failed: {
    label: 'Failed',
    classes: 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA] dark:bg-[#DC2626]/15 dark:text-red-300 dark:border-[#DC2626]/40',
    Icon: AlertCircle,
  },
  needs_revision: {
    label: 'Needs Revision',
    classes: 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA] dark:bg-[#DC2626]/15 dark:text-red-300 dark:border-[#DC2626]/40',
    Icon: AlertTriangle,
  },
  developing: {
    label: 'Developing',
    classes: 'bg-[#FFFBEB] text-[#B45309] border-[#FDE68A] dark:bg-[#F59E0B]/15 dark:text-amber-300 dark:border-[#F59E0B]/40',
    Icon: TrendingUp,
  },
  strong: {
    label: 'Strong',
    classes: 'bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0] dark:bg-[#16A34A]/15 dark:text-green-300 dark:border-[#16A34A]/40',
    Icon: CheckCircle2,
  },
  insufficient_data: {
    label: 'More Practice Needed',
    classes: 'bg-[#F8FAFC] text-[#64748B] border-[#E2E8F0] dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
    Icon: Clock,
  },
  high: {
    label: 'High',
    classes: 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA] dark:bg-[#DC2626]/15 dark:text-red-300 dark:border-[#DC2626]/40',
  },
  medium: {
    label: 'Medium',
    classes: 'bg-[#FFFBEB] text-[#B45309] border-[#FDE68A] dark:bg-[#F59E0B]/15 dark:text-amber-300 dark:border-[#F59E0B]/40',
  },
  low: {
    label: 'Low',
    classes: 'bg-[#F8FAFC] text-[#64748B] border-[#E2E8F0] dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
  },
};

export default function StatusBadge({ status, labelOverride }) {
  const cfg = STATUS_MAP[status] || {
    label: status || 'Unknown',
    classes: 'bg-[#F8FAFC] text-[#64748B] border-[#E2E8F0] dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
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
