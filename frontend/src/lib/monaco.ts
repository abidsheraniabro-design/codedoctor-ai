import * as monaco from 'monaco-editor';
import { loader } from '@monaco-editor/react';
import editorWorker from 'monaco-editor/esm/vs/editor/editor.worker?worker';
import jsonWorker from 'monaco-editor/esm/vs/language/json/json.worker?worker';
import cssWorker from 'monaco-editor/esm/vs/language/css/css.worker?worker';
import htmlWorker from 'monaco-editor/esm/vs/language/html/html.worker?worker';
import tsWorker from 'monaco-editor/esm/vs/language/typescript/ts.worker?worker';

(self as unknown as { MonacoEnvironment: unknown }).MonacoEnvironment = {
  getWorker(_moduleId: string, label: string) {
    if (label === 'json') return new jsonWorker();
    if (label === 'css' || label === 'scss' || label === 'less') return new cssWorker();
    if (label === 'html' || label === 'handlebars' || label === 'razor') return new htmlWorker();
    if (label === 'typescript' || label === 'javascript') return new tsWorker();
    return new editorWorker();
  }
};

loader.config({ monaco });

monaco.editor.defineTheme('codedoctor-dark', {
  base: 'vs-dark',
  inherit: true,
  rules: [
    { token: 'comment', foreground: '5b6b85', fontStyle: 'italic' },
    { token: 'keyword', foreground: '7c9cff' },
    { token: 'string', foreground: '6ee7c8' },
    { token: 'number', foreground: 'f6c177' },
    { token: 'type', foreground: '7ee7dc' },
    { token: 'function', foreground: 'c4b5fd' },
  ],
  colors: {
    'editor.background': '#0a1120',
    'editor.foreground': '#dce7f5',
    'editorLineNumber.foreground': '#33445f',
    'editorLineNumber.activeForeground': '#7c9cff',
    'editor.selectionBackground': '#1e3a5f',
    'editor.lineHighlightBackground': '#0f1a2c',
    'editorCursor.foreground': '#38e2c8',
    'editorIndentGuide.background1': '#152238',
    'editorGutter.background': '#0a1120',
    'editorWidget.background': '#0d1628',
    'editorSuggestWidget.background': '#0d1628',
    'editorSuggestWidget.selectedBackground': '#1a2a45',
  },
});

export default monaco;
