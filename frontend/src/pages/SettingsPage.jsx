import React from 'react';
import { useOutletContext } from 'react-router-dom';
import { ShieldCheck, Database, Server, Lock, User } from 'lucide-react';

export default function SettingsPage({ user }) {
  const { health } = useOutletContext() || {};
  const privacy = health?.privacy || {};

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
          Settings & Privacy Disclosure
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Review your account details, system configuration, and which AI provider processes your
          uploaded study materials.
        </p>
      </div>

      {/* Account */}
      <section className="card p-6 space-y-4">
        <div className="flex items-center gap-2">
          <User className="h-4.5 w-4.5 text-teal-600" />
          <h2 className="text-base font-semibold text-slate-900 dark:text-white">Account</h2>
        </div>
        <div className="grid sm:grid-cols-2 gap-4 text-sm">
          <div>
            <div className="text-xs text-slate-500">Full Name</div>
            <div className="font-medium text-slate-900 dark:text-white mt-0.5">{user?.name}</div>
          </div>
          <div>
            <div className="text-xs text-slate-500">Email</div>
            <div className="font-medium text-slate-900 dark:text-white mt-0.5">{user?.email}</div>
          </div>
        </div>
      </section>

      {/* External AI Provider Disclosure (Blueprint Section 11) */}
      <section className="card p-6 space-y-3 border-teal-200 dark:border-teal-900">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-teal-600" />
          <h2 className="text-base font-semibold text-slate-900 dark:text-white">
            AI Data Processing & Privacy
          </h2>
        </div>
        <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
          {privacy.notice || 'Unable to reach backend health endpoint.'}
        </p>
        <div className="grid sm:grid-cols-3 gap-3 pt-2 text-xs">
          <div className="rounded-xl bg-slate-50 p-3 dark:bg-slate-900/60">
            <div className="text-slate-500">LLM Provider</div>
            <div className="font-mono font-semibold text-slate-900 dark:text-white mt-0.5">
              {privacy.ai_provider || '—'}
            </div>
          </div>
          <div className="rounded-xl bg-slate-50 p-3 dark:bg-slate-900/60">
            <div className="text-slate-500">Embedding Provider</div>
            <div className="font-mono font-semibold text-slate-900 dark:text-white mt-0.5">
              {privacy.embedding_provider || '—'}
            </div>
          </div>
          <div className="rounded-xl bg-slate-50 p-3 dark:bg-slate-900/60">
            <div className="text-slate-500">External Processor</div>
            <div className="font-semibold text-slate-900 dark:text-white mt-0.5">
              {privacy.external_data_processor || '—'}
            </div>
          </div>
        </div>
        <p className="text-xs text-slate-500 pt-1">
          To switch between local offline mode, Google Gemini, or OpenAI, update{' '}
          <code className="font-mono bg-slate-100 px-1.5 py-0.5 rounded dark:bg-slate-800">.env</code>{' '}
          on the backend and restart FastAPI. Never commit API keys to Git.
        </p>
      </section>

      {/* Runtime & Limits */}
      <section className="card p-6 space-y-4">
        <div className="flex items-center gap-2">
          <Server className="h-4.5 w-4.5 text-teal-600" />
          <h2 className="text-base font-semibold text-slate-900 dark:text-white">
            Backend Runtime & Limits
          </h2>
        </div>
        <div className="grid sm:grid-cols-2 gap-3 text-xs">
          <div className="flex items-center gap-2.5 rounded-xl border border-slate-200 p-3 dark:border-slate-800">
            <Database className="h-4 w-4 text-slate-500" />
            <div>
              <div className="text-slate-500">Database Dialect</div>
              <div className="font-mono font-semibold">{health?.database?.dialect || '—'}</div>
            </div>
          </div>
          <div className="flex items-center gap-2.5 rounded-xl border border-slate-200 p-3 dark:border-slate-800">
            <Lock className="h-4 w-4 text-slate-500" />
            <div>
              <div className="text-slate-500">Vector Store Backend</div>
              <div className="font-mono font-semibold">{health?.vector_store || '—'}</div>
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
            <div className="text-slate-500">Max Upload Size</div>
            <div className="font-mono font-semibold">
              {health?.limits?.max_upload_size_mb ?? '—'} MB
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
            <div className="text-slate-500">RAG Top-K Chunks</div>
            <div className="font-mono font-semibold">{health?.limits?.rag_top_k ?? '—'}</div>
          </div>
        </div>
      </section>
    </div>
  );
}
