import React, { useEffect, useState } from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  ScatterChart,
  Scatter,
  ZAxis,
} from 'recharts';
import { TrendingUp } from 'lucide-react';
import toast from 'react-hot-toast';
import api, { extractErrorMessage } from '../api/client';
import ProgressChart from '../components/ProgressChart';
import LoadingState from '../components/LoadingState';

export default function Progress() {
  const [progress, setProgress] = useState({ attempt_history: [], study_time_by_day: [] });
  const [topicPerf, setTopicPerf] = useState({ topics: [], distribution: [] });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const [pRes, tRes] = await Promise.all([
          api.get('/api/dashboard/progress'),
          api.get('/api/dashboard/topic-performance'),
        ]);
        if (active) {
          setProgress(pRes.data);
          setTopicPerf(tRes.data);
        }
      } catch (err) {
        toast.error(extractErrorMessage(err, 'Failed to load progress analytics.'));
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  if (loading) return <LoadingState message="Loading longitudinal progress analytics..." />;

  const pieData = (topicPerf.distribution || []).filter((d) => d.value > 0);

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2">
          <TrendingUp className="h-5 w-5 text-indigo-600" />
          <h2 className="text-lg font-bold text-slate-900">Learning Progress &amp; Mastery Analytics</h2>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          All charts reflect stored quiz attempts, gap classifications, and revision schedule logs.
        </p>
      </div>

      {/* Row 1: Score Trend + Weak/Medium/Strong Distribution */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
          <h3 className="mb-3 text-sm font-bold text-slate-900">Score Improvement Across Attempts</h3>
          {progress.attempt_history.length === 0 ? (
            <p className="py-16 text-center text-xs text-slate-400">
              Complete diagnostic quizzes to track score improvement over time.
            </p>
          ) : (
            <div style={{ width: '100%', height: 260 }}>
              <ResponsiveContainer>
                <LineChart data={progress.attempt_history} margin={{ top: 10, right: 20, left: -10, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="topic_name" tick={{ fontSize: 11, fill: '#475569' }} />
                  <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11, fill: '#64748b' }} />
                  <Tooltip formatter={(v) => [`${v}%`, 'Accuracy']} />
                  <Line
                    type="monotone"
                    dataKey="accuracy_pct"
                    stroke="#4f46e5"
                    strokeWidth={3}
                    dot={{ r: 5, fill: '#4f46e5' }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="mb-3 text-sm font-bold text-slate-900">Topic Mastery Distribution</h3>
          {pieData.length === 0 ? (
            <p className="py-16 text-center text-xs text-slate-400">No topic mastery data yet.</p>
          ) : (
            <div style={{ width: '100%', height: 260 }}>
              <ResponsiveContainer>
                <PieChart>
                  <Pie
                    data={pieData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={52}
                    outerRadius={82}
                    paddingAngle={4}
                  >
                    {pieData.map((entry, idx) => (
                      <Cell key={idx} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
          <div className="mt-2 flex flex-wrap justify-center gap-3 text-xs">
            {pieData.map((d) => (
              <span key={d.name} className="inline-flex items-center gap-1.5 text-slate-700">
                <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: d.color }} />
                {d.name} ({d.value})
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Row 2: Topic Accuracy + Study Time By Day */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="mb-3 text-sm font-bold text-slate-900">Topic-Wise Accuracy</h3>
          <ProgressChart data={topicPerf.topics} height={250} />
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="mb-3 text-sm font-bold text-slate-900">Planned vs Completed Study Minutes</h3>
          {progress.study_time_by_day.length === 0 ? (
            <p className="py-16 text-center text-xs text-slate-400">
              Generate a revision schedule to track daily study minutes.
            </p>
          ) : (
            <div style={{ width: '100%', height: 250 }}>
              <ResponsiveContainer>
                <BarChart data={progress.study_time_by_day}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="day" tick={{ fontSize: 11 }} />
                  <YAxis unit="m" tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="planned_minutes" name="Planned (min)" fill="#cbd5e1" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="completed_minutes" name="Completed (min)" fill="#4f46e5" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Row 3: Exam Weightage vs Accuracy + Attempt History Table */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="mb-1 text-sm font-bold text-slate-900">
            Exam Frequency vs Student Accuracy
          </h3>
          <p className="mb-3 text-xs text-slate-500">
            High exam frequency + low accuracy = highest revision urgency.
          </p>
          {topicPerf.topics.length === 0 ? (
            <p className="py-16 text-center text-xs text-slate-400">No topic data yet.</p>
          ) : (
            <div style={{ width: '100%', height: 240 }}>
              <ResponsiveContainer>
                <ScatterChart margin={{ top: 10, right: 20, bottom: 10, left: -10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" dataKey="exam_frequency" name="Exam Freq" tick={{ fontSize: 11 }} />
                  <YAxis type="number" dataKey="accuracy_pct" name="Accuracy" unit="%" domain={[0, 100]} tick={{ fontSize: 11 }} />
                  <ZAxis range={[90, 200]} />
                  <Tooltip
                    cursor={{ strokeDasharray: '3 3' }}
                    formatter={(val, name) => [name === 'Accuracy' ? `${val}%` : val, name]}
                  />
                  <Scatter name="Topics" data={topicPerf.topics} fill="#6366f1" />
                </ScatterChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="mb-3 text-sm font-bold text-slate-900">Quiz Attempt History</h3>
          {progress.attempt_history.length === 0 ? (
            <p className="py-12 text-center text-xs text-slate-400">No quiz attempts recorded yet.</p>
          ) : (
            <div className="max-h-60 overflow-y-auto divide-y divide-slate-100 text-xs">
              {[...progress.attempt_history].reverse().map((att) => (
                <div key={att.attempt_id} className="flex items-center justify-between py-2.5">
                  <div>
                    <p className="font-semibold text-slate-900">
                      {att.quiz_title}{' '}
                      {att.is_demo && (
                        <span className="ml-1 rounded bg-blue-100 px-1.5 py-0.5 text-[10px] text-blue-700">
                          DEMO
                        </span>
                      )}
                    </p>
                    <p className="text-[11px] text-slate-500">
                      {att.topic_name} • {new Date(att.created_at).toLocaleString()}
                    </p>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-1 font-bold ${
                      att.accuracy_pct >= 80
                        ? 'bg-emerald-100 text-emerald-700'
                        : att.accuracy_pct >= 50
                        ? 'bg-amber-100 text-amber-700'
                        : 'bg-rose-100 text-rose-700'
                    }`}
                  >
                    {att.accuracy_pct}%
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
