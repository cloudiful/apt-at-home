import {
  Activity, AppWindow, AudioLines, Blocks, BookOpen, Boxes, Braces, CodeXml, Container,
  Database, FileText, Film, FolderSearch, Frame, GalleryHorizontal, GitBranch, GitFork,
  GitPullRequest, Grid2X2, Image, Layers, LayoutPanelLeft, MousePointer2,
  Package, Paintbrush, PanelsTopLeft, PenTool, Presentation, Rocket, Search,
  Settings, Sparkles, SquareTerminal, Table2, Terminal, TextCursor, Type, Video, Wand2,
  Workflow, Zap, type LucideIcon,
} from 'lucide-react'

export const categories = ['terminal', 'development', 'automation', 'ai', 'design', 'media', 'office', 'other'] as const
export type Category = typeof categories[number]

const tools: Record<string, [Category, LucideIcon, string?]> = {
  bottom: ['terminal', Activity, 'btm'], zellij: ['terminal', PanelsTopLeft],
  starship: ['terminal', Rocket], zoxide: ['terminal', FolderSearch],
  fzf: ['terminal', Search], 'fd-find': ['terminal', FolderSearch, 'fdfind'],
  chezmoi: ['terminal', Settings], neovim: ['development', TextCursor, 'nvim'],
  bun: ['development', Zap, 'bunx'], uv: ['development', Boxes, 'uvx'],
  'tree-sitter-cli': ['development', Braces, 'tree-sitter'], sccache: ['development', Database],
  'cargo-tauri': ['development', AppWindow], 'git-delta': ['development', GitBranch, 'delta'],
  glab: ['automation', GitFork, 'gitlab'], 'forgejo-cli': ['automation', GitPullRequest, 'fj'],
  'woodpecker-agent': ['automation', Workflow], 'woodpecker-cli': ['automation', Terminal],
  'rustfs-cli': ['automation', Container, 'rc'], kandev: ['ai', LayoutPanelLeft],
  opencode: ['ai', CodeXml], pi: ['ai', SquareTerminal], 'art-craft': ['ai', Sparkles, 'studio'],
  'craft-anything': ['ai', Wand2], 'artcraft-launcher': ['design', Grid2X2],
  cadcraft: ['design', Frame], designcraft: ['design', BookOpen], figcraft: ['design', MousePointer2],
  fontcraft: ['design', Type], lightcraft: ['design', GalleryHorizontal],
  materialcraft: ['design', Blocks], photocraft: ['design', Image], texturecraft: ['design', Paintbrush],
  vectorcraft: ['design', PenTool], anicraft: ['media', Film], effectcraft: ['media', Layers],
  filmcraft: ['media', Video], soundcraft: ['media', AudioLines], deckcraft: ['office', Presentation],
  gridcraft: ['office', Table2], pdfcraft: ['office', FileText], wordcraft: ['office', BookOpen],
}

const raw = 'https://raw.githubusercontent.com'
const woodpecker = `${raw}/woodpecker-ci/woodpecker/HEAD/docs/static/img/favicon.svg`
const icons = new Map<string, string>([
  ['bottom', `${raw}/ClementTsang/bottom/HEAD/assets/icons/bottom-system-monitor.svg`],
  ['bun', `${raw}/oven-sh/bun/HEAD/docs/logo/logo.svg`],
  ['cargo-tauri', `${raw}/tauri-apps/tauri/HEAD/crates/tauri-cli/templates/app/src-tauri/icons/128x128.png`],
  ['chezmoi', `${raw}/twpayne/chezmoi/HEAD/assets/images/logo-144px.png`],
  ['fd-find', `${raw}/sharkdp/fd/HEAD/doc/logo.svg`],
  ['forgejo-cli', 'https://forgejo.org/favicon.svg'],
  ['fzf', `${raw}/junegunn/i/HEAD/fzf-color.png`],
  ['glab', 'https://gitlab.com/favicon.ico'],
  ['kandev', `${raw}/kdlbs/kandev/HEAD/apps/desktop/src-tauri/icons/64x64.png`],
  ['neovim', `${raw}/neovim/neovim.github.io/HEAD/static/logos/neovim-mark-flat.svg`],
  ['opencode', `${raw}/anomalyco/opencode/HEAD/packages/desktop/apps/desktop/assets/icon-prod/128x128.png`],
  ['pi', `${raw}/earendil-works/pi/HEAD/apps/p2/public/icons/favicon.svg`],
  ['rustfs-cli', `${raw}/rustfs/console/HEAD/assets/logo-symbol.svg`],
  ['starship', `${raw}/starship/starship/HEAD/media/icon.svg`],
  ['tree-sitter-cli', `${raw}/tree-sitter/tree-sitter/HEAD/docs/src/assets/images/favicon-32x32.png`],
  ['uv', `${raw}/astral-sh/uv/HEAD/docs/assets/logo-letter.svg`],
  ['woodpecker-agent', woodpecker],
  ['woodpecker-cli', woodpecker],
  ['zellij', `${raw}/zellij-org/zellij/HEAD/zellij-utils/assets/icons/logo128.png`],
  ['zoxide', `${raw}/ajeetdsouza/zoxide/HEAD/contrib/logo-light.svg`],
])

function officialIcon(name: string, suite: boolean) {
  if (name === 'art-craft') return `${raw}/storytold/artcraft/HEAD/crates/desktop/artcraft/icons/128x128.png`
  if (suite) {
    const repo = name === 'artcraft-launcher' ? 'craft-launcher' : name
    return `${raw}/storytold/${repo}/HEAD/assets/app-icon/hicolor/64x64/apps/ai.storyteller.${name}.png`
  }
  return icons.get(name)
}

export function packageInfo(name: string) {
  const [category, icon, alias = ''] = Object.hasOwn(tools, name) ? tools[name]! : ['other' as const, Package]
  const suite = Object.hasOwn(tools, name) && name.includes('craft')
  return { category, icon, iconUrl: officialIcon(name, suite), suite, keywords: `${name} ${alias} ${suite ? 'artcraft' : ''}`.toLowerCase() }
}
