import React, { useEffect, useState } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { api, authStorage } from './services/api.js';
import Layout from './components/Layout.jsx';
import AuthPage from './pages/AuthPage.jsx';
import DashboardPage from './pages/DashboardPage.jsx';
import DocumentsPage from './pages/DocumentsPage.jsx';
import ChatPage from './pages/ChatPage.jsx';
import QuizPage from './pages/QuizPage.jsx';
import ProgressPage from './pages/ProgressPage.jsx';
import PlannerPage from './pages/PlannerPage.jsx';
import SettingsPage from './pages/SettingsPage.jsx';

export default function App() {
  const [user, setUser] = useState(() => authStorage.getUser());
  const [checking, setChecking] = useState(() => Boolean(authStorage.getToken()));
  const [dark, setDark] = useState(() => localStorage.getItem('ai_study_theme') === 'dark');

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    localStorage.setItem('ai_study_theme', dark ? 'dark' : 'light');
  }, [dark]);

  useEffect(() => {
    const onExpired = () => setUser(null);
    window.addEventListener('auth:expired', onExpired);

    const token = authStorage.getToken();
    if (token) {
      api.auth
        .me()
        .then((u) => {
          setUser(u);
          authStorage.setSession(token, u);
        })
        .catch(() => {
          authStorage.clear();
          setUser(null);
        })
        .finally(() => setChecking(false));
    } else {
      setChecking(false);
    }

    return () => window.removeEventListener('auth:expired', onExpired);
  }, []);

  const handleLogout = () => {
    authStorage.clear();
    setUser(null);
  };

  if (checking) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] dark:bg-[#101828]">
        <div className="text-sm font-medium text-[#64748B] dark:text-slate-400">Loading workspace...</div>
      </div>
    );
  }

  if (!user) {
    return (
      <Routes>
        <Route path="*" element={<AuthPage onAuth={(u) => setUser(u)} />} />
      </Routes>
    );
  }

  return (
    <Routes>
      <Route
        element={
          <Layout
            user={user}
            onLogout={handleLogout}
            dark={dark}
            onToggleDark={() => setDark((d) => !d)}
          />
        }
      >
        <Route index element={<DashboardPage user={user} />} />
        <Route path="/documents" element={<DocumentsPage />} />
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/quizzes" element={<QuizPage />} />
        <Route path="/progress" element={<ProgressPage />} />
        <Route path="/planner" element={<PlannerPage />} />
        <Route path="/settings" element={<SettingsPage user={user} />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
