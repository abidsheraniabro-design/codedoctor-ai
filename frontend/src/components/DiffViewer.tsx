export function DiffViewer({ diff, emptyLabel = 'No changes.' }: { diff: string; emptyLabel?: string }) {
  if (!diff.trim()) {
    return <div className="rounded-xl border border-white/5 bg-ink-900/60 p-4 text-sm text-slate-500">{emptyLabel}</div>;
  }
  const lines = diff.split('\n');
  return (
    <pre className="max-h-[52vh] overflow-auto rounded-xl border border-white/5 bg-ink-950/90 p-0 font-mono text-[12px] leading-5">
      {lines.map((line, index) => {
        let className = 'text-slate-400';
        if (line.startsWith('+++') || line.startsWith('---')) className = 'text-slate-500 bg-white/[0.02]';
        else if (line.startsWith('+')) className = 'text-emerald-300 bg-emerald-500/10';
        else if (line.startsWith('-')) className = 'text-rose-300 bg-rose-500/10';
        else if (line.startsWith('@@')) className = 'text-sky-300 bg-sky-500/10';
        return (
          <div key={index} className={`px-4 ${className}`}>
            <span className="mr-3 inline-block w-6 select-none text-right text-slate-600">{index + 1}</span>
            <span className="whitespace-pre-wrap">{line || ' '}</span>
          </div>
        );
      })}
    </pre>
  );
}
