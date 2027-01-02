import MarkdownIt from 'markdown-it'

// Raw HTML in model output is escaped instead of rendered, so a reply can
// never inject scripts into the page. Links open in a new tab.
const parser = new MarkdownIt({ html: false, linkify: true, breaks: true })
parser.renderer.rules.link_open = (tokens, index, options, _env, self) => {
  tokens[index].attrSet('target', '_blank')
  tokens[index].attrSet('rel', 'noopener')
  return self.renderToken(tokens, index, options)
}

export function renderMarkdown(text: string) {
  return parser.render(text)
}
