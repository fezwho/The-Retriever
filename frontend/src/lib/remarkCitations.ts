interface MdNode {
  type: string
  value?: string
  url?: string
  children?: MdNode[]
}

const CITATION = /\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\]/g

/** Turns [1] and [2, 3] into links to #cite-n. Code nodes have no text children, so `items[0]` is left alone. */
export function remarkCitations() {
  return (tree: MdNode) => {
    const visit = (node: MdNode) => {
      if (!node.children) return
      node.children = node.children.flatMap((child) => {
        if (child.type !== 'text' || !child.value) {
          visit(child)
          return [child]
        }
        const out: MdNode[] = []
        let end = 0
        for (const match of child.value.matchAll(CITATION)) {
          out.push({ type: 'text', value: child.value.slice(end, match.index) })
          for (const n of match[1].split(','))
            out.push({ type: 'link', url: `#cite-${n.trim()}`, children: [{ type: 'text', value: n.trim() }] })
          end = match.index + match[0].length
        }
        out.push({ type: 'text', value: child.value.slice(end) })
        return out.filter((n) => n.type !== 'text' || n.value)
      })
    }
    visit(tree)
  }
}
