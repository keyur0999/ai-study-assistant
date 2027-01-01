import React, { useEffect, useState } from 'react';
import {
  ClipboardCheck,
  Sparkles,
  CheckCircle2,
  XCircle,
  Trash2,
  History,
  ArrowLeft,
  Loader2,
  AlertCircle,
} from 'lucide-react';
import { api } from '../services/api.js';

export default function QuizPage() {
  const [tab, setTab] = useState('library'); // 'library' | 'take' | 'review' | 'history'
  const [docs, setDocs] = useState([]);
  const [quizzes, setQuizzes] = useState([]);
  const [attempts, setAttempts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  // Generation form
  const [selectedDocId, setSelectedDocId] = useState('');
  const [topic, setTopic] = useState('');
  const [questionCount, setQuestionCount] = useState(5);
  const [difficulty, setDifficulty] = useState('medium');
  const [includeShort, setIncludeShort] = useState(true);

  // Active quiz / review state
  const [activeQuiz, setActiveQuiz] = useState(null);
  const [answers, setAnswers] = useState({});
  const [activeAttempt, setActiveAttempt] = useState(null);

  const loadAll = async () => {
    try {
      const [docRes, quizRes, attRes] = await Promise.all([
        api.documents.list(),
        api.quizzes.list(),
        api.quizzes.listAttempts(),
      ]);
      const completed = (docRes.documents || []).filter((d) => d.status === 'completed');
      setDocs(completed);
      if (!selectedDocId && completed.length > 0) setSelectedDocId(completed[0].id);
      setQuizzes(quizRes || []);
      setAttempts(attRes || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleGenerate = async (e) => {
    e.preventDefault();
    setError('');
    setGenerating(true);
    try {
      const quiz = await api.quizzes.generate({
        document_ids: selectedDocId ? [selectedDocId] : [],
        topic: topic.trim() || null,
        question_count: Number(questionCount),
        difficulty,
        include_short_answer: includeShort,
      });
      setActiveQuiz(quiz);
      setAnswers({});
      setTab('take');
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setGenerating(false);
    }
  };

  const openQuiz = async (quizId) => {
    setError('');
    try {
      const quiz = await api.quizzes.get(quizId);
      setActiveQuiz(quiz);
      setAnswers({});
      setTab('take');
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSubmit = async () => {
    if (!activeQuiz) return;
    setError('');
    setSubmitting(true);
    try {
      const attempt = await api.quizzes.submit(activeQuiz.id, answers);
      setActiveAttempt(attempt);
      setTab('review');
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const openAttempt = async (attemptId) => {
    setError('');
    try {
      const attempt = await api.quizzes.getAttempt(attemptId);
      setActiveAttempt(attempt);
      setTab('review');
    } catch (err) {
      setError(err.message);
    }
  };

  const deleteQuiz = async (quizId) => {
    if (!window.confirm('Delete this quiz and its attempt history?')) return;
    try {
      await api.quizzes.delete(quizId);
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#172033] dark:text-white">
            Quizzes & Evaluation
          </h1>
          <p className="mt-1 text-sm text-[#64748B] dark:text-slate-400">
            Generate validated MCQ and short-answer quizzes from your PDFs and get detailed
            explanations on every attempt.
          </p>
        </div>

        <div className="flex gap-2">
          <button
            onClick={() => setTab('library')}
            className={tab === 'library' ? 'btn-primary py-2 text-xs' : 'btn-secondary py-2 text-xs'}
          >
            <ClipboardCheck className="h-3.5 w-3.5" />
            Quizzes
          </button>
          <button
            onClick={() => setTab('history')}
            className={tab === 'history' ? 'btn-primary py-2 text-xs' : 'btn-secondary py-2 text-xs'}
          >
            <History className="h-3.5 w-3.5" />
            History ({attempts.length})
          </button>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-sm text-[#B91C1C] dark:border-[#DC2626]/40 dark:bg-[#DC2626]/15 dark:text-red-300">
          <AlertCircle className="h-4.5 w-4.5 shrink-0 mt-0.5 text-[#DC2626]" />
          <span>{error}</span>
        </div>
      )}

      {/* Library & Generator */}
      {tab === 'library' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <form onSubmit={handleGenerate} className="lg:col-span-5 card p-6 space-y-4 h-fit">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4.5 w-4.5 text-[#8B5CF6]" />
              <h2 className="text-base font-semibold text-[#172033] dark:text-white">
                Generate New Quiz
              </h2>
            </div>

            <div>
              <label className="label-text" htmlFor="quiz-doc">
                Source Document
              </label>
              <select
                id="quiz-doc"
                className="input-field"
                value={selectedDocId}
                onChange={(e) => setSelectedDocId(e.target.value)}
                disabled={docs.length === 0}
              >
                {docs.length === 0 ? (
                  <option value="">Upload a PDF first</option>
                ) : (
                  <>
                    {docs.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.filename}
                      </option>
                    ))}
                  </>
                )}
              </select>
            </div>

            <div>
              <label className="label-text" htmlFor="quiz-topic">
                Topic Focus (optional)
              </label>
              <input
                id="quiz-topic"
                type="text"
                className="input-field"
                placeholder="e.g., Backpropagation, Deadlocks..."
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label-text" htmlFor="quiz-count">
                  Questions
                </label>
                <input
                  id="quiz-count"
                  type="number"
                  min={1}
                  max={20}
                  className="input-field"
                  value={questionCount}
                  onChange={(e) => setQuestionCount(e.target.value)}
                />
              </div>
              <div>
                <label className="label-text" htmlFor="quiz-diff">
                  Difficulty
                </label>
                <select
                  id="quiz-diff"
                  className="input-field"
                  value={difficulty}
                  onChange={(e) => setDifficulty(e.target.value)}
                >
                  <option value="easy">Easy</option>
                  <option value="medium">Medium</option>
                  <option value="hard">Hard</option>
                </select>
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs text-[#64748B] dark:text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={includeShort}
                onChange={(e) => setIncludeShort(e.target.checked)}
                className="rounded accent-[#2563EB]"
              />
              Include short-answer questions (rubric-evaluated feedback)
            </label>

            <button
              type="submit"
              disabled={generating || docs.length === 0}
              className="btn-primary w-full"
            >
              {generating ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Generating & Validating...
                </>
              ) : (
                'Generate Quiz'
              )}
            </button>
          </form>

          <div className="lg:col-span-7 card p-6">
            <h2 className="text-base font-semibold text-[#172033] dark:text-white mb-4">
              Saved Quizzes ({quizzes.length})
            </h2>
            {loading ? (
              <p className="text-sm text-[#64748B]">Loading quizzes...</p>
            ) : quizzes.length === 0 ? (
              <p className="text-sm text-[#64748B] py-8 text-center">
                No quizzes generated yet. Select a PDF and create your first practice quiz.
              </p>
            ) : (
              <ul className="divide-y divide-[#E2E8F0] dark:divide-slate-700/80">
                {quizzes.map((q) => (
                  <li key={q.id} className="py-3.5 flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="font-semibold text-sm text-[#172033] dark:text-white truncate">
                        {q.title}
                      </div>
                      <div className="text-xs text-[#64748B] mt-0.5">
                        {q.question_count} questions · {q.difficulty} · {q.attempt_count} attempt(s)
                        {q.best_score !== null && ` · Best: ${q.best_score.toFixed(0)}%`}
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <button onClick={() => openQuiz(q.id)} className="btn-primary px-3 py-1.5 text-xs">
                        Take Quiz
                      </button>
                      <button
                        onClick={() => deleteQuiz(q.id)}
                        className="btn-danger px-2.5 py-1.5 text-xs"
                        title="Delete quiz"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}

      {/* Active Quiz Taker */}
      {tab === 'take' && activeQuiz && (
        <div className="space-y-5">
          <div className="flex items-center justify-between">
            <button onClick={() => setTab('library')} className="btn-secondary py-1.5 text-xs">
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to quizzes
            </button>
            <span className="text-xs font-medium text-[#64748B]">
              {Object.keys(answers).filter((k) => answers[k]?.trim()).length} /{' '}
              {activeQuiz.questions.length} answered
            </span>
          </div>

          <div className="card p-6">
            <h2 className="text-xl font-bold text-[#172033] dark:text-white">{activeQuiz.title}</h2>
            <p className="text-xs text-[#64748B] mt-1">
              Difficulty: {activeQuiz.difficulty} · Grounded in uploaded document pages
            </p>
          </div>

          <div className="space-y-4">
            {activeQuiz.questions.map((q, idx) => (
              <div key={q.id} className="card p-6 space-y-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-[#2563EB] dark:text-[#60A5FA]">
                    Question {idx + 1} · {q.question_type === 'mcq' ? 'Multiple Choice' : 'Short Answer'}
                  </span>
                  <span className="rounded-full bg-[#F5F3FF] px-2.5 py-0.5 text-[11px] font-medium text-[#6D28D9] dark:bg-[#8B5CF6]/20 dark:text-[#DDD6FE]">
                    Topic: {q.topic}
                    {q.source_page ? ` · p.${q.source_page}` : ''}
                  </span>
                </div>
                <p className="text-sm font-medium text-[#172033] dark:text-white leading-relaxed">
                  {q.prompt}
                </p>

                {q.question_type === 'mcq' ? (
                  <div className="space-y-2 pt-1">
                    {(q.options || []).map((opt) => {
                      const selected = answers[q.id] === opt;
                      return (
                        <label
                          key={opt}
                          className={`flex items-center gap-3 rounded-xl border px-4 py-2.5 text-sm cursor-pointer ${
                            selected
                              ? 'border-[#2563EB] bg-[#EFF6FF] text-[#172033] dark:bg-[#2563EB]/20 dark:text-blue-100 dark:border-[#3B82F6]'
                              : 'border-[#E2E8F0] hover:bg-[#F8FAFC] dark:border-slate-700 dark:hover:bg-slate-800/50'
                          }`}
                        >
                          <input
                            type="radio"
                            name={`q-${q.id}`}
                            checked={selected}
                            onChange={() => setAnswers((prev) => ({ ...prev, [q.id]: opt }))}
                            className="accent-[#2563EB]"
                          />
                          <span>{opt}</span>
                        </label>
                      );
                    })}
                  </div>
                ) : (
                  <textarea
                    rows={3}
                    className="input-field"
                    placeholder="Write your explanation in your own words..."
                    value={answers[q.id] || ''}
                    onChange={(e) => setAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))}
                  />
                )}
              </div>
            ))}
          </div>

          <div className="flex justify-end">
            <button onClick={handleSubmit} disabled={submitting} className="btn-primary px-6 py-3">
              {submitting ? 'Evaluating answers...' : 'Submit Quiz for Evaluation'}
            </button>
          </div>
        </div>
      )}

      {/* Attempt Review */}
      {tab === 'review' && activeAttempt && (
        <div className="space-y-5">
          <button onClick={() => setTab('library')} className="btn-secondary py-1.5 text-xs">
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to quizzes
          </button>

          <div className="card p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-xl font-bold text-[#172033] dark:text-white">
                {activeAttempt.quiz_title}
              </h2>
              <p className="text-xs text-[#64748B] mt-1">{activeAttempt.note}</p>
            </div>
            <div className="text-left sm:text-right">
              <div className="text-4xl font-bold text-[#2563EB] dark:text-[#60A5FA]">
                {activeAttempt.score.toFixed(0)}%
              </div>
              <div className="text-xs text-[#64748B]">
                {activeAttempt.correct_count} / {activeAttempt.total_questions} passed
              </div>
            </div>
          </div>

          <div className="space-y-4">
            {activeAttempt.results.map((r, idx) => (
              <div
                key={r.question_id}
                className={`card p-5 border-l-4 ${
                  r.is_correct ? 'border-l-[#16A34A]' : 'border-l-[#DC2626]'
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-start gap-2.5">
                    {r.is_correct ? (
                      <CheckCircle2 className="h-5 w-5 text-[#16A34A] shrink-0 mt-0.5" />
                    ) : (
                      <XCircle className="h-5 w-5 text-[#DC2626] shrink-0 mt-0.5" />
                    )}
                    <div>
                      <div className="text-xs font-semibold text-[#64748B]">
                        Q{idx + 1} · {r.topic}
                        {r.source_document_title && ` · ${r.source_document_title}`}
                        {r.source_page ? ` p.${r.source_page}` : ''}
                      </div>
                      <p className="text-sm font-medium text-[#172033] dark:text-white mt-0.5">
                        {r.prompt}
                      </p>
                    </div>
                  </div>
                  <span className="font-mono text-xs font-bold text-[#64748B] dark:text-slate-300 shrink-0">
                    {(r.awarded_score * 100).toFixed(0)}%
                  </span>
                </div>

                <div className="mt-3 pl-7 space-y-2 text-xs">
                  <div>
                    <span className="font-semibold text-[#64748B] dark:text-slate-400">
                      Your answer:{' '}
                    </span>
                    <span className="text-[#172033] dark:text-slate-200">
                      {r.submitted_answer || '(blank)'}
                    </span>
                  </div>
                  <div>
                    <span className="font-semibold text-[#64748B] dark:text-slate-400">
                      Reference answer:{' '}
                    </span>
                    <span className="text-[#16A34A] dark:text-green-400 font-medium">
                      {r.correct_answer}
                    </span>
                  </div>
                  <p className="rounded-xl bg-[#F8FAFC] p-3 text-[#172033] dark:bg-[#101828] dark:text-slate-300">
                    {r.feedback}
                  </p>
                  {r.is_model_graded && (
                    <div className="grid sm:grid-cols-2 gap-2 pt-1">
                      <div className="rounded-lg bg-[#F0FDF4] p-2.5 text-[#15803D] dark:bg-[#16A34A]/15 dark:text-green-300">
                        <span className="font-semibold">What was correct: </span>
                        {r.what_was_correct}
                      </div>
                      <div className="rounded-lg bg-[#FFFBEB] p-2.5 text-[#B45309] dark:bg-[#F59E0B]/15 dark:text-amber-300">
                        <span className="font-semibold">What is missing: </span>
                        {r.what_is_missing}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* History */}
      {tab === 'history' && (
        <div className="card p-6">
          <h2 className="text-base font-semibold text-[#172033] dark:text-white mb-4">
            Past Quiz Attempts
          </h2>
          {attempts.length === 0 ? (
            <p className="text-sm text-[#64748B] py-8 text-center">No completed attempts yet.</p>
          ) : (
            <ul className="divide-y divide-[#E2E8F0] dark:divide-slate-700/80">
              {attempts.map((a) => (
                <li key={a.id} className="py-3.5 flex items-center justify-between gap-3">
                  <div>
                    <div className="font-semibold text-sm text-[#172033] dark:text-white">
                      {a.quiz_title}
                    </div>
                    <div className="text-xs text-[#64748B]">
                      {a.correct_count}/{a.total_questions} passed ·{' '}
                      {new Date(a.completed_at).toLocaleString()}
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-lg font-bold text-[#2563EB] dark:text-[#60A5FA]">
                      {a.score.toFixed(0)}%
                    </span>
                    <button onClick={() => openAttempt(a.id)} className="btn-secondary px-3 py-1.5 text-xs">
                      Review
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
