import React, { useEffect, useState } from 'react';
import { CalendarRange, Plus, Trash2, CheckCircle2, Clock } from 'lucide-react';
import { api } from '../services/api.js';
import StatusBadge from '../components/StatusBadge.jsx';

export default function PlannerPage() {
  const [plans, setPlans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');

  const [title, setTitle] = useState('Weekly Revision Plan');
  const [dailyMinutes, setDailyMinutes] = useState(60);
  const [includeWeak, setIncludeWeak] = useState(true);
  const [customTopics, setCustomTopics] = useState([{ topic: '', deadline: '', importance: 'high' }]);

  const loadPlans = async () => {
    try {
      const data = await api.studyPlans.list();
      setPlans(data || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPlans();
  }, []);

  const addTopicRow = () =>
    setCustomTopics((prev) => [...prev, { topic: '', deadline: '', importance: 'medium' }]);

  const updateTopicRow = (idx, field, value) =>
    setCustomTopics((prev) => prev.map((row, i) => (i === idx ? { ...row, [field]: value } : row)));

  const removeTopicRow = (idx) =>
    setCustomTopics((prev) => prev.filter((_, i) => i !== idx));

  const handleCreate = async (e) => {
    e.preventDefault();
    setError('');
    setCreating(true);
    try {
      const cleanTopics = customTopics
        .filter((r) => r.topic.trim())
        .map((r) => ({
          topic: r.topic.trim(),
          deadline: r.deadline || null,
          importance: r.importance,
        }));
      await api.studyPlans.create({
        title: title.trim() || 'Personalized Revision Plan',
        daily_minutes: Number(dailyMinutes),
        include_weak_topics: includeWeak,
        topics: cleanTopics,
      });
      setCustomTopics([{ topic: '', deadline: '', importance: 'high' }]);
      await loadPlans();
    } catch (err) {
      setError(err.message);
    } finally {
      setCreating(false);
    }
  };

  const handleTaskStatus = async (planId, taskId, newStatus) => {
    try {
      await api.studyPlans.updateTask(planId, taskId, newStatus);
      await loadPlans();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDeletePlan = async (planId) => {
    if (!window.confirm('Delete this study plan?')) return;
    try {
      await api.studyPlans.delete(planId);
      await loadPlans();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-[#172033] dark:text-white">
          Personalized Study Planner
        </h1>
        <p className="mt-1 text-sm text-[#64748B] dark:text-slate-400">
          Transparent rule-based scheduler combining your confirmed weak topics, deadlines, daily
          study time, and topic importance.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-sm text-[#B91C1C] dark:border-[#DC2626]/40 dark:bg-[#DC2626]/15 dark:text-red-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Create Plan Form */}
        <form onSubmit={handleCreate} className="lg:col-span-5 card p-6 space-y-4 h-fit">
          <div className="flex items-center gap-2">
            <CalendarRange className="h-4.5 w-4.5 text-[#2563EB]" />
            <h2 className="text-base font-semibold text-[#172033] dark:text-white">
              Create Revision Plan
            </h2>
          </div>

          <div>
            <label className="label-text" htmlFor="plan-title">
              Plan Title
            </label>
            <input
              id="plan-title"
              type="text"
              className="input-field"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>

          <div>
            <label className="label-text" htmlFor="plan-mins">
              Daily Study Budget (minutes)
            </label>
            <input
              id="plan-mins"
              type="number"
              min={15}
              max={480}
              className="input-field"
              value={dailyMinutes}
              onChange={(e) => setDailyMinutes(e.target.value)}
            />
          </div>

          <label className="flex items-center gap-2 text-xs text-[#64748B] dark:text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={includeWeak}
              onChange={(e) => setIncludeWeak(e.target.checked)}
              className="rounded accent-[#2563EB]"
            />
            Auto-include weak & developing topics from quiz analytics
          </label>

          <div className="space-y-2.5 pt-2 border-t border-[#E2E8F0] dark:border-slate-700/80">
            <div className="flex items-center justify-between">
              <span className="label-text mb-0">Custom Topics & Deadlines</span>
              <button type="button" onClick={addTopicRow} className="text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8] hover:underline dark:text-[#60A5FA] cursor-pointer">
                + Add topic
              </button>
            </div>
            {customTopics.map((row, idx) => (
              <div key={idx} className="space-y-1.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] p-3 dark:bg-[#101828] dark:border-slate-700/80">
                <div className="flex gap-2">
                  <input
                    type="text"
                    placeholder="Topic name (e.g., Operating Systems)"
                    className="input-field py-2 text-xs"
                    value={row.topic}
                    onChange={(e) => updateTopicRow(idx, 'topic', e.target.value)}
                  />
                  {customTopics.length > 1 && (
                    <button
                      type="button"
                      onClick={() => removeTopicRow(idx)}
                      className="text-[#64748B] hover:text-[#DC2626] px-1 cursor-pointer"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="date"
                    className="input-field py-1.5 text-xs"
                    value={row.deadline}
                    onChange={(e) => updateTopicRow(idx, 'deadline', e.target.value)}
                  />
                  <select
                    className="input-field py-1.5 text-xs"
                    value={row.importance}
                    onChange={(e) => updateTopicRow(idx, 'importance', e.target.value)}
                  >
                    <option value="high">High importance</option>
                    <option value="medium">Medium importance</option>
                    <option value="low">Low importance</option>
                  </select>
                </div>
              </div>
            ))}
          </div>

          <button type="submit" disabled={creating} className="btn-primary w-full">
            <Plus className="h-4 w-4" />
            {creating ? 'Building schedule...' : 'Generate Study Plan'}
          </button>
        </form>

        {/* Active Plans */}
        <div className="lg:col-span-7 space-y-5">
          {loading ? (
            <div className="card p-8 text-center text-sm text-[#64748B]">Loading study plans...</div>
          ) : plans.length === 0 ? (
            <div className="card p-10 text-center">
              <CalendarRange className="mx-auto h-9 w-9 text-slate-300 dark:text-slate-600" />
              <p className="mt-3 text-sm font-medium text-[#172033] dark:text-slate-200">
                No study plans yet
              </p>
              <p className="mt-1 text-xs text-[#64748B]">
                Generate a plan on the left to schedule revision tasks within your daily time limit.
              </p>
            </div>
          ) : (
            plans.map((plan) => (
              <div key={plan.id} className="card overflow-hidden">
                <div className="px-5 py-4 border-b border-[#E2E8F0] dark:border-slate-700/80 flex items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-base font-semibold text-[#172033] dark:text-white">
                        {plan.title}
                      </h2>
                      <StatusBadge
                        status={plan.status === 'completed' ? 'completed' : 'queued'}
                        labelOverride={plan.status === 'completed' ? 'Completed' : 'Active'}
                      />
                    </div>
                    <p className="text-xs text-[#64748B] mt-1">
                      {plan.start_date} → {plan.end_date} · {plan.daily_minutes} min/day ·{' '}
                      {plan.completed_tasks}/{plan.total_tasks} tasks done
                    </p>
                    <p className="text-[11px] text-[#64748B]/80 mt-1">{plan.notes}</p>
                  </div>
                  <button
                    onClick={() => handleDeletePlan(plan.id)}
                    className="btn-danger px-2.5 py-1.5 text-xs shrink-0"
                    title="Delete plan"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>

                <ul className="divide-y divide-[#E2E8F0] dark:divide-slate-700/80">
                  {plan.tasks.map((task) => (
                    <li key={task.id} className="px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                      <div className="space-y-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          {task.status === 'completed' ? (
                            <CheckCircle2 className="h-4 w-4 text-[#16A34A] shrink-0" />
                          ) : (
                            <Clock className="h-4 w-4 text-[#64748B] shrink-0" />
                          )}
                          <span
                            className={`text-sm font-semibold ${
                              task.status === 'completed'
                                ? 'line-through text-[#64748B]'
                                : 'text-[#172033] dark:text-white'
                            }`}
                          >
                            {task.topic}
                          </span>
                          <StatusBadge status={task.priority} />
                        </div>
                        <p className="text-xs text-[#64748B] dark:text-slate-300 pl-6">
                          {task.task_description}
                        </p>
                        <p className="text-[11px] text-[#64748B]/80 pl-6">
                          Due {task.due_date} · {task.estimated_minutes} min · {task.rationale}
                        </p>
                      </div>
                      <select
                        value={task.status}
                        onChange={(e) => handleTaskStatus(plan.id, task.id, e.target.value)}
                        className="input-field py-1.5 text-xs sm:w-36 shrink-0"
                      >
                        <option value="pending">Pending</option>
                        <option value="in_progress">In Progress</option>
                        <option value="completed">Completed</option>
                      </select>
                    </li>
                  ))}
                </ul>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
