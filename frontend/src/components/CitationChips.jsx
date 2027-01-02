import React, { useState } from 'react';
import { FileText, ChevronDown, ChevronUp } from 'lucide-react';

export default function CitationChips({ citations = [] }) {
  const [expanded, setExpanded] = useState(null);

  if (!citations.length) return null;

  return (
    <div className="mt-3 pt-3 border-t border-[#E2E8F0] dark:border-slate-700/80">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B] dark:text-slate-400 mb-2">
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
                  ? 'border-[#8B5CF6] bg-[#F5F3FF] text-[#6D28D9] dark:bg-[#8B5CF6]/20 dark:text-[#DDD6FE] dark:border-[#8B5CF6]/60'
                  : 'border-[#E2E8F0] bg-[#FFFFFF] text-[#172033] hover:border-[#8B5CF6]/70 dark:border-slate-700 dark:bg-[#101828] dark:text-slate-200 dark:hover:border-[#8B5CF6]'
              }`}
            >
              <span className="font-mono text-[10px] font-bold text-[#8B5CF6] dark:text-[#A78BFA]">
                [{c.index}]
              </span>
              <FileText className="h-3 w-3 shrink-0 opacity-70" />
              <span className="max-w-[160px] truncate">{c.document_title}</span>
              <span className="text-[#64748B] dark:text-slate-400">p.{c.page_number}</span>
              {isOpen ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
            </button>
          );
        })}
      </div>

      {expanded !== null && (
        <div className="mt-2.5 rounded-xl border border-[#DDD6FE] bg-[#F5F3FF] p-3 text-xs dark:border-[#8B5CF6]/40 dark:bg-[#8B5CF6]/10">
          {citations
            .filter((c) => c.index === expanded)
            .map((c) => (
              <div key={c.index}>
                <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                  <span className="font-semibold text-[#6D28D9] dark:text-[#DDD6FE]">
                    [{c.index}] {c.document_title} — Page {c.page_number}
                  </span>
                  <span className="font-mono text-[11px] text-[#64748B] dark:text-slate-400">
                    similarity: {(c.score * 100).toFixed(0)}% · chunk #{c.chunk_index}
                  </span>
                </div>
                <p className="text-[#172033] dark:text-slate-200 leading-relaxed whitespace-pre-wrap">
                  “{c.excerpt}”
                </p>
              </div>
            ))}
        </div>
      )}
    </div>
  );
}
