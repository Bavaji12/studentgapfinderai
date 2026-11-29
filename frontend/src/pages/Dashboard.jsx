import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  FileText,
  Network,
  ClipboardCheck,
  Target,
  AlertTriangle,
  CheckCircle2,
  Flame,
  ArrowRight,
  Clock,
  Info,
} from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import StatCard from '../components/StatCard';
import ProgressChart from '../components/ProgressChart';
import LoadingState from '../components/LoadingState';

export default function Dashboard() {
  const { user } = useAuth();
  const [overview, setOverview] = useState(null);
  const [topicPerf, setTopicPerf] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const [ovRes, perfRes] = await Promise.all([
          api.get('/api/dashboard/overview'),
          api.get('/api/dashboard/topic-performance'),
        ]);
        if (active) {
          setOverview(ovRes.data);
          setTopicPerf(perfRes.data.topics || []);
        }
      } catch (err) {
        if (active) setError(extractErrorMessage(err, 'Failed to load dashboard data.'));
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  if (loading) return <LoadingState message="Analyzing your diagnostic overview..." />;
  if (error) {
    return (
      <div className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-700">
        {error}
      </div>
    );
  }

  const isEmpty =
    overview.total_documents === 0 &&
    overview.total_topics === 0 &&
    overview.quizzes_completed === 0;

  return (
    <div className="space-y-6">
      {/* Greeting & Demo Banner */}
      <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:flex-row sm:items-center">
        <div>
          <h2 className="text-xl font-bold text-slate-900">
            Welcome back, {user?.name?.split(' ')[0] || 'Student'}
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            &ldquo;Study smarter. Discover your gaps. Improve your score.&rdquo;
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Link
            to="/materials"
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <FileText className="h-4 w-4" />
            Upload Materials
          </Link>
          <Link
            to="/gap-report"
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-700"
          >
            View Gap Report
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </div>

      {overview.has_demo_data && (
        <div className="flex items-start gap-3 rounded-2xl border border-blue-200 bg-blue-50/70 px-5 py-3.5 text-xs text-blue-900">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-600" />
          <div>
            <span className="font-semibold">Demonstration Data Notice:</span> Seeded diagnostic quiz
            results are clearly labelled as demo data. Upload new study materials or complete new
            diagnostic quizzes to see your own live diagnostics.
          </div>
        </div>
      )}

      {/* Empty state guidance for brand-new users */}
      {isEmpty ? (
        <div className="rounded-2xl border border-dashed border-indigo-300 bg-indigo-50/40 p-8 text-center">
          <h3 className="text-lg font-bold text-slate-900">Start Your Diagnostic Workflow</h3>
          <p className="mx-auto mt-2 max-w-xl text-sm text-slate-600">
            You haven&apos;t uploaded any study materials yet. Follow the Study Doctor pipeline:
            upload your Syllabus and Study Notes, extract topics, take a diagnostic quiz, and inspect
            your personalized Knowledge Gap Report.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <Link
              to="/materials"
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700"
            >
              1. Upload Syllabus &amp; Notes
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      ) : (
        <>
          {/* Stat Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              title="Uploaded Materials"
              value={overview.total_documents}
              subtitle={`${overview.total_topics} syllabus topics mapped`}
              icon={FileText}
              tone="blue"
            />
            <StatCard
              title="Average Accuracy"
              value={
                overview.average_accuracy != null
                  ? `${Math.round(overview.average_accuracy * 100)}%`
                  : 'N/A'
              }
              subtitle={`${overview.quizzes_completed} diagnostic quiz(zes) completed`}
              icon={Target}
              tone="indigo"
            />
            <StatCard
              title="Topic Health"
              value={`${overview.weak_topics} Weak / ${overview.medium_topics} Med`}
              subtitle={`${overview.strong_topics} strong • ${overview.not_assessed_topics} unassessed`}
              icon={AlertTriangle}
              tone={overview.weak_topics > 0 ? 'red' : 'green'}
            />
            <StatCard
              title="Study Streak"
              value={`${overview.study_streak_days} day${overview.study_streak_days === 1 ? '' : 's'}`}
              subtitle="Based on recorded activity dates"
              icon={Flame}
              tone="yellow"
            />
          </div>

          {/* Charts + Weak Topic Recommendations */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Topic-Wise Diagnostic Accuracy</h3>
                  <p className="text-xs text-slate-500">
                    Red (&lt;50% Weak) • Yellow (50–79% Medium) • Green (&ge;80% Strong)
                  </p>
                </div>
                <Link
                  to="/progress"
                  className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                >
                  Full analytics &rarr;
                </Link>
              </div>
              <ProgressChart data={topicPerf} height={270} />
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900">Priority Focus Topics</h3>
                <Link to="/gap-report" className="text-xs font-semibold text-indigo-600">
                  All gaps
                </Link>
              </div>
              {overview.weak_recommendations.length === 0 ? (
                <div className="flex flex-col items-center justify-center py-10 text-center text-xs text-slate-500">
                  <CheckCircle2 className="h-8 w-8 text-emerald-500" />
                  <p className="mt-2 font-medium text-slate-700">No critical weak gaps detected!</p>
                </div>
              ) : (
                <div className="space-y-3">
                  {overview.weak_recommendations.map((rec) => (
                    <div
                      key={rec.topic_id}
                      className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-slate-900">
                          {rec.topic_name}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                            rec.status === 'weak'
                              ? 'bg-rose-100 text-rose-700'
                              : rec.status === 'not_assessed_high_priority'
                              ? 'bg-purple-100 text-purple-700'
                              : 'bg-amber-100 text-amber-700'
                          }`}
                        >
                          {rec.status === 'not_assessed_high_priority'
                            ? 'Unassessed Priority'
                            : rec.status}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-slate-600 line-clamp-2">
                        {rec.recommended_action}
                      </p>
                      <Link
                        to={`/quiz?topicId=${rec.topic_id}`}
                        className="mt-2 inline-flex items-center gap-1 text-[11px] font-semibold text-indigo-600 hover:text-indigo-700"
                      >
                        <ClipboardCheck className="h-3 w-3" />
                        Take Diagnostic Quiz
                      </Link>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Next Study Tasks & Recent Activity */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900">Upcoming Revision Tasks</h3>
                <Link to="/revision" className="text-xs font-semibold text-indigo-600">
                  Open Planner
                </Link>
              </div>
              {overview.upcoming_tasks.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-400">
                  No pending revision tasks. Generate an adaptive schedule in Revision Planner.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {overview.upcoming_tasks.map((task, idx) => (
                    <div
                      key={idx}
                      className="flex items-center justify-between rounded-xl border border-slate-200/70 px-3.5 py-2.5"
                    >
                      <div>
                        <p className="text-xs font-semibold text-slate-900">{task.title}</p>
                        <p className="text-[11px] text-slate-500">
                          {task.day}
                          {task.source_reference ? ` • ${task.source_reference}` : ''}
                        </p>
                      </div>
                      <span className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-slate-700">
                        <Clock className="h-3 w-3" />
                        {task.duration_minutes}m
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900">Recent Study Activity</h3>
                <Network className="h-4 w-4 text-slate-400" />
              </div>
              {overview.recent_activity.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-400">No recorded activity yet.</p>
              ) : (
                <div className="space-y-3">
                  {overview.recent_activity.map((act) => (
                    <div
                      key={act.id}
                      className="flex items-start justify-between gap-3 border-b border-slate-100 pb-2.5 last:border-0 last:pb-0"
                    >
                      <div className="flex items-start gap-2.5">
                        <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-indigo-500" />
                        <div>
                          <p className="text-xs text-slate-800">{act.description}</p>
                          <p className="text-[11px] text-slate-400">
                            {new Date(act.created_at).toLocaleString()}
                            {act.is_demo ? ' • Demo' : ''}
                          </p>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
