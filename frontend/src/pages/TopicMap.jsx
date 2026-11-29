import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Network,
  Sparkles,
  FileSearch,
  ChevronRight,
  Flame,
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Loader2,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { extractErrorMessage } from '../api/client';
import TopicCard from '../components/TopicCard';
import LoadingState from '../components/LoadingState';

export default function TopicMap() {
  const [topics, setTopics] = useState([]);
  const [selectedTopic, setSelectedTopic] = useState(null);
  const [paperQuestions, setPaperQuestions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [extracting, setExtracting] = useState(false);
  const [mappingPapers, setMappingPapers] = useState(false);

  const loadData = async () => {
    try {
      const [tRes, pqRes] = await Promise.all([
        api.get('/api/topics'),
        api.get('/api/topics/past-papers/questions'),
      ]);
      setTopics(tRes.data);
      setPaperQuestions(pqRes.data);
      if (tRes.data.length > 0 && !selectedTopic) {
        setSelectedTopic(tRes.data[0]);
      } else if (selectedTopic) {
        const refreshed = tRes.data.find((t) => t.id === selectedTopic.id);
        setSelectedTopic(refreshed || tRes.data[0] || null);
      }
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to load topics.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleExtractTopics = async () => {
    setExtracting(true);
    try {
      const res = await api.post('/api/topics/generate', {});
      toast.success(`Extracted ${res.data.length} syllabus topics!`);
      await loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to extract topics from syllabus.'));
    } finally {
      setExtracting(false);
    }
  };

  const handleMapPastPapers = async () => {
    setMappingPapers(true);
    try {
      const res = await api.post('/api/topics/map-past-papers');
      toast.success(
        `Mapped ${res.data.mapped_count} past-paper questions (${res.data.needs_review_count} need review).`
      );
      await loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to map past papers.'));
    } finally {
      setMappingPapers(false);
    }
  };

  const handleManualAssign = async (questionId, topicId) => {
    if (!topicId) return;
    try {
      await api.post('/api/topics/past-papers/assign', {
        past_paper_question_id: questionId,
        topic_id: Number(topicId),
      });
      toast.success('Past-paper question mapped and exam frequency updated.');
      await loadData();
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to assign question.'));
    }
  };

  if (loading) return <LoadingState message="Loading Topic Intelligence..." />;

  const reviewQuestions = paperQuestions.filter((q) => q.mapping_status !== 'mapped');

  return (
    <div className="space-y-6">
      {/* Action Header */}
      <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:flex-row sm:items-center">
        <div>
          <h2 className="text-base font-bold text-slate-900">Syllabus &amp; Exam Intelligence</h2>
          <p className="mt-1 text-xs text-slate-500">
            Extract structured topics from your syllabus and map past-paper questions to measure
            real examination weightage.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <button
            type="button"
            onClick={handleExtractTopics}
            disabled={extracting}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-60"
          >
            {extracting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            Extract Topics from Syllabus
          </button>
          <button
            type="button"
            onClick={handleMapPastPapers}
            disabled={mappingPapers}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-60"
          >
            {mappingPapers ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <FileSearch className="h-4 w-4" />
            )}
            Map Past Papers
          </button>
        </div>
      </div>

      {topics.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <Network className="mx-auto h-10 w-10 text-slate-400" />
          <h3 className="mt-3 text-base font-bold text-slate-900">No Syllabus Topics Extracted Yet</h3>
          <p className="mx-auto mt-1 max-w-md text-xs text-slate-500">
            Upload a Syllabus document in Study Materials, then click &ldquo;Extract Topics from
            Syllabus&rdquo; above.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          {/* Topic Tree List */}
          <div className="space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Syllabus Topics ({topics.length})
            </h3>
            {topics.map((topic) => (
              <TopicCard
                key={topic.id}
                topic={topic}
                selected={selectedTopic?.id === topic.id}
                onSelect={setSelectedTopic}
              />
            ))}
          </div>

          {/* Selected Topic Hierarchy & Mapped Questions */}
          <div className="space-y-6 lg:col-span-2">
            {selectedTopic && (
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="flex flex-col justify-between gap-3 border-b border-slate-100 pb-4 sm:flex-row sm:items-start">
                  <div>
                    <h3 className="text-lg font-bold text-slate-900">{selectedTopic.topic_name}</h3>
                    <p className="mt-1 text-xs text-slate-600">{selectedTopic.description}</p>
                  </div>
                  <Link
                    to={`/quiz?topicId=${selectedTopic.id}`}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                  >
                    <ClipboardCheck className="h-4 w-4" />
                    Test This Topic
                  </Link>
                </div>

                <div className="mt-4 flex flex-wrap gap-3 text-xs">
                  <span className="inline-flex items-center gap-1 rounded-lg bg-amber-50 px-3 py-1 font-semibold text-amber-800">
                    <Flame className="h-3.5 w-3.5" />
                    Past-Paper Frequency: {selectedTopic.past_paper_frequency}
                  </span>
                  <span className="rounded-lg bg-slate-100 px-3 py-1 font-semibold text-slate-700">
                    Syllabus Weightage: {selectedTopic.syllabus_weightage}x
                  </span>
                </div>

                {/* Subtopics */}
                <div className="mt-5">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                    Subtopics ({selectedTopic.subtopics?.length || 0})
                  </h4>
                  {selectedTopic.subtopics?.length > 0 ? (
                    <div className="mt-2.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {selectedTopic.subtopics.map((sub) => (
                        <div
                          key={sub.id}
                          className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs font-medium text-slate-800"
                        >
                          <ChevronRight className="h-3.5 w-3.5 text-indigo-500" />
                          <span>{sub.topic_name}</span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="mt-2 text-xs text-slate-400">No subtopics extracted.</p>
                  )}
                </div>

                {/* Past-Paper Questions Mapped to this Topic */}
                <div className="mt-6">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                    Matched Past Examination Questions
                  </h4>
                  <div className="mt-2.5 space-y-2">
                    {paperQuestions.filter(
                      (pq) => pq.topic_id === selectedTopic.id && pq.mapping_status === 'mapped'
                    ).length === 0 ? (
                      <p className="text-xs text-slate-400">
                        No past-paper questions mapped to this topic yet.
                      </p>
                    ) : (
                      paperQuestions
                        .filter(
                          (pq) => pq.topic_id === selectedTopic.id && pq.mapping_status === 'mapped'
                        )
                        .map((pq) => (
                          <div
                            key={pq.id}
                            className="rounded-xl border border-slate-200/80 bg-slate-50 p-3 text-xs"
                          >
                            <p className="font-medium text-slate-800">{pq.question_text}</p>
                            <div className="mt-1.5 flex items-center gap-3 text-[11px] text-slate-500">
                              <span className="inline-flex items-center gap-1 text-emerald-700">
                                <CheckCircle2 className="h-3 w-3" />
                                Confidence: {Math.round(pq.confidence * 100)}%
                              </span>
                              <span>
                                {pq.source_filename} (Page {pq.source_page || 1})
                              </span>
                            </div>
                          </div>
                        ))
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* Low-confidence / Unmapped Past-Paper Question Review */}
            {reviewQuestions.length > 0 && (
              <div className="rounded-2xl border border-amber-200 bg-amber-50/50 p-6 shadow-sm">
                <div className="flex items-center gap-2 text-amber-900">
                  <AlertTriangle className="h-4 w-4 text-amber-600" />
                  <h3 className="text-sm font-bold">
                    Unmapped / Low-Confidence Questions Review ({reviewQuestions.length})
                  </h3>
                </div>
                <p className="mt-1 text-xs text-amber-800">
                  Assign these past-paper questions manually to keep topic exam frequency accurate.
                </p>

                <div className="mt-4 space-y-3">
                  {reviewQuestions.map((q) => (
                    <div
                      key={q.id}
                      className="flex flex-col justify-between gap-3 rounded-xl border border-amber-200 bg-white p-3.5 sm:flex-row sm:items-center"
                    >
                      <div className="flex-1">
                        <p className="text-xs font-medium text-slate-900">{q.question_text}</p>
                        <p className="mt-1 text-[11px] text-slate-500">
                          {q.source_filename} • Confidence: {Math.round(q.confidence * 100)}%
                        </p>
                      </div>
                      <select
                        defaultValue=""
                        onChange={(e) => handleManualAssign(q.id, e.target.value)}
                        className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800"
                      >
                        <option value="" disabled>
                          Assign topic...
                        </option>
                        {topics.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.topic_name}
                          </option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
