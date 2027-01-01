import React, { useEffect, useRef, useState } from 'react';
import {
  Upload,
  FileText,
  Trash2,
  Eye,
  AlertCircle,
  CheckCircle2,
  X,
  Loader2,
  Layers,
  RefreshCw,
} from 'lucide-react';
import { api } from '../services/api.js';
import StatusBadge from '../components/StatusBadge.jsx';

function formatBytes(bytes) {
  if (!bytes) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function DocumentsPage() {
  const fileInputRef = useRef(null);
  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [message, setMessage] = useState({ type: '', text: '' });
  const [inspectDoc, setInspectDoc] = useState(null);
  const [chunks, setChunks] = useState([]);
  const [chunksLoading, setChunksLoading] = useState(false);
  const [reprocessingId, setReprocessingId] = useState(null);

  const loadDocs = async () => {
    try {
      const res = await api.documents.list();
      setDocs(res.documents || []);
    } catch (err) {
      setMessage({ type: 'error', text: err.message });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDocs();
  }, []);

  const handleUploadFile = async (file) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setMessage({ type: 'error', text: 'Only PDF files (.pdf) are supported.' });
      return;
    }
    setUploading(true);
    setMessage({ type: '', text: '' });
    try {
      const uploaded = await api.documents.upload(file);
      if (uploaded.status === 'failed') {
        setMessage({
          type: 'error',
          text: `Processing failed for "${uploaded.filename}": ${uploaded.error_message || 'Unknown extraction error.'}`,
        });
      } else {
        setMessage({
          type: 'success',
          text: `Processed "${uploaded.filename}" — ${uploaded.page_count} page(s), ${uploaded.chunk_count} indexed chunk(s).`,
        });
      }
      await loadDocs();
    } catch (err) {
      setMessage({ type: 'error', text: err.message });
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer?.files?.[0];
    handleUploadFile(file);
  };

  const handleInspect = async (doc) => {
    setInspectDoc(doc);
    setChunks([]);
    setChunksLoading(true);
    try {
      const data = await api.documents.chunks(doc.id);
      setChunks(data || []);
    } catch (err) {
      setMessage({ type: 'error', text: err.message });
    } finally {
      setChunksLoading(false);
    }
  };

  const handleReprocess = async (doc) => {
    setReprocessingId(doc.id);
    setMessage({ type: '', text: '' });
    try {
      const updated = await api.documents.reprocess(doc.id);
      if (updated.status === 'failed') {
        setMessage({
          type: 'error',
          text: `Reprocess failed for "${updated.filename}": ${updated.error_message || 'Unknown error.'}`,
        });
      } else {
        setMessage({
          type: 'success',
          text: `Re-indexed "${updated.filename}" — ${updated.page_count} page(s), ${updated.chunk_count} chunk(s).`,
        });
      }
      await loadDocs();
    } catch (err) {
      setMessage({ type: 'error', text: err.message });
    } finally {
      setReprocessingId(null);
    }
  };

  const handleDelete = async (doc) => {
    const ok = window.confirm(
      `Delete "${doc.filename}"? This removes the PDF file, extracted chunks, and vector embeddings.`
    );
    if (!ok) return;
    try {
      await api.documents.delete(doc.id);
      setMessage({ type: 'success', text: `Deleted "${doc.filename}" and its vector entries.` });
      if (inspectDoc?.id === doc.id) setInspectDoc(null);
      await loadDocs();
    } catch (err) {
      setMessage({ type: 'error', text: err.message });
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-[#172033] dark:text-white">
          Document Library
        </h1>
        <p className="mt-1 text-sm text-[#64748B] dark:text-slate-400">
          Upload study PDFs. Text is extracted page by page with PyMuPDF, cleaned, split into
          overlapping chunks, embedded, and stored privately under your account.
        </p>
      </div>

      {/* Upload Dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={handleDrop}
        className={`card border-2 border-dashed p-8 text-center transition-colors ${
          dragActive
            ? 'border-[#2563EB] bg-[#EFF6FF] dark:bg-[#2563EB]/15'
            : 'border-[#E2E8F0] dark:border-slate-700'
        }`}
      >
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#EFF6FF] text-[#2563EB] dark:bg-[#2563EB]/20 dark:text-blue-300">
          {uploading ? <Loader2 className="h-6 w-6 animate-spin" /> : <Upload className="h-6 w-6" />}
        </div>
        <h2 className="mt-4 text-base font-semibold text-[#172033] dark:text-white">
          {uploading ? 'Extracting, chunking & indexing PDF...' : 'Drop a PDF here to upload'}
        </h2>
        <p className="mt-1 text-xs text-[#64748B] dark:text-slate-400">
          PDF files only · Max 10 MB · Duplicate uploads are detected automatically
        </p>
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,application/pdf"
          className="hidden"
          onChange={(e) => handleUploadFile(e.target.files?.[0])}
        />
        <button
          type="button"
          disabled={uploading}
          onClick={() => fileInputRef.current?.click()}
          className="btn-primary mt-5"
        >
          <Upload className="h-4 w-4" />
          Choose PDF File
        </button>
      </div>

      {message.text && (
        <div
          className={`flex items-start gap-2.5 rounded-xl border px-4 py-3 text-sm ${
            message.type === 'error'
              ? 'border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C] dark:border-[#DC2626]/40 dark:bg-[#DC2626]/15 dark:text-red-300'
              : 'border-[#BBF7D0] bg-[#F0FDF4] text-[#15803D] dark:border-[#16A34A]/40 dark:bg-[#16A34A]/15 dark:text-green-300'
          }`}
        >
          {message.type === 'error' ? (
            <AlertCircle className="h-4.5 w-4.5 shrink-0 mt-0.5" />
          ) : (
            <CheckCircle2 className="h-4.5 w-4.5 shrink-0 mt-0.5" />
          )}
          <span className="flex-1">{message.text}</span>
          <button onClick={() => setMessage({ type: '', text: '' })} className="opacity-70 hover:opacity-100 cursor-pointer">
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Document Table */}
      <div className="card overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#E2E8F0] dark:border-slate-700/80">
          <h2 className="text-sm font-semibold text-[#172033] dark:text-white">
            Your Uploaded Documents ({docs.length})
          </h2>
        </div>

        {loading ? (
          <div className="p-8 text-center text-sm text-[#64748B]">Loading documents...</div>
        ) : docs.length === 0 ? (
          <div className="p-10 text-center">
            <FileText className="mx-auto h-9 w-9 text-slate-300 dark:text-slate-600" />
            <p className="mt-3 text-sm font-medium text-[#172033] dark:text-slate-200">
              Your library is empty
            </p>
            <p className="mt-1 text-xs text-[#64748B]">
              Upload your first PDF above to start asking grounded questions and generating quizzes.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#F8FAFC] text-xs font-semibold uppercase tracking-wide text-[#64748B] dark:bg-[#101828]/70 dark:text-slate-400">
                <tr>
                  <th className="px-5 py-3">Document</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Pages</th>
                  <th className="px-4 py-3">Chunks</th>
                  <th className="px-4 py-3">Size</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] dark:divide-slate-700/80">
                {docs.map((doc) => (
                  <tr key={doc.id} className="hover:bg-[#F8FAFC] dark:hover:bg-slate-800/40">
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-3">
                        <div className="rounded-lg bg-[#EFF6FF] p-2 text-[#2563EB] dark:bg-[#2563EB]/20 dark:text-blue-300">
                          <FileText className="h-4 w-4" />
                        </div>
                        <div className="min-w-0">
                          <div className="font-medium text-[#172033] dark:text-white truncate max-w-[260px]">
                            {doc.filename}
                          </div>
                          {doc.error_message && (
                            <div className="text-xs text-[#DC2626] dark:text-red-400 mt-0.5 max-w-[320px]">
                              {doc.error_message}
                            </div>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      <StatusBadge status={doc.status} />
                    </td>
                    <td className="px-4 py-3.5 text-[#172033] dark:text-slate-300">
                      {doc.page_count}
                    </td>
                    <td className="px-4 py-3.5 text-[#172033] dark:text-slate-300">
                      {doc.chunk_count}
                    </td>
                    <td className="px-4 py-3.5 text-[#64748B] dark:text-slate-400 text-xs">
                      {formatBytes(doc.file_size_bytes)}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex items-center gap-2">
                        {doc.status === 'completed' && (
                          <button
                            onClick={() => handleInspect(doc)}
                            className="btn-secondary px-3 py-1.5 text-xs"
                          >
                            <Eye className="h-3.5 w-3.5" />
                            Chunks
                          </button>
                        )}
                        <button
                          onClick={() => handleReprocess(doc)}
                          disabled={reprocessingId === doc.id}
                          className="btn-secondary px-2.5 py-1.5 text-xs"
                          title="Re-extract and re-index PDF"
                        >
                          <RefreshCw className={`h-3.5 w-3.5 ${reprocessingId === doc.id ? 'animate-spin' : ''}`} />
                        </button>
                        <button
                          onClick={() => handleDelete(doc)}
                          className="btn-danger px-2.5 py-1.5 text-xs"
                          title="Delete document and vectors"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Chunk Inspector Modal */}
      {inspectDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div
            className="absolute inset-0 bg-[#101828]/50 backdrop-blur-[2px]"
            onClick={() => setInspectDoc(null)}
          />
          <div className="relative z-10 flex max-h-[85vh] w-full max-w-3xl flex-col rounded-2xl bg-[#FFFFFF] shadow-2xl border border-[#E2E8F0] dark:bg-[#172033] dark:border-slate-700/80">
            <div className="flex items-center justify-between px-6 py-4 border-b border-[#E2E8F0] dark:border-slate-700/80">
              <div className="flex items-center gap-2.5 min-w-0">
                <Layers className="h-5 w-5 text-[#8B5CF6] shrink-0" />
                <div className="min-w-0">
                  <h3 className="text-sm font-semibold text-[#172033] dark:text-white truncate">
                    Indexed Chunks — {inspectDoc.filename}
                  </h3>
                  <p className="text-xs text-[#64748B]">
                    {chunks.length} chunk(s) stored in database and vector index
                  </p>
                </div>
              </div>
              <button
                onClick={() => setInspectDoc(null)}
                className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#F8FAFC] hover:text-[#172033] dark:hover:bg-slate-800 cursor-pointer"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-6 space-y-3">
              {chunksLoading ? (
                <div className="py-10 text-center text-sm text-[#64748B]">Loading chunks...</div>
              ) : (
                chunks.map((c) => (
                  <div
                    key={c.id}
                    className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 dark:border-slate-700/80 dark:bg-[#101828]"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs mb-2">
                      <span className="font-semibold text-[#2563EB] dark:text-[#60A5FA]">
                        Chunk #{c.chunk_index} · Page {c.page_number}
                      </span>
                      <span className="font-mono text-[11px] text-[#64748B]">
                        ~{c.token_count} words · {c.vector_id}
                      </span>
                    </div>
                    <p className="text-xs leading-relaxed text-[#172033] dark:text-slate-300 whitespace-pre-wrap">
                      {c.text}
                    </p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
