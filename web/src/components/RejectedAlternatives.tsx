import { useState } from "react";
import type { Candidate } from "../types";

interface Props {
  rejected: Candidate[];
}

export function RejectedAlternatives({ rejected }: Props) {
  const [open, setOpen] = useState(false);
  if (rejected.length === 0) return null;

  return (
    <div className="border-t border-slate-200 pt-3">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center justify-between text-xs uppercase tracking-wide text-slate-500 font-medium hover:text-slate-900"
      >
        <span>Rejected alternatives ({rejected.length})</span>
        <span aria-hidden>{open ? "−" : "+"}</span>
      </button>
      {open && (
        <ul className="mt-2 space-y-2">
          {rejected.map((c) => (
            <li key={c.product_id} className="rounded-md bg-slate-50 px-3 py-2 text-sm">
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-medium text-slate-900">{c.product_name}</span>
                <span className="text-xs text-slate-500">${c.cpm.toFixed(0)} CPM</span>
              </div>
              <p className="text-xs text-slate-600 mt-1">
                {c.rejection_reason ?? "No reason provided."}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
