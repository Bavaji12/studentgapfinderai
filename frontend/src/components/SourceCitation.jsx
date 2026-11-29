import React from 'react';
import { BookOpen } from 'lucide-react';

export default function SourceCitation({ citation }) {
  if (!citation || !citation.filename) return null;
  return (
    <span className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200/80 bg-indigo-50/70 px-2.5 py-1 text-xs font-medium text-indigo-800">
      <BookOpen className="h-3.5 w-3.5 text-indigo-600" />
      <span>{citation.filename}</span>
      {citation.page_number != null && (
        <span className="text-indigo-600">• Page {citation.page_number}</span>
      )}
      {citation.section_heading && (
        <span className="hidden text-indigo-500 sm:inline">({citation.section_heading})</span>
      )}
    </span>
  );
}
