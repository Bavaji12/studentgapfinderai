import React, { useEffect, useRef, useState } from 'react';
import { Send, MessageSquareText, AlertTriangle, Loader2, ShieldCheck } from 'lucide-react';
import toast from 'react-hot-toast';
import api, { extractErrorMessage } from '../api/client';
import SourceCitation from '../components/SourceCitation';
import LoadingState from '../components/LoadingState';

export default function StudyTutor() {
  const [topics, setTopics] = useState([]);
  const [selectedTopicId, setSelectedTopicId] = useState('');
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const [tRes, hRes] = await Promise.all([
          api.get('/api/topics'),
          api.get('/api/tutor/history'),
        ]);
        if (active) {
          setTopics(tRes.data);
          setMessages(hRes.data);
        }
      } catch (err) {
        toast.error(extractErrorMessage(err, 'Failed to load AI Study Tutor.'));
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleAsk = async (e) => {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) return;

    const optimisticUserMsg = {
      id: `temp-${Date.now()}`,
      role: 'user',
      content: trimmed,
      topic_name: topics.find((t) => String(t.id) === selectedTopicId)?.topic_name || null,
      citations: [],
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUserMsg]);
    setQuestion('');
    setSending(true);

    try {
      const res = await api.post('/api/tutor/chat', {
        topic_id: selectedTopicId ? Number(selectedTopicId) : null,
        question: trimmed,
      });
      setMessages((prev) => [...prev, res.data]);
    } catch (err) {
      toast.error(extractErrorMessage(err, 'AI Tutor could not answer right now.'));
    } finally {
      setSending(false);
    }
  };

  if (loading) return <LoadingState message="Loading grounded AI Study Tutor..." />;

  return (
    <div className="flex h-[calc(100vh-8.5rem)] flex-col rounded-2xl border border-slate-200 bg-white shadow-sm">
      {/* Header */}
      <div className="flex flex-col justify-between gap-3 border-b border-slate-200 px-5 py-4 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2">
            <MessageSquareText className="h-5 w-5 text-indigo-600" />
            <h2 className="text-base font-bold text-slate-900">Source-Grounded AI Study Tutor</h2>
          </div>
          <p className="mt-0.5 flex items-center gap-1 text-xs text-slate-500">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
            Answers strictly from your uploaded Study Materials with page-level citations.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label className="text-xs font-semibold text-slate-600">Topic Context:</label>
          <select
            value={selectedTopicId}
            onChange={(e) => setSelectedTopicId(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 outline-none focus:border-indigo-500"
          >
            <option value="">All Uploaded Materials</option>
            {topics.map((t) => (
              <option key={t.id} value={t.id}>
                {t.topic_name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Chat Stream */}
      <div className="flex-1 space-y-4 overflow-y-auto p-5">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <div className="rounded-2xl bg-indigo-50 p-4 text-indigo-600">
              <MessageSquareText className="h-8 w-8" />
            </div>
            <h3 className="mt-3 text-sm font-bold text-slate-900">
              Ask a concept question from your notes
            </h3>
            <p className="mt-1 max-w-md text-xs text-slate-500">
              Example: &ldquo;Explain Second Normal Form in simple language.&rdquo; If a concept is
              missing from your uploaded materials, the tutor will explicitly notify you rather than
              hallucinating.
            </p>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`max-w-2xl rounded-2xl px-4 py-3 text-sm ${
                  msg.role === 'user'
                    ? 'bg-indigo-600 text-white'
                    : msg.insufficient_coverage
                    ? 'border border-amber-200 bg-amber-50 text-amber-950'
                    : 'border border-slate-200 bg-slate-50 text-slate-900'
                }`}
              >
                {msg.topic_name && (
                  <p
                    className={`mb-1 text-[10px] font-bold uppercase tracking-wider ${
                      msg.role === 'user' ? 'text-indigo-200' : 'text-indigo-600'
                    }`}
                  >
                    Topic: {msg.topic_name}
                  </p>
                )}

                {msg.insufficient_coverage && (
                  <div className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-amber-800">
                    <AlertTriangle className="h-4 w-4" />
                    Insufficient Source Coverage
                  </div>
                )}

                <p className="whitespace-pre-wrap leading-relaxed text-[13px]">{msg.content}</p>

                {msg.role === 'assistant' && msg.citations?.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-200/80 pt-2.5">
                    {msg.citations.map((cite, idx) => (
                      <SourceCitation key={idx} citation={cite} />
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))
        )}
        {sending && (
          <div className="flex justify-start">
            <div className="inline-flex items-center gap-2 rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
              <Loader2 className="h-4 w-4 animate-spin text-indigo-600" />
              Retrieving chunks and verifying citations...
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <form onSubmit={handleAsk} className="border-t border-slate-200 p-4">
        <div className="flex gap-2.5">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a question grounded in your uploaded study materials..."
            className="flex-1 rounded-xl border border-slate-300 px-4 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
            disabled={sending}
          />
          <button
            type="submit"
            disabled={sending || !question.trim()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            Ask Tutor
          </button>
        </div>
      </form>
    </div>
  );
}
