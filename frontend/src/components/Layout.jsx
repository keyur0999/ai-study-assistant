import React, { useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  LayoutDashboard,
  FileText,
  MessageSquareText,
  ClipboardCheck,
  BarChart3,
  CalendarRange,
  Settings,
  LogOut,
  Moon,
  Sun,
  Menu,
  X,
  Sparkles,
  GraduationCap,
  ShieldCheck,
} from 'lucide-react';
import { api } from '../services/api.js';
import AssistantDrawer from './AssistantDrawer.jsx';

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', Icon: LayoutDashboard, end: true },
  { to: '/documents', label: 'Documents', Icon: FileText },
  { to: '/chat', label: 'RAG Study Chat', Icon: MessageSquareText },
  { to: '/quizzes', label: 'Quizzes', Icon: ClipboardCheck },
  { to: '/progress', label: 'Progress', Icon: BarChart3 },
  { to: '/planner', label: 'Study Planner', Icon: CalendarRange },
  { to: '/settings', label: 'Settings', Icon: Settings },
];

export default function Layout({ user, onLogout, dark, onToggleDark }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [health, setHealth] = useState(null);

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
  }, []);

  const aiLabel = health?.privacy?.ai_provider
    ? health.privacy.ai_provider === 'local'
      ? 'Local Offline Mode'
      : `${health.privacy.ai_provider.toUpperCase()} Connected`
    : 'Checking API...';

  const initials = (user?.name || 'S')
    .split(' ')
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="flex min-h-screen bg-[#F8FAFC] dark:bg-[#101828]">
      {/* Mobile backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-[#101828]/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-800 bg-[#101828] transition-transform duration-200 lg:static lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 items-center justify-between px-5 border-b border-white/10">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#2563EB] text-white">
              <GraduationCap className="h-5 w-5" />
            </div>
            <div className="leading-tight">
              <div className="text-sm font-bold text-white">Study Assistant</div>
              <div className="text-[11px] font-medium text-[#A78BFA]">
                Grounded AI Tutor
              </div>
            </div>
          </div>
          <button
            onClick={() => setSidebarOpen(false)}
            className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white lg:hidden"
            aria-label="Close menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map(({ to, label, Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium ${
                  isActive
                    ? 'bg-[#2563EB] text-white shadow-sm'
                    : 'text-slate-300 hover:bg-white/8 hover:text-white'
                }`
              }
            >
              <Icon className="h-4.5 w-4.5 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-white/10 p-4 space-y-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#8B5CF6]/20 text-xs font-bold text-[#DDD6FE] ring-1 ring-[#8B5CF6]/40">
              {initials}
            </div>
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold text-white">
                {user?.name || 'Student'}
              </div>
              <div className="truncate text-xs text-slate-400">
                {user?.email}
              </div>
            </div>
          </div>
          <button
            onClick={onLogout}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-white/10 px-3 py-2 text-xs font-medium text-slate-300 hover:bg-[#DC2626]/15 hover:border-[#DC2626]/40 hover:text-red-300 cursor-pointer"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-[#E2E8F0] bg-[#FFFFFF]/95 px-4 sm:px-6 backdrop-blur-md dark:border-slate-700/80 dark:bg-[#101828]/95">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg p-2 text-[#64748B] hover:bg-slate-100 hover:text-[#172033] lg:hidden dark:text-slate-300 dark:hover:bg-slate-800"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div
              className="inline-flex items-center gap-1.5 rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1 text-xs font-medium text-[#172033] dark:border-slate-700 dark:bg-[#172033] dark:text-slate-200"
              title={health?.privacy?.notice || 'Checking backend status'}
            >
              <ShieldCheck className="h-3.5 w-3.5 text-[#16A34A]" />
              <span>{aiLabel}</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setAssistantOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#DDD6FE] bg-[#F5F3FF] px-3 py-2 text-xs font-semibold text-[#6D28D9] hover:bg-[#EDE9FE] focus:outline-none focus:ring-2 focus:ring-[#8B5CF6]/35 dark:border-[#8B5CF6]/40 dark:bg-[#8B5CF6]/15 dark:text-[#DDD6FE] dark:hover:bg-[#8B5CF6]/25 cursor-pointer"
            >
              <Sparkles className="h-3.5 w-3.5 text-[#8B5CF6]" />
              <span className="hidden sm:inline">Smart Assistant</span>
            </button>
            <button
              onClick={onToggleDark}
              className="rounded-xl border border-[#E2E8F0] p-2 text-[#64748B] hover:bg-[#F8FAFC] hover:text-[#172033] dark:border-slate-700 dark:text-slate-300 dark:hover:bg-[#172033] cursor-pointer"
              aria-label="Toggle dark mode"
            >
              {dark ? <Sun className="h-4.5 w-4.5" /> : <Moon className="h-4.5 w-4.5" />}
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 p-4 sm:p-6 lg:p-8">
          <Outlet context={{ health }} />
        </main>
      </div>

      <AssistantDrawer open={assistantOpen} onClose={() => setAssistantOpen(false)} />
    </div>
  );
}
