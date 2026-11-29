import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  RefreshCw,
  ChevronDown,
  ChevronUp,
  ClipboardCheck,
  Flame,
  ShieldAlert,
  Loader2,
  AlertTriangle,
  CheckCircle2,
  HelpCircle,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { extractErrorMessage } from '../api/client';
import LoadingState from '../components/LoadingState';

const STATUS_CONFIG = {
  weak: {
    label: 'Weak',
    badge: 'bg-rose-100 text-rose-800 border-rose-200',
    bar: 'bg-rose-500',
    border: 'border-l-4 border-l-rose-500',
  },
  not_assessed_high_priority: {
    label: 'Not Assessed – High Priority',
    badge: 'bg-purple-100 text-purple-800 border-purple-200',
    bar: 'bg-purple-500',
    border: 'border-l-4 border-l-purple-500',
  },
  medium: {
    label: 'Medium',
    badge: 'bg-amber-100 text-amber-800 border-amber-200',
    bar: 'bg-amber-500',
    border: 'border-l-4 border-l-amber-500',
  },
  not_assessed: {
    label: 'Not Assessed',
    badge: 'bg-slate-100 text-slate-700 border-slate-200',
    bar: 'bg-slate-400',
    border: 'border-l-4 border-l-slate-400',
  },
  strong: {
    label: 'Strong',
    badge: 'bg-emerald-100 text-emerald-800 border-emerald-200',
    bar: 'bg-emerald-500',
    border: 'border-l-4 border-l-emerald-500',
  },
};

export default function GapReport() {
  const [reports, setReports] = useState([]);
  const [expanded, setExpanded] = useState({});
  const [loading, setLoading] = useState(true);
  const [recalculating, setRecalculating] = useState(false);

  const loadReports = async () => {
    try {
      const res = await api.get('/api/diagnosis');
      setReports(res.data);
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to load gap diagnosis report.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadReports();
  }, []);

  const handleRecalculate = async () => {
    setRecalculating(true);
    try {
      const res = await api.post('/api/diagnosis/recalculate');
      setReports(res.data);
      toast.success('Knowledge gap diagnosis recalculated from latest quiz attempts.');
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to recalculate gaps.'));
    } finally {
      setRecalculating(false);
    }
  };

  const toggleExpand = (id) => {
    setExpanded((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  if (loading) return <LoadingState message="Generating Knowledge Gap Diagnosis..." />;

  const counts = {
    weak: reports.filter((r) => r.status === 'weak').length,
    unassessedPriority: reports.filter((r) => r.status === 'not_assessed_high_priority').length,
    medium: reports.filter((r) => r.status === 'medium').length,
    strong: reports.filter((r) => r.status === 'strong').length,
  };

  return (
    <div className="space-y-6">
      {/* Header Summary */}
      <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2">
            <Activity className="h-5 w-5 text-indigo-600" />
            <h2 className="text-lg font-bold text-slate-900">Knowledge Gap Diagnosis Report</h2>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Topics ordered by diagnostic urgency: Weak topics first, followed by Unassessed High
            Priority, Medium, and Strong topics.
          </p>
        </div>

        <button
          type="button"
          onClick={handleRecalculate}
          disabled={recalculating}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-60"
        >
          {recalculating ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <RefreshCw className="h-4 w-4" />
          )}
          Recalculate Gaps
        </button>
      </div>

      {/* Classification Pills */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-2xl border border-rose-200 bg-rose-50/70 p-4">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-rose-800">
            <AlertTriangle className="h-4 w-4" />
            Weak (&lt;50%)
          </div>
          <p className="mt-1 text-2xl font-bold text-rose-900">{counts.weak}</p>
        </div>
        <div className="rounded-2xl border border-purple-200 bg-purple-50/70 p-4">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-purple-800">
            <HelpCircle className="h-4 w-4" />
            Unassessed Priority
          </div>
          <p className="mt-1 text-2xl font-bold text-purple-900">{counts.unassessedPriority}</p>
        </div>
        <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-4">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-800">
            <ShieldAlert className="h-4 w-4" />
            Medium (50–79%)
          </div>
          <p className="mt-1 text-2xl font-bold text-amber-900">{counts.medium}</p>
        </div>
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-800">
            <CheckCircle2 className="h-4 w-4" />
            Strong (&ge;80%)
          </div>
          <p className="mt-1 text-2xl font-bold text-emerald-900">{counts.strong}</p>
        </div>
      </div>

      {reports.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <p className="text-sm font-semibold text-slate-800">No topics available to diagnose yet.</p>
          <p className="mt-1 text-xs text-slate-500">
            Upload your syllabus and extract topics first, then run diagnostic quizzes.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {reports.map((rep) => {
            const cfg = STATUS_CONFIG[rep.status] || STATUS_CONFIG.not_assessed;
            const accPct = rep.accuracy != null ? Math.round(rep.accuracy * 100) : null;
            const isOpen = Boolean(expanded[rep.id]);

            return (
              <div
                key={rep.id}
                className={`rounded-2xl border border-slate-200 bg-white p-5 shadow-sm ${cfg.border}`}
              >
                <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-start">
                  <div className="flex-1 space-y-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-bold text-slate-900">{rep.topic_name}</h3>
                      <span className={`rounded-full border px-2.5 py-0.5 text-xs font-bold ${cfg.badge}`}>
                        {cfg.label}
                      </span>
                      {rep.is_demo && (
                        <span className="rounded-full bg-blue-100 px-2 py-0.5 text-[10px] font-bold text-blue-700">
                          DEMO DATA
                        </span>
                      )}
                      <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-600">
                        Confidence: {rep.confidence}
                      </span>
                      <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-800">
                        <Flame className="h-3 w-3" />
                        Exam Freq: {rep.exam_frequency}
                      </span>
                    </div>

                    {/* Accuracy bar */}
                    <div className="max-w-lg">
                      <div className="mb-1 flex items-center justify-between text-xs">
                        <span className="font-medium text-slate-600">
                          {rep.attempted_questions > 0
                            ? `${rep.correct_answers} correct / ${rep.incorrect_answers} incorrect (${rep.attempted_questions} attempted)`
                            : 'No quiz questions attempted yet'}
                        </span>
                        <span className="font-bold text-slate-900">
                          {accPct != null ? `${accPct}%` : 'Unassessed'}
                        </span>
                      </div>
                      <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                        <div
                          className={`h-full rounded-full transition-all ${cfg.bar}`}
                          style={{ width: `${accPct != null ? Math.max(4, accPct) : 0}%` }}
                        />
                      </div>
                    </div>

                    <p className="text-xs text-slate-700 leading-relaxed">
                      <span className="font-semibold text-slate-900">Diagnosis:</span>{' '}
                      {rep.diagnostic_reason}
                    </p>
                    {rep.recommended_action && (
                      <p className="text-xs text-indigo-700">
                        <span className="font-semibold">Recommended Next Action:</span>{' '}
                        {rep.recommended_action}
                      </p>
                    )}
                  </div>

                  <div className="flex shrink-0 flex-wrap items-center gap-2">
                    <span className="rounded-xl bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-700">
                      Priority: {rep.priority_score.toFixed(2)}
                    </span>
                    <Link
                      to={`/quiz?topicId=${rep.topic_id}`}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                    >
                      <ClipboardCheck className="h-3.5 w-3.5" />
                      {rep.attempted_questions > 0 ? 'Retest Topic' : 'Test Now'}
                    </Link>
                    {rep.subtopic_breakdown?.length > 0 && (
                      <button
                        type="button"
                        onClick={() => toggleExpand(rep.id)}
                        className="inline-flex items-center gap-1 rounded-xl border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        Subtopics
                        {isOpen ? (
                          <ChevronUp className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronDown className="h-3.5 w-3.5" />
                        )}
                      </button>
                    )}
                  </div>
                </div>

                {/* Expandable Subtopic Breakdown */}
                {isOpen && rep.subtopic_breakdown?.length > 0 && (
                  <div className="mt-4 border-t border-slate-100 pt-4">
                    <p className="mb-2.5 text-xs font-bold uppercase tracking-wider text-slate-500">
                      Subtopic Mastery Breakdown
                    </p>
                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                      {rep.subtopic_breakdown.map((sub, idx) => (
                        <div
                          key={idx}
                          className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-slate-800">{sub.subtopic}</span>
                            <span
                              className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                                sub.status === 'weak'
                                  ? 'bg-rose-100 text-rose-700'
                                  : sub.status === 'medium'
                                  ? 'bg-amber-100 text-amber-700'
                                  : 'bg-emerald-100 text-emerald-700'
                              }`}
                            >
                              {Math.round(sub.accuracy * 100)}%
                            </span>
                          </div>
                          <p className="mt-1 text-[11px] text-slate-500">
                            {sub.correct}/{sub.attempted} correct
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
