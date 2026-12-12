import { useEffect, useRef } from 'react';

export function Terminal({ text, title = 'terminal', height = 'h-56', placeholder = 'Output will appear here.' }: {
  text: string;
  title?: string;
  height?: string;
  placeholder?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (ref.current) ref.current.scrollTop = ref.current.scrollHeight;
  }, [text]);
  return (
    <div className="overflow-hidden rounded-xl border border-white/5 bg-ink-950">
      <div className="flex items-center gap-2 border-b border-white/5 bg-white/[0.02] px-4 py-2">
        <span className="h-2 w-2 rounded-full bg-rose-400/80" />
        <span className="h-2 w-2 rounded-full bg-amber-300/80" />
        <span className="h-2 w-2 rounded-full bg-emerald-400/80" />
        <span className="ml-2 font-mono text-[11px] uppercase tracking-[0.2em] text-slate-500">{title}</span>
      </div>
      <div ref={ref} className={`${height} overflow-auto whitespace-pre-wrap p-4 font-mono text-[12px] leading-5 text-slate-300`}>
        {text || <span className="text-slate-600">{placeholder}</span>}
      </div>
    </div>
  );
}
