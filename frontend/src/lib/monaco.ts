import * as monaco from 'monaco-editor/editor/editor.api'
import EditorWorker from 'monaco-editor/editor/editor.worker?worker'
import 'monaco-editor/features/find/register'
import 'monaco-editor/features/folding/register'
import 'monaco-editor/features/stickyScroll/register'
import 'monaco-editor/features/clipboard/register'
import 'monaco-editor/languages/definitions/cpp/register'
import 'monaco-editor/languages/definitions/csharp/register'
import 'monaco-editor/languages/definitions/css/register'
import 'monaco-editor/languages/definitions/go/register'
import 'monaco-editor/languages/definitions/html/register'
import 'monaco-editor/languages/definitions/ini/register'
import 'monaco-editor/languages/definitions/java/register'
import 'monaco-editor/languages/definitions/javascript/register'
import 'monaco-editor/languages/definitions/markdown/register'
import 'monaco-editor/languages/definitions/php/register'
import 'monaco-editor/languages/definitions/python/register'
import 'monaco-editor/languages/definitions/restructuredtext/register'
import 'monaco-editor/languages/definitions/ruby/register'
import 'monaco-editor/languages/definitions/rust/register'
import 'monaco-editor/languages/definitions/shell/register'
import 'monaco-editor/languages/definitions/sql/register'
import 'monaco-editor/languages/definitions/typescript/register'
import 'monaco-editor/languages/definitions/yaml/register'

self.MonacoEnvironment = { getWorker: () => new EditorWorker() }

// our language names (tree-sitter names or file extensions) that differ from Monaco's
const ALIASES: Record<string, string> = {
  tsx: 'typescript', md: 'markdown', rst: 'restructuredtext', yml: 'yaml', toml: 'ini', json: 'javascript',
  sh: 'shell', rs: 'rust', rb: 'ruby', cs: 'csharp', c: 'cpp', h: 'cpp',
}
export const monacoLanguage = (language: string) => ALIASES[language] ?? language

monaco.editor.defineTheme('dark', {
  base: 'vs-dark',
  inherit: true,
  rules: [
    { token: 'comment', foreground: '7d7b74', fontStyle: 'italic' },
    { token: 'keyword', foreground: 'c5a3e0' },
    { token: 'string', foreground: '9dc7a3' },
    { token: 'number', foreground: 'dba68a' },
    { token: 'type', foreground: '8dbbdc' },
    { token: 'tag', foreground: '8dbbdc' },
  ],
  colors: {
    'editor.background': '#131417', 'editor.foreground': '#dcdbd6', 'editorLineNumber.foreground': '#55565c',
    'editorLineNumber.activeForeground': '#a19f97', 'editorStickyScroll.background': '#191a1e',
    'editorWidget.background': '#222328', 'editor.lineHighlightBorder': '#00000000',
  },
})
monaco.editor.defineTheme('light', {
  base: 'vs',
  inherit: true,
  rules: [
    { token: 'comment', foreground: '73756f', fontStyle: 'italic' },
    { token: 'keyword', foreground: '7a3fa0' },
    { token: 'string', foreground: '2c7044' },
    { token: 'number', foreground: 'a34e1e' },
    { token: 'type', foreground: '1f5f91' },
    { token: 'tag', foreground: '1f5f91' },
  ],
  colors: {
    'editor.background': '#f2f3f1', 'editor.foreground': '#1b1c1f', 'editorLineNumber.foreground': '#a3a5a0',
    'editorLineNumber.activeForeground': '#5f615f', 'editorStickyScroll.background': '#fbfbfa',
    'editorWidget.background': '#fbfbfa', 'editor.lineHighlightBorder': '#00000000',
  },
})

export { monaco }
