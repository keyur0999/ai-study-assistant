import React from 'react';
import { useOutletContext } from 'react-router-dom';
import { ShieldCheck, Database, Server, Lock, User } from 'lucide-react';

export default function SettingsPage({ user }) {
  const { health } = useOutletContext() || {};
  const privacy = health?.privacy || {};

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-[#172033] dark:text-white">
          Settings & Privacy Disclosure
        </h1>
        <p className="mt-1 text-sm text-[#64748B] dark:text-slate-400">
          Review your account details, system configuration, and which AI provider processes your
          uploaded study materials.
        </p>
      </div>

      {/* Account */}
      <section className="card p-6 space-y-4">
        <div className="flex items-center gap-2">
          <User className="h-4.5 w-4.5 text-[#2563EB]" />
          <h2 className="text-base font-semibold text-[#172033] dark:text-white">Account</h2>
        </div>
        <div className="grid sm:grid-cols-2 gap-4 text-sm">
          <div>
            <div className="text-xs text-[#64748B]">Full Name</div>
            <div className="font-medium text-[#172033] dark:text-white mt-0.5">{user?.name}</div>
          </div>
          <div>
            <div className="text-xs text-[#64748B]">Email</div>
            <div className="font-medium text-[#172033] dark:text-white mt-0.5">{user?.email}</div>
          </div>
        </div>
      </section>

      {/* External AI Provider Disclosure (Blueprint Section 11) */}
      <section className="card p-6 space-y-3 border-[#DDD6FE] dark:border-[#8B5CF6]/40">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-[#8B5CF6]" />
          <h2 className="text-base font-semibold text-[#172033] dark:text-white">
            AI Data Processing & Privacy
          </h2>
        </div>
        <p className="text-sm text-[#172033] dark:text-slate-300 leading-relaxed">
          {privacy.notice || 'Unable to reach backend health endpoint.'}
        </p>
        <div className="grid sm:grid-cols-3 gap-3 pt-2 text-xs">
          <div className="rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] p-3 dark:bg-[#101828] dark:border-slate-700/80">
            <div className="text-[#64748B]">LLM Provider</div>
            <div className="font-mono font-semibold text-[#172033] dark:text-white mt-0.5">
              {privacy.ai_provider || '—'}
            </div>
          </div>
          <div className="rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] p-3 dark:bg-[#101828] dark:border-slate-700/80">
            <div className="text-[#64748B]">Embedding Provider</div>
            <div className="font-mono font-semibold text-[#172033] dark:text-white mt-0.5">
              {privacy.embedding_provider || '—'}
            </div>
          </div>
          <div className="rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] p-3 dark:bg-[#101828] dark:border-slate-700/80">
            <div className="text-[#64748B]">External Processor</div>
            <div className="font-semibold text-[#172033] dark:text-white mt-0.5">
              {privacy.external_data_processor || '—'}
            </div>
          </div>
        </div>
        <p className="text-xs text-[#64748B] pt-1">
          To switch between local offline mode, Google Gemini, or OpenAI, update{' '}
          <code className="font-mono bg-[#F8FAFC] border border-[#E2E8F0] px-1.5 py-0.5 rounded dark:bg-[#101828] dark:border-slate-700">.env</code>{' '}
          on the backend and restart FastAPI. Never commit API keys to Git.
        </p>
      </section>

      {/* Runtime & Limits */}
      <section className="card p-6 space-y-4">
        <div className="flex items-center gap-2">
          <Server className="h-4.5 w-4.5 text-[#2563EB]" />
          <h2 className="text-base font-semibold text-[#172033] dark:text-white">
            Backend Runtime & Limits
          </h2>
        </div>
        <div className="grid sm:grid-cols-2 gap-3 text-xs">
          <div className="flex items-center gap-2.5 rounded-xl border border-[#E2E8F0] p-3 dark:border-slate-700/80">
            <Database className="h-4 w-4 text-[#64748B]" />
            <div>
              <div className="text-[#64748B]">Database Dialect</div>
              <div className="font-mono font-semibold text-[#172033] dark:text-white">{health?.database?.dialect || '—'}</div>
            </div>
          </div>
          <div className="flex items-center gap-2.5 rounded-xl border border-[#E2E8F0] p-3 dark:border-slate-700/80">
            <Lock className="h-4 w-4 text-[#64748B]" />
            <div>
              <div className="text-[#64748B]">Vector Store Backend</div>
              <div className="font-mono font-semibold text-[#172033] dark:text-white">{health?.vector_store || '—'}</div>
            </div>
          </div>
          <div className="rounded-xl border border-[#E2E8F0] p-3 dark:border-slate-700/80">
            <div className="text-[#64748B]">Max Upload Size</div>
            <div className="font-mono font-semibold text-[#172033] dark:text-white">
              {health?.limits?.max_upload_size_mb ?? '—'} MB
            </div>
          </div>
          <div className="rounded-xl border border-[#E2E8F0] p-3 dark:border-slate-700/80">
            <div className="text-[#64748B]">RAG Top-K Chunks</div>
            <div className="font-mono font-semibold text-[#172033] dark:text-white">{health?.limits?.rag_top_k ?? '—'}</div>
          </div>
        </div>
      </section>
    </div>
  );
}
