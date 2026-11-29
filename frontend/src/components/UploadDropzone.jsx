import React, { useRef, useState } from 'react';
import { UploadCloud, FileText } from 'lucide-react';

export default function UploadDropzone({ onFileSelected, uploading, progress }) {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);

  const handleFiles = (files) => {
    if (files && files.length > 0) {
      onFileSelected(files[0]);
    }
  };

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        handleFiles(e.dataTransfer.files);
      }}
      onClick={() => !uploading && inputRef.current?.click()}
      className={`cursor-pointer rounded-2xl border-2 border-dashed p-8 text-center transition-all ${
        dragging
          ? 'border-indigo-500 bg-indigo-50/70'
          : 'border-slate-300 bg-slate-50/60 hover:border-indigo-400 hover:bg-indigo-50/30'
      } ${uploading ? 'pointer-events-none opacity-75' : ''}`}
    >
      <input
        ref={inputRef}
        type="file"
        accept=".pdf,.txt,application/pdf,text/plain"
        className="hidden"
        onChange={(e) => {
          handleFiles(e.target.files);
          e.target.value = '';
        }}
      />

      <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-100 text-indigo-600">
        <UploadCloud className="h-6 w-6" />
      </div>

      <p className="mt-3 text-sm font-semibold text-slate-800">
        {uploading ? 'Extracting, chunking & indexing document...' : 'Drag & drop PDF or TXT file here, or click to browse'}
      </p>
      <p className="mt-1 flex items-center justify-center gap-1.5 text-xs text-slate-500">
        <FileText className="h-3.5 w-3.5" />
        Supports PDF (.pdf) and plain text (.txt) up to 25 MB
      </p>

      {uploading && (
        <div className="mx-auto mt-4 max-w-xs">
          <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
            <div
              className="h-full rounded-full bg-indigo-600 transition-all duration-300"
              style={{ width: `${Math.max(15, progress)}%` }}
            />
          </div>
          <p className="mt-1 text-[11px] font-medium text-indigo-600">{progress}% uploaded</p>
        </div>
      )}
    </div>
  );
}
