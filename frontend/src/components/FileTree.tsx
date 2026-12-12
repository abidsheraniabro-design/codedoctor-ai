import { useState } from 'react';
import { ChevronRight, FileCode2, Folder, FolderOpen } from 'lucide-react';
import type { TreeNode } from '../types';

function Node({ node, activePath, onOpen, depth }: {
  node: TreeNode;
  activePath: string;
  onOpen: (path: string) => void;
  depth: number;
}) {
  const [open, setOpen] = useState(depth < 2);
  if (node.type === 'file') {
    return (
      <button
        onClick={() => onOpen(node.path)}
        className={`group flex w-full items-center gap-2 rounded-lg py-1.5 pr-2 text-left text-[13px] transition ${
          activePath === node.path ? 'bg-brand-500/10 text-brand-300' : 'text-slate-400 hover:bg-white/5 hover:text-slate-200'
        }`}
        style={{ paddingLeft: 8 + depth * 12 }}
      >
        <FileCode2 size={14} className="shrink-0 opacity-70" />
        <span className="truncate">{node.name}</span>
      </button>
    );
  }
  return (
    <div>
      <button
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center gap-1.5 rounded-lg py-1.5 pr-2 text-left text-[13px] text-slate-300 hover:bg-white/5"
        style={{ paddingLeft: 4 + depth * 12 }}
      >
        <ChevronRight size={13} className={`shrink-0 transition ${open ? 'rotate-90' : ''}`} />
        {open ? <FolderOpen size={14} className="text-brand-400/80" /> : <Folder size={14} className="text-slate-500" />}
        <span className="truncate">{node.name}</span>
      </button>
      {open && node.children?.map((child) => (
        <Node key={child.path} node={child} activePath={activePath} onOpen={onOpen} depth={depth + 1} />
      ))}
    </div>
  );
}

export function FileTree({ tree, activePath, onOpen }: { tree: TreeNode | null; activePath: string; onOpen: (path: string) => void }) {
  if (!tree) return <div className="p-3 text-xs text-slate-500">No files yet.</div>;
  return (
    <div className="space-y-0.5 py-2">
      {tree.children?.map((node) => (
        <Node key={node.path} node={node} activePath={activePath} onOpen={onOpen} depth={0} />
      ))}
    </div>
  );
}
