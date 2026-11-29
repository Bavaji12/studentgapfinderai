import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ClipboardCheck,
  Sparkles,
  ChevronLeft,
  ChevronRight,
  CheckCircle2,
  XCircle,
  Loader2,
  History,
  Activity,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { extractErrorMessage } from '../api/client';
import SourceCitation from '../components/SourceCitation';
import LoadingState from '../components/LoadingState';

export default function DiagnosticQuiz() {
  const [searchParams] = useSearchParams();
  const initialTopicId = searchParams.get('topicId') || '';

  const [topics, setTopics] = useState([]);
  const [quizzes, setQuizzes] = useState([]);
  const [selectedTopicId, setSelectedTopicId] = useState(initialTopicId);
  const [difficulty, setDifficulty] = useState('medium');
  const [numQuestions, setNumQuestions] = useState(3);

  const [activeQuiz, setActiveQuiz] = useState(null);
  const [currentIdx, setCurrentIdx] = useState(0);
  const [answers, setAnswers] = useState({});
  const [results, setResults] = useState(null);

  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const loadInitial = async () => {
    try {
      const [tRes, qRes] = await Promise.all([api.get('/api/topics'), api.get('/api/quizzes')]);
      setTopics(tRes.data);
      setQuizzes(qRes.data);
      if (!selectedTopicId && tRes.data.length > 0) {
        setSelectedTopicId(String(tRes.data[0].id));
      }
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to load quiz workspace.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadInitial();
  }, []);

  const handleGenerateQuiz = async (e) => {
    e.preventDefault();
    if (!selectedTopicId) {
      toast.error('Please select a syllabus topic first.');
      return;
    }
    setGenerating(true);
    setResults(null);
    try {
      const res = await api.post('/api/quizzes/generate', {
        topic_id: Number(selectedTopicId),
        difficulty,
        num_questions: Number(numQuestions),
      });
      setActiveQuiz(res.data);
      setCurrentIdx(0);
      setAnswers({});
      toast.success(`Generated ${res.data.total_questions}-question grounded diagnostic quiz!`);
      await loadInitial();
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Quiz generation failed.'));
    } finally {
      setGenerating(false);
    }
  };

  const handleOpenQuiz = async (quizId, showResults = false) => {
    try {
      if (showResults) {
        const res = await api.get(`/api/quizzes/${quizId}/results`);
        setResults(res.data);
        setActiveQuiz(null);
      } else {
        const res = await api.get(`/api/quizzes/${quizId}`);
        setActiveQuiz(res.data);
        setResults(null);
        setCurrentIdx(0);
        setAnswers({});
      }
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Unable to load quiz.'));
    }
  };

  const handleSubmitQuiz = async () => {
    if (!activeQuiz) return;
    const unanswered = activeQuiz.questions.filter((q) => !(answers[q.id] || '').trim()).length;
    const confirmMsg =
      unanswered > 0
        ? `You have ${unanswered} unanswered question(s). Submit quiz anyway?`
        : 'Submit your diagnostic quiz for grounded evaluation and gap recalculation?';
    if (!window.confirm(confirmMsg)) return;

    setSubmitting(true);
    try {
      const payload = {
        answers: activeQuiz.questions.map((q) => ({
          question_id: q.id,
          student_answer: answers[q.id] || '',
        })),
      };
      const res = await api.post(`/api/quizzes/${activeQuiz.id}/submit`, payload);
      setResults(res.data);
      setActiveQuiz(null);
      toast.success('Quiz evaluated! Gap Report and Revision Plan updated.');
      await loadInitial();
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Quiz evaluation failed.'));
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) return <LoadingState message="Loading Diagnostic Quiz Engine..." />;

  return (
    <div className="space-y-6">
      {/* Quiz Generator Controls */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex items-center gap-2">
          <ClipboardCheck className="h-5 w-5 text-indigo-600" />
          <h2 className="text-base font-bold text-slate-900">Generate Grounded Diagnostic Quiz</h2>
        </div>

        {topics.length === 0 ? (
          <p className="text-xs text-slate-500">
            No syllabus topics found yet. Visit{' '}
            <Link to="/topics" className="font-semibold text-indigo-600">
              Topic Intelligence
            </Link>{' '}
            to extract topics first.
          </p>
        ) : (
          <form onSubmit={handleGenerateQuiz} className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700">Syllabus Topic</label>
              <select
                value={selectedTopicId}
                onChange={(e) => setSelectedTopicId(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-indigo-500"
              >
                {topics.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.topic_name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700">Difficulty</label>
              <select
                value={difficulty}
                onChange={(e) => setDifficulty(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-indigo-500"
              >
                <option value="easy">Easy</option>
                <option value="medium">Medium</option>
                <option value="hard">Hard</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700">Questions</label>
              <div className="mt-1.5 flex gap-2">
                <select
                  value={numQuestions}
                  onChange={(e) => setNumQuestions(Number(e.target.value))}
                  className="w-20 rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-indigo-500"
                >
                  {[2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
                <button
                  type="submit"
                  disabled={generating}
                  className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-60"
                >
                  {generating ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Sparkles className="h-4 w-4" />
                  )}
                  {generating ? 'Generating...' : 'Generate'}
                </button>
              </div>
            </div>
          </form>
        )}
      </div>

      {/* Active Quiz Runner */}
      {activeQuiz && activeQuiz.questions?.length > 0 && (
        <div className="rounded-2xl border border-indigo-200 bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-4">
            <div>
              <h3 className="text-base font-bold text-slate-900">{activeQuiz.title}</h3>
              <p className="text-xs text-slate-500">
                Question {currentIdx + 1} of {activeQuiz.questions.length} • Answers are hidden until
                submission
              </p>
            </div>
            <div className="flex gap-1.5">
              {activeQuiz.questions.map((q, idx) => (
                <button
                  key={q.id}
                  type="button"
                  onClick={() => setCurrentIdx(idx)}
                  className={`h-8 w-8 rounded-lg text-xs font-bold transition-colors ${
                    idx === currentIdx
                      ? 'bg-indigo-600 text-white'
                      : (answers[q.id] || '').trim()
                      ? 'bg-indigo-100 text-indigo-800'
                      : 'bg-slate-100 text-slate-600'
                  }`}
                >
                  {idx + 1}
                </button>
              ))}
            </div>
          </div>

          {(() => {
            const q = activeQuiz.questions[currentIdx];
            return (
              <div className="mt-5 space-y-5">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 font-semibold text-indigo-700 uppercase">
                    {q.question_type === 'mcq' ? 'Multiple Choice' : 'Short Answer'}
                  </span>
                  {q.subtopic_name && (
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-medium text-slate-700">
                      Subtopic: {q.subtopic_name}
                    </span>
                  )}
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-medium capitalize text-slate-600">
                    {q.difficulty}
                  </span>
                </div>

                <p className="text-base font-semibold text-slate-900 leading-relaxed">
                  {q.question_text}
                </p>

                {q.question_type === 'mcq' && q.options ? (
                  <div className="space-y-2.5">
                    {q.options.map((opt, idx) => {
                      const selected = answers[q.id] === opt;
                      return (
                        <button
                          key={idx}
                          type="button"
                          onClick={() => setAnswers((prev) => ({ ...prev, [q.id]: opt }))}
                          className={`flex w-full items-center gap-3 rounded-xl border p-3.5 text-left text-sm transition-all ${
                            selected
                              ? 'border-indigo-600 bg-indigo-50/70 font-semibold text-indigo-950'
                              : 'border-slate-200 bg-white text-slate-800 hover:border-indigo-300'
                          }`}
                        >
                          <span
                            className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-xs font-bold ${
                              selected
                                ? 'border-indigo-600 bg-indigo-600 text-white'
                                : 'border-slate-300 text-slate-500'
                            }`}
                          >
                            {String.fromCharCode(65 + idx)}
                          </span>
                          <span>{opt}</span>
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <div>
                    <textarea
                      rows={4}
                      value={answers[q.id] || ''}
                      onChange={(e) => setAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))}
                      placeholder="Write your concise explanation grounded in your study notes..."
                      className="w-full rounded-xl border border-slate-300 p-3.5 text-sm text-slate-900 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
                    />
                  </div>
                )}

                <div className="flex items-center justify-between pt-2">
                  <button
                    type="button"
                    disabled={currentIdx === 0}
                    onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
                    className="inline-flex items-center gap-1 rounded-xl border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                  >
                    <ChevronLeft className="h-4 w-4" />
                    Previous
                  </button>

                  {currentIdx < activeQuiz.questions.length - 1 ? (
                    <button
                      type="button"
                      onClick={() =>
                        setCurrentIdx((i) => Math.min(activeQuiz.questions.length - 1, i + 1))
                      }
                      className="inline-flex items-center gap-1 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
                    >
                      Next
                      <ChevronRight className="h-4 w-4" />
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={handleSubmitQuiz}
                      disabled={submitting}
                      className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-60"
                    >
                      {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
                      {submitting ? 'Evaluating Answers...' : 'Submit Quiz for Diagnosis'}
                    </button>
                  )}
                </div>
              </div>
            );
          })()}
        </div>
      )}

      {/* Evaluated Results Screen */}
      {results && (
        <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-col justify-between gap-4 border-b border-slate-100 pb-4 sm:flex-row sm:items-center">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-lg font-bold text-slate-900">
                  Diagnostic Results {results.is_demo ? '(Demo)' : ''}
                </h3>
                <span
                  className={`rounded-full px-3 py-0.5 text-xs font-bold ${
                    results.accuracy >= 0.8
                      ? 'bg-emerald-100 text-emerald-700'
                      : results.accuracy >= 0.5
                      ? 'bg-amber-100 text-amber-700'
                      : 'bg-rose-100 text-rose-700'
                  }`}
                >
                  {Math.round(results.accuracy * 100)}% ({results.score}/{results.total_questions})
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-500">
                Topic: {results.topic_name || 'General'} • Evaluated{' '}
                {new Date(results.created_at).toLocaleString()}
              </p>
            </div>
            <Link
              to="/gap-report"
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              <Activity className="h-4 w-4" />
              Inspect Updated Gap Report
            </Link>
          </div>

          <div className="space-y-4">
            {results.answers.map((ans, idx) => (
              <div
                key={ans.question_id}
                className={`rounded-xl border p-4 ${
                  ans.is_correct
                    ? 'border-emerald-200 bg-emerald-50/40'
                    : 'border-rose-200 bg-rose-50/40'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="text-sm font-semibold text-slate-900">
                    Q{idx + 1}. {ans.question_text}
                  </p>
                  <span
                    className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold ${
                      ans.is_correct ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'
                    }`}
                  >
                    {ans.is_correct ? (
                      <CheckCircle2 className="h-3.5 w-3.5" />
                    ) : (
                      <XCircle className="h-3.5 w-3.5" />
                    )}
                    {ans.score}/{ans.max_score}
                  </span>
                </div>

                <div className="mt-3 grid grid-cols-1 gap-2 text-xs sm:grid-cols-2">
                  <div className="rounded-lg bg-white/80 p-2.5">
                    <span className="font-semibold text-slate-500">Your Answer:</span>
                    <p className="mt-0.5 text-slate-900">{ans.student_answer || '(No answer)'}</p>
                  </div>
                  <div className="rounded-lg bg-white/80 p-2.5">
                    <span className="font-semibold text-slate-500">Grounded Correct Answer:</span>
                    <p className="mt-0.5 font-medium text-emerald-800">{ans.correct_answer}</p>
                  </div>
                </div>

                <p className="mt-3 text-xs text-slate-700 leading-relaxed">
                  <span className="font-semibold">Evaluation Feedback:</span> {ans.feedback}
                </p>

                {ans.missing_concepts?.length > 0 && (
                  <p className="mt-1.5 text-xs text-rose-700">
                    <span className="font-semibold">Missing concepts:</span>{' '}
                    {ans.missing_concepts.join(', ')}
                  </p>
                )}

                <div className="mt-3">
                  <SourceCitation citation={ans.citation} />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Past Generated Quizzes */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex items-center gap-2">
          <History className="h-4 w-4 text-slate-500" />
          <h3 className="text-sm font-bold text-slate-900">Your Diagnostic Quizzes ({quizzes.length})</h3>
        </div>
        {quizzes.length === 0 ? (
          <p className="text-xs text-slate-400">No quizzes generated yet.</p>
        ) : (
          <div className="divide-y divide-slate-100">
            {quizzes.map((q) => (
              <div
                key={q.id}
                className="flex flex-col justify-between gap-3 py-3 sm:flex-row sm:items-center"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <p className="text-sm font-semibold text-slate-900">{q.title}</p>
                    {q.is_demo && (
                      <span className="rounded-full bg-blue-100 px-2 py-0.5 text-[10px] font-bold text-blue-700">
                        DEMO
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500">
                    {q.total_questions} questions • {q.difficulty} • {q.attempt_count} attempt(s)
                    {q.latest_accuracy != null &&
                      ` • Latest: ${Math.round(q.latest_accuracy * 100)}%`}
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => handleOpenQuiz(q.id, false)}
                    className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    Retake / Take Quiz
                  </button>
                  {q.attempt_count > 0 && (
                    <button
                      type="button"
                      onClick={() => handleOpenQuiz(q.id, true)}
                      className="rounded-xl bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
                    >
                      View Results
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
