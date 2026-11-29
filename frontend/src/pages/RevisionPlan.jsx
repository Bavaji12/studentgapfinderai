import React, { useEffect, useState } from 'react';
import {
  CalendarClock,
  Sparkles,
  CheckSquare,
  Square,
  Clock,
  History,
  BookOpen,
  Loader2,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { extractErrorMessage } from '../api/client';
import LoadingState from '../components/LoadingState';

export default function RevisionPlan() {
  const [currentPlan, setCurrentPlan] = useState(null);
  const [history, setHistory] = useState([]);
  const [availableDays, setAvailableDays] = useState(5);
  const [hoursPerDay, setHoursPerDay] = useState(2);
  const [sessionMinutes, setSessionMinutes] = useState(45);
  const [examDate, setExamDate] = useState('');
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);

  const loadPlans = async () => {
    try {
      const histRes = await api.get('/api/revision/history');
      setHistory(histRes.data);
      try {
        const curRes = await api.get('/api/revision/current');
        setCurrentPlan(curRes.data);
      } catch {
        setCurrentPlan(null);
      }
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to load revision plans.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPlans();
  }, []);

  const handleGenerate = async (e) => {
    e.preventDefault();
    setGenerating(true);
    try {
      const res = await api.post('/api/revision/generate', {
        available_days: Number(availableDays),
        hours_per_day: Number(hoursPerDay),
        session_duration_minutes: Number(sessionMinutes),
        exam_date: examDate || null,
      });
      setCurrentPlan(res.data);
      toast.success(`Generated Adaptive Revision Plan v${res.data.version}!`);
      await loadPlans();
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to generate revision plan.'));
    } finally {
      setGenerating(false);
    }
  };

  const handleToggleTask = async (dayIdx, taskIdx, currentCompleted) => {
    try {
      const res = await api.patch('/api/revision/current/task', {
        day_index: dayIdx,
        task_index: taskIdx,
        completed: !currentCompleted,
      });
      setCurrentPlan(res.data);
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to update task status.'));
    }
  };

  if (loading) return <LoadingState message="Loading Adaptive Revision Planner..." />;

  return (
    <div className="space-y-6">
      {/* Configuration Form */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex items-center gap-2">
          <CalendarClock className="h-5 w-5 text-indigo-600" />
          <div>
            <h2 className="text-base font-bold text-slate-900">Adaptive Revision Schedule Builder</h2>
            <p className="text-xs text-slate-500">
              Automatically prioritizes weak &amp; high-frequency topics and adapts after every new
              quiz attempt while preserving plan history.
            </p>
          </div>
        </div>

        <form onSubmit={handleGenerate} className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <div>
            <label className="block text-xs font-semibold text-slate-700">Days Until Exam</label>
            <input
              type="number"
              min={1}
              max={90}
              value={availableDays}
              onChange={(e) => setAvailableDays(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-indigo-500"
              required
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700">Study Hours / Day</label>
            <input
              type="number"
              min={0.5}
              max={16}
              step={0.5}
              value={hoursPerDay}
              onChange={(e) => setHoursPerDay(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-indigo-500"
              required
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700">Session Length (min)</label>
            <input
              type="number"
              min={15}
              max={180}
              step={5}
              value={sessionMinutes}
              onChange={(e) => setSessionMinutes(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-indigo-500"
              required
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700">Exam Date (Optional)</label>
            <input
              type="date"
              value={examDate}
              onChange={(e) => setExamDate(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-indigo-500"
            />
          </div>

          <div className="flex items-end">
            <button
              type="submit"
              disabled={generating}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-60"
            >
              {generating ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="h-4 w-4" />
              )}
              {currentPlan ? 'Regenerate Plan' : 'Generate Plan'}
            </button>
          </div>
        </form>
      </div>

      {/* Active Schedule */}
      {currentPlan ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-indigo-200 bg-indigo-50/60 px-5 py-3.5 text-xs">
            <div className="flex flex-wrap items-center gap-3">
              <span className="font-bold text-indigo-950">
                Active Plan v{currentPlan.version}
              </span>
              <span className="rounded-full bg-white px-2.5 py-0.5 font-semibold text-indigo-700">
                Trigger: {currentPlan.trigger_reason.replaceAll('_', ' ')}
              </span>
              <span className="text-indigo-900">
                {currentPlan.available_days} days • {currentPlan.hours_per_day}h/day
              </span>
            </div>
            <span className="text-indigo-700">
              Top Focus: <strong>{currentPlan.plan?.summary?.top_priority_topic}</strong>
            </span>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {(currentPlan.plan?.days || []).map((day, dIdx) => (
              <div
                key={day.day}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div className="mb-3 flex items-center justify-between border-b border-slate-100 pb-2.5">
                  <h3 className="text-sm font-bold text-slate-900">{day.label}</h3>
                  <span className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">
                    <Clock className="h-3.5 w-3.5" />
                    {day.total_minutes} / {day.available_minutes} min
                  </span>
                </div>

                <div className="space-y-2.5">
                  {(day.tasks || []).map((task, tIdx) => (
                    <div
                      key={tIdx}
                      onClick={() => handleToggleTask(dIdx, tIdx, task.completed)}
                      className={`flex cursor-pointer items-start justify-between gap-3 rounded-xl border p-3 transition-all ${
                        task.completed
                          ? 'border-emerald-200 bg-emerald-50/50 opacity-75'
                          : 'border-slate-200 bg-slate-50/50 hover:border-indigo-300'
                      }`}
                    >
                      <div className="flex items-start gap-2.5">
                        {task.completed ? (
                          <CheckSquare className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                        ) : (
                          <Square className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
                        )}
                        <div>
                          <p
                            className={`text-xs font-semibold ${
                              task.completed ? 'line-through text-slate-500' : 'text-slate-900'
                            }`}
                          >
                            {task.title}
                          </p>
                          <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                            <span
                              className={`rounded px-1.5 py-0.5 font-semibold uppercase ${
                                task.priority === 'high'
                                  ? 'bg-rose-100 text-rose-700'
                                  : task.priority === 'medium'
                                  ? 'bg-amber-100 text-amber-700'
                                  : 'bg-slate-200 text-slate-700'
                              }`}
                            >
                              {task.priority}
                            </span>
                            <span className="capitalize">{task.task_type}</span>
                            {task.source_reference && (
                              <span className="inline-flex items-center gap-1 text-indigo-700">
                                <BookOpen className="h-3 w-3" />
                                {task.source_reference}
                              </span>
                            )}
                          </div>
                        </div>
                      </div>
                      <span className="shrink-0 text-xs font-bold text-slate-700">
                        {task.duration_minutes}m
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
          No revision schedule generated yet. Enter your available days and daily study hours above.
        </div>
      )}

      {/* Historical Plan Versions */}
      {history.length > 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-3 flex items-center gap-2">
            <History className="h-4 w-4 text-slate-500" />
            <h3 className="text-sm font-bold text-slate-900">
              Revision Schedule History ({history.length} version{history.length === 1 ? '' : 's'})
            </h3>
          </div>
          <div className="divide-y divide-slate-100 text-xs">
            {history.map((plan) => (
              <div key={plan.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <div className="flex items-center gap-2.5">
                  <span className="font-bold text-slate-900">v{plan.version}</span>
                  {plan.is_active && (
                    <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
                      ACTIVE
                    </span>
                  )}
                  <span className="text-slate-600">
                    {plan.available_days} days • {plan.hours_per_day}h/day • Trigger:{' '}
                    {plan.trigger_reason.replaceAll('_', ' ')}
                  </span>
                </div>
                <span className="text-slate-400">
                  {new Date(plan.updated_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
