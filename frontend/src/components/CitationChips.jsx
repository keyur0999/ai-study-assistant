import React, { useState } from 'react';
import { FileText, ChevronDown, ChevronUp } from 'lucide-react';

export default function CitationChips({ citations = [] }) {
  const [expanded, setExpanded] = useState(null);

  if (!citations.length) return null;

  return (
    <div className="mt-3 pt-3 border-t border-slate-200/80 dark:border-slate-700/80">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-2">
        Verified Sources ({citations.length})
      </div>
      <div className="flex flex-wrap gap-2">
        {citations.map((c) => {
          const isOpen = expanded === c.index;
          return (
            <button
              key={`${c.document_id}-${c.chunk_index}-${c.index}`}
              type="button"
              onClick={() => setExpanded(isOpen ? null : c.index)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium cursor-pointer ${
                isOpen
                  ? 'border-teal-500 bg-teal-50 text-teal-800 dark:bg-teal-950/60 dark:text-teal-200 dark:border-teal-700'
                  : 'border-slate-200 bg-slate-50 text-slate-700 hover:border-teal-400 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-200'
              }`}
            >
              <span className="font-mono text-[10px] font-bold text-[#0F3557] dark:text-teal-400">
                [{c.index}]
              </span>
              <FileText className="h-3 w-3 shrink-0 opacity-70" />
              <span className="max-w-[160px] truncate">{c.document_title}</span>
              <span className="text-slate-500 dark:text-slate-400">p.{c.page_number}</span>
              {isOpen ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
            </button>
          );
        })}
      </div>

      {expanded !== null && (
        <div className="mt-2.5 rounded-xl border border-teal-200/80 bg-teal-50/50 p-3 text-xs dark:border-teal-900 dark:bg-teal-950/30">
          {citations
            .filter((c) => c.index === expanded)
            .map((c) => (
              <div key={c.index}>
                <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                  <span className="font-semibold text-[#0F3557] dark:text-teal-300">
                    [{c.index}] {c.document_title} — Page {c.page_number}
                  </span>
                  <span className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
                    similarity: {(c.score * 100).toFixed(0)}% · chunk #{c.chunk_index}
                  </span>
                </div>
                <p className="text-slate-700 dark:text-slate-300 leading-relaxed whitespace-pre-wrap">
                  “{c.excerpt}”
                </p>
              </div>
            ))}
        </div>
      )}
    </div>
  );
}
