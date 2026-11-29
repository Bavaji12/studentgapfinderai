import React, { useEffect, useState } from 'react';
import {
  FileText,
  Trash2,
  CheckCircle2,
  AlertCircle,
  Search,
  Database,
  Sparkles,
} from 'lucide-react';
import toast from 'react-hot-toast';
import api, { extractErrorMessage } from '../api/client';
import UploadDropzone from '../components/UploadDropzone';
import LoadingState from '../components/LoadingState';

const DOC_TYPES = [
  { value: 'study_material', label: 'Study Material (Notes / Textbook)' },
  { value: 'syllabus', label: 'Syllabus' },
  { value: 'past_paper', label: 'Past Examination Paper' },
];

export default function Materials() {
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [docType, setDocType] = useState('study_material');
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);

  // RAG Inspector State (Section 10 requirement)
  const [ragQuery, setRagQuery] = useState('');
  const [ragResults, setRagResults] = useState(null);
  const [ragLoading, setRagLoading] = useState(false);
  const [ragHealth, setRagHealth] = useState(null);

  const loadDocuments = async () => {
    try {
      const [docsRes, healthRes] = await Promise.all([
        api.get('/api/documents'),
        api.get('/api/rag/health'),
      ]);
      setDocuments(docsRes.data);
      setRagHealth(healthRes.data);
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to load documents.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDocuments();
  }, []);

  const handleUpload = async (file) => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('document_type', docType);

    setUploading(true);
    setProgress(10);
    try {
      await api.post('/api/documents/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (evt) => {
          if (evt.total) {
            setProgress(Math.round((evt.loaded / evt.total) * 100));
          }
        },
      });
      toast.success(`Processed "${file.name}" and indexed vector chunks.`);
      await loadDocuments();
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to upload or process document.'));
    } finally {
      setUploading(false);
      setProgress(0);
    }
  };

  const handleDelete = async (doc) => {
    if (!window.confirm(`Delete "${doc.filename}" and all its indexed vector chunks?`)) return;
    try {
      await api.delete(`/api/documents/${doc.id}`);
      toast.success(`Deleted "${doc.filename}".`);
      await loadDocuments();
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Failed to delete document.'));
    }
  };

  const handleRagTest = async (e) => {
    e.preventDefault();
    if (!ragQuery.trim()) return;
    setRagLoading(true);
    try {
      const res = await api.post('/api/rag/retrieve', {
        query: ragQuery.trim(),
        top_k: 4,
        document_type: 'study_material',
      });
      setRagResults(res.data);
    } catch (err) {
      toast.error(extractErrorMessage(err, 'RAG retrieval failed.'));
    } finally {
      setRagLoading(false);
    }
  };

  if (loading) return <LoadingState message="Loading your study material library..." />;

  return (
    <div className="space-y-6">
      {/* Upload Card */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-5 flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <h2 className="text-base font-bold text-slate-900">Upload Study Documents</h2>
            <p className="text-xs text-slate-500">
              Files are extracted page-by-page, split into ~600-char chunks, and stored in your
              isolated vector partition.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <label className="text-xs font-semibold text-slate-700">Category:</label>
            <select
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800 outline-none focus:border-indigo-500"
            >
              {DOC_TYPES.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <UploadDropzone onFileSelected={handleUpload} uploading={uploading} progress={progress} />
      </div>

      {/* Document List */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-slate-900">
            Uploaded Library ({documents.length})
          </h3>
          {ragHealth && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
              <Database className="h-3.5 w-3.5 text-indigo-600" />
              Vector Index: {ragHealth.indexed_chunks} chunks ({ragHealth.gemini_configured ? 'Gemini Ready' : 'Dev Fallback Mode'})
            </span>
          )}
        </div>

        {documents.length === 0 ? (
          <p className="py-8 text-center text-sm text-slate-400">
            No documents uploaded yet. Upload your Syllabus, Study Material, and Past Papers above.
          </p>
        ) : (
          <div className="divide-y divide-slate-100">
            {documents.map((doc) => (
              <div
                key={doc.id}
                className="flex flex-col justify-between gap-3 py-3.5 sm:flex-row sm:items-center"
              >
                <div className="flex items-start gap-3">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                    <FileText className="h-5 w-5" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-slate-900">{doc.filename}</p>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 font-medium capitalize text-slate-700">
                        {doc.document_type.replace('_', ' ')}
                      </span>
                      <span>{doc.total_pages} page(s)</span>
                      <span>•</span>
                      <span>{doc.total_chunks} chunks</span>
                      <span>•</span>
                      <span>{(doc.file_size_bytes / 1024).toFixed(1)} KB</span>
                    </div>
                    {doc.error_message && (
                      <p className="mt-1 text-[11px] text-amber-700">{doc.error_message}</p>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${
                      doc.processing_status === 'completed'
                        ? 'bg-emerald-50 text-emerald-700'
                        : 'bg-rose-50 text-rose-700'
                    }`}
                  >
                    {doc.processing_status === 'completed' ? (
                      <CheckCircle2 className="h-3.5 w-3.5" />
                    ) : (
                      <AlertCircle className="h-3.5 w-3.5" />
                    )}
                    {doc.processing_status}
                  </span>

                  <button
                    type="button"
                    onClick={() => handleDelete(doc)}
                    className="rounded-lg p-2 text-slate-400 transition-colors hover:bg-rose-50 hover:text-rose-600"
                    title="Delete document and chunks"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* RAG Inspection & Debugging Panel */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-3 flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-indigo-600" />
          <h3 className="text-sm font-bold text-slate-900">
            RAG Retrieval Inspector (Stage A Verification)
          </h3>
        </div>
        <p className="mb-4 text-xs text-slate-500">
          Inspect exact vector chunks, cosine similarity scores, filenames, and page numbers
          retrieved strictly for your account before any AI generation occurs.
        </p>

        <form onSubmit={handleRagTest} className="flex flex-col gap-2 sm:flex-row">
          <div className="relative flex-1">
            <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={ragQuery}
              onChange={(e) => setRagQuery(e.target.value)}
              placeholder="Test retrieval query (e.g., Second Normal Form partial dependency)..."
              className="w-full rounded-xl border border-slate-300 bg-white py-2 pl-10 pr-4 text-sm outline-none focus:border-indigo-500"
            />
          </div>
          <button
            type="submit"
            disabled={ragLoading}
            className="rounded-xl bg-slate-900 px-5 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {ragLoading ? 'Retrieving...' : 'Run Stage-A Retrieval'}
          </button>
        </form>

        {ragResults && (
          <div className="mt-4 space-y-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-slate-700">
                Evidence sufficient:{' '}
                <span className={ragResults.sufficient_evidence ? 'text-emerald-600' : 'text-rose-600'}>
                  {ragResults.sufficient_evidence ? 'Yes' : 'No'}
                </span>
              </span>
              <span className="text-slate-500">Embedding mode: {ragResults.embedding_mode}</span>
            </div>

            {ragResults.chunks.length === 0 ? (
              <p className="rounded-xl border border-dashed border-slate-200 p-4 text-xs text-slate-500">
                No matching chunks found in your study material vector collection.
              </p>
            ) : (
              ragResults.chunks.map((ch) => (
                <div key={ch.chunk_id} className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
                  <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-indigo-700">
                      {ch.filename} • Page {ch.page_number ?? 'N/A'} ({ch.section_heading})
                    </span>
                    <span className="rounded-md bg-white px-2 py-0.5 font-mono text-[11px] text-slate-600">
                      similarity: {ch.similarity} | dist: {ch.distance}
                    </span>
                  </div>
                  <p className="text-xs text-slate-700 leading-relaxed">{ch.text}</p>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
}
