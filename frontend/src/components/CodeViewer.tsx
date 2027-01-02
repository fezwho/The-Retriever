import { useEffect, useRef } from 'react'

import type { FileContent } from '../lib/api'
import { monaco, monacoLanguage } from '../lib/monaco'
import { useStore } from '../store'

export interface LineRange {
  start: number
  end: number
}

/** `visit` changes on every navigation, so choosing the same citation twice scrolls back to it. */
export default function CodeViewer({ file, range, cited, visit }: { file: FileContent; range: LineRange | null; cited: boolean; visit: string }) {
  const host = useRef<HTMLDivElement>(null)
  const editor = useRef<ReturnType<typeof monaco.editor.create>>(null)
  const theme = useStore((s) => s.theme)

  useEffect(() => {
    const instance = monaco.editor.create(host.current!, {
      readOnly: true,
      domReadOnly: true,
      automaticLayout: true,
      fontFamily: "'Geist Mono Variable', ui-monospace, Consolas, monospace",
      fontSize: 13,
      lineHeight: 21,
      minimap: { enabled: false },
      scrollBeyondLastLine: false,
      renderLineHighlight: 'none',
      overviewRulerLanes: 0,
      hideCursorInOverviewRuler: true,
      padding: { top: 12, bottom: 24 },
      scrollbar: { verticalScrollbarSize: 10, horizontalScrollbarSize: 10, useShadows: false },
      stickyScroll: { enabled: true, maxLineCount: 3 },
      unicodeHighlight: { ambiguousCharacters: false },
      ariaLabel: 'Source code',
    })
    editor.current = instance
    void document.fonts.ready.then(() => monaco.editor.remeasureFonts())
    return () => {
      editor.current = null
      instance.dispose()
    }
  }, [])

  useEffect(() => monaco.editor.setTheme(theme), [theme])

  useEffect(() => {
    const model = monaco.editor.createModel(file.content, monacoLanguage(file.language))
    // the default bracket colors include gold, which here only ever means evidence
    model.updateOptions({ bracketColorizationOptions: { enabled: false, independentColorPoolPerBracketType: false } })
    editor.current?.setModel(model)
    return () => model.dispose()
  }, [file])

  useEffect(() => {
    const instance = editor.current
    if (!instance || !range) return
    const last = instance.getModel()?.getLineCount() ?? range.end
    const lines = new monaco.Range(Math.min(range.start, last), 1, Math.min(range.end, last), 1)
    instance.revealLinesInCenterIfOutsideViewport(lines.startLineNumber, lines.endLineNumber)
    if (!cited) return
    const marks = instance.createDecorationsCollection([
      { range: lines, options: { isWholeLine: true, className: 'cited-line', linesDecorationsClassName: 'cited-gutter' } },
    ])
    return () => marks.clear()
  }, [file, range, cited, visit])

  return <div ref={host} className="h-full w-full" />
}
