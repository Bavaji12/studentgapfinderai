import React, { useEffect, useState } from 'react';
import { Settings as SettingsIcon, Save, CheckCircle2, Loader2 } from 'lucide-react';
import toast from 'react-hot-toast';
import api, { extractErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';

export default function Settings() {
  const { user, refreshUser } = useAuth();
  const [name, setName] = useState(user?.name || '');
  const [examName, setExamName] = useState(user?.exam_name || '');
  const [examDate, setExamDate] = useState(user?.exam_date || '');
  const [dailyHours, setDailyHours] = useState(user?.preferred_daily_hours || 2.0);
  const [sessionMinutes, setSessionMinutes] = useState(user?.preferred_session_minutes || 45);
  const [saving, setSaving] = useState(false);
  const [ragHealth, setRagHealth] = useState(null);

  useEffect(() => {
    api
      .get('/api/rag/health')
      .then((res) => setRagHealth(res.data))
      .catch(() => {});
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.put('/api/auth/me', {
        name: name.trim(),
        exam_name: examName.trim() || null,
        exam_date: examDate || null,
        preferred_daily_hours: Number(dailyHours),
        preferred_session_minutes: Number(sessionMinutes),
      });
      await refreshUser();
      toast.success('Profile and examination preferences saved.');
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to save settings.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-5 flex items-center gap-2">
          <SettingsIcon className="h-5 w-5 text-indigo-600" />
          <h2 className="text-base font-bold text-slate-900">Student Profile &amp; Exam Preferences</h2>
        </div>

        <form onSubmit={handleSave} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold text-slate-700">Full Name</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500"
                required
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700">Email Address</label>
              <input
                type="email"
                value={user?.email || ''}
                disabled
                className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-100 px-3.5 py-2 text-sm text-slate-500"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold text-slate-700">Target Examination</label>
              <input
                type="text"
                value={examName}
                onChange={(e) => setExamName(e.target.value)}
                placeholder="e.g., Computer Science Final Exam"
                className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700">Target Exam Date</label>
              <input
                type="date"
                value={examDate}
                onChange={(e) => setExamDate(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold text-slate-700">
                Available Daily Study Hours
              </label>
              <input
                type="number"
                min={0.5}
                max={16}
                step={0.5}
                value={dailyHours}
                onChange={(e) => setDailyHours(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700">
                Preferred Session Duration (minutes)
              </label>
              <input
                type="number"
                min={15}
                max={180}
                step={5}
                value={sessionMinutes}
                onChange={(e) => setSessionMinutes(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500"
              />
            </div>
          </div>

          <div className="pt-2">
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-60"
            >
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
              Save Preferences
            </button>
          </div>
        </form>
      </div>

      {/* System & AI Status */}
      {ragHealth && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h3 className="text-sm font-bold text-slate-900">Account Isolation &amp; AI Backend Status</h3>
          <div className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">
            <div className="rounded-xl bg-slate-50 p-3">
              <span className="text-slate-500">Vector Collection:</span>
              <p className="mt-0.5 font-mono font-semibold text-slate-900">
                {ragHealth.collection_name} ({ragHealth.indexed_chunks} chunks)
              </p>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <span className="text-slate-500">Gemini API Integration:</span>
              <p className="mt-0.5 flex items-center gap-1.5 font-semibold text-slate-900">
                <CheckCircle2
                  className={`h-4 w-4 ${
                    ragHealth.gemini_configured ? 'text-emerald-600' : 'text-amber-500'
                  }`}
                />
                {ragHealth.gemini_configured
                  ? `Connected (${ragHealth.embedding_model})`
                  : 'API Key not set in backend .env'}
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
