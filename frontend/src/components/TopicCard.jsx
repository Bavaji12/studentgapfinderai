import React from 'react';
import { ChevronRight, Flame } from 'lucide-react';

export default function TopicCard({ topic, onSelect, selected }) {
  return (
    <div
      onClick={() => onSelect?.(topic)}
      className={`cursor-pointer rounded-2xl border p-4 transition-all ${
        selected
          ? 'border-indigo-500 bg-indigo-50/40 shadow-sm'
          : 'border-slate-200 bg-white hover:border-indigo-200 hover:shadow-sm'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">{topic.topic_name}</h3>
          {topic.description && (
            <p className="mt-1 text-xs text-slate-500 line-clamp-2">{topic.description}</p>
          )}
        </div>
        <ChevronRight className="h-4 w-4 shrink-0 text-slate-400" />
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
        <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-medium text-slate-700">
          {topic.subtopics?.length || 0} subtopics
        </span>
        <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 font-medium text-amber-700">
          <Flame className="h-3 w-3" />
          Exam freq: {topic.past_paper_frequency}
        </span>
      </div>
    </div>
  );
}
