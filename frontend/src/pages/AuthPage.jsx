import React, { useState } from 'react';
import { GraduationCap, BookOpenCheck, ShieldCheck, BarChart3, AlertCircle, Eye, EyeOff } from 'lucide-react';
import { api } from '../services/api.js';

export default function AuthPage({ onAuth }) {
  const [mode, setMode] = useState('login');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const data =
        mode === 'login'
          ? await api.auth.login(email, password)
          : await api.auth.register(name, email, password);
      onAuth(data.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const fillDemo = () => {
    setMode('login');
    setEmail('student@example.com');
    setPassword('DemoPass123!');
    setError('');
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-[#F8FAFC] dark:bg-[#101828]">
      {/* Left Brand Panel */}
      <div className="hidden lg:flex flex-col justify-between bg-[#101828] text-white p-12 relative overflow-hidden">
        <div className="absolute -right-24 -top-24 h-96 w-96 rounded-full bg-[#8B5CF6]/15 blur-3xl" />
        <div className="absolute -left-20 bottom-0 h-80 w-80 rounded-full bg-[#2563EB]/20 blur-3xl" />

        <div className="relative flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[#2563EB] text-white">
            <GraduationCap className="h-6 w-6" />
          </div>
          <div>
            <div className="text-lg font-bold tracking-tight">AI Study Assistant</div>
            <div className="text-xs text-[#A78BFA] font-medium">Grounded Personal Tutor</div>
          </div>
        </div>

        <div className="relative space-y-6 max-w-md">
          <h1 className="text-4xl font-bold leading-tight tracking-tight">
            Learn strictly from your own study material.
          </h1>
          <p className="text-slate-300 text-base leading-relaxed">
            Upload PDFs, ask questions backed by verifiable page citations, generate validated
            quizzes, pinpoint weak topics with evidence, and build focused revision schedules.
          </p>

          <div className="space-y-3 pt-2">
            {[
              {
                Icon: BookOpenCheck,
                title: 'Traceable RAG Citations',
                desc: 'Every answer points to exact pages—and admits when context is missing.',
              },
              {
                Icon: BarChart3,
                title: 'Evidence-Backed Weak Topics',
                desc: 'Requires enough attempts before flagging a topic for revision.',
              },
              {
                Icon: ShieldCheck,
                title: 'Private by Default',
                desc: 'Strict per-user isolation across database rows and vector search.',
              },
            ].map(({ Icon, title, desc }) => (
              <div key={title} className="flex items-start gap-3">
                <div className="mt-0.5 rounded-lg bg-white/10 p-2 text-[#A78BFA]">
                  <Icon className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-sm font-semibold">{title}</div>
                  <div className="text-xs text-slate-300/90">{desc}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="relative text-xs text-slate-400">
          Supports Google Gemini, OpenAI, or zero-key local offline mode.
        </div>
      </div>

      {/* Right Auth Form */}
      <div className="flex items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-md space-y-6">
          <div className="flex items-center gap-2.5 lg:hidden">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#2563EB] text-white">
              <GraduationCap className="h-5 w-5" />
            </div>
            <span className="text-lg font-bold text-[#172033] dark:text-white">
              AI Study Assistant
            </span>
          </div>

          <div className="card p-7 sm:p-8 space-y-6">
            <div>
              <h2 className="text-2xl font-bold text-[#172033] dark:text-white">
                {mode === 'login' ? 'Welcome back' : 'Create your account'}
              </h2>
              <p className="mt-1 text-sm text-[#64748B] dark:text-slate-400">
                {mode === 'login'
                  ? 'Sign in to access your documents, chats, quizzes, and study plans.'
                  : 'Start building your private, grounded study workspace.'}
              </p>
            </div>

            {error && (
              <div className="flex items-start gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3.5 py-2.5 text-sm text-[#B91C1C] dark:border-[#DC2626]/40 dark:bg-[#DC2626]/15 dark:text-red-300">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-[#DC2626]" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === 'register' && (
                <div>
                  <label className="label-text" htmlFor="auth-name">
                    Full Name
                  </label>
                  <input
                    id="auth-name"
                    type="text"
                    required
                    className="input-field"
                    placeholder="Alex Student"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                </div>
              )}

              <div>
                <label className="label-text" htmlFor="auth-email">
                  Email Address
                </label>
                <input
                  id="auth-email"
                  type="email"
                  required
                  className="input-field"
                  placeholder="name@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  autoComplete="email"
                />
              </div>

              <div>
                <label className="label-text" htmlFor="auth-password">
                  Password
                </label>
                <div className="relative">
                  <input
                    id="auth-password"
                    type={showPw ? 'text' : 'password'}
                    required
                    minLength={mode === 'register' ? 6 : 1}
                    className="input-field pr-10"
                    placeholder={mode === 'register' ? 'At least 6 characters' : '••••••••'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPw((v) => !v)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-[#64748B] hover:text-[#172033] dark:hover:text-slate-200 cursor-pointer"
                    aria-label="Toggle password visibility"
                  >
                    {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              <button type="submit" disabled={loading} className="btn-primary w-full py-3">
                {loading
                  ? 'Please wait...'
                  : mode === 'login'
                  ? 'Sign In'
                  : 'Create Free Account'}
              </button>
            </form>

            <div className="text-center text-sm text-[#64748B] dark:text-slate-400">
              {mode === 'login' ? (
                <>
                  New here?{' '}
                  <button
                    type="button"
                    onClick={() => {
                      setMode('register');
                      setError('');
                    }}
                    className="font-semibold text-[#2563EB] hover:text-[#1D4ED8] hover:underline dark:text-[#60A5FA] cursor-pointer"
                  >
                    Create an account
                  </button>
                </>
              ) : (
                <>
                  Already have an account?{' '}
                  <button
                    type="button"
                    onClick={() => {
                      setMode('login');
                      setError('');
                    }}
                    className="font-semibold text-[#2563EB] hover:text-[#1D4ED8] hover:underline dark:text-[#60A5FA] cursor-pointer"
                  >
                    Sign in
                  </button>
                </>
              )}
            </div>

            {mode === 'login' && (
              <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-xs dark:border-slate-700 dark:bg-[#101828] flex items-center justify-between gap-3">
                <div className="text-[#64748B] dark:text-slate-300">
                  <div className="font-semibold text-[#172033] dark:text-white">
                    Local Demo Account
                  </div>
                  <div className="font-mono mt-0.5">student@example.com / DemoPass123!</div>
                </div>
                <button
                  type="button"
                  onClick={fillDemo}
                  className="btn-secondary px-3 py-1.5 text-xs shrink-0"
                >
                  Auto-fill
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
