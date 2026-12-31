import {
  Activity, AppWindow, AudioLines, Blocks, BookOpen, Boxes, Braces, CodeXml, Container,
  Database, FileText, Film, FolderSearch, Frame, GalleryHorizontal, GitBranch, GitFork,
  GitPullRequest, Grid2X2, Image, Layers, LayoutPanelLeft, MousePointer2,
  Package, Paintbrush, PanelsTopLeft, PenTool, Presentation, Rocket, Search,
  Settings, Sparkles, SquareTerminal, Table2, Terminal, TextCursor, Type, Video, Wand2,
  Workflow, Zap, type LucideIcon,
} from 'lucide-react'
import icons from '../../../packaging/icons.json'

export const categories = ['terminal', 'development', 'automation', 'ai', 'design', 'media', 'office', 'other'] as const
export type Category = typeof categories[number]

const tools: Record<string, [Category, LucideIcon, string?]> = {
  'bw-cli': ['terminal', Package, 'bw bitwarden'],
  bottom: ['terminal', Activity, 'btm'], zellij: ['terminal', PanelsTopLeft],
  ghostty: ['terminal', Terminal, 'terminal emulator'],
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
  'opencode-desktop': ['ai', AppWindow, 'opencode desktop'],
  'prompt-ferry': ['ai', Workflow, 'prompt ferry gateway mcp'],
  'craft-anything': ['ai', Wand2], 'artcraft-launcher': ['design', Grid2X2],
  cadcraft: ['design', Frame], designcraft: ['design', BookOpen], figcraft: ['design', MousePointer2],
  fontcraft: ['design', Type], lightcraft: ['design', GalleryHorizontal],
  materialcraft: ['design', Blocks], photocraft: ['design', Image], texturecraft: ['design', Paintbrush],
  vectorcraft: ['design', PenTool], anicraft: ['media', Film], effectcraft: ['media', Layers],
  filmcraft: ['media', Video], soundcraft: ['media', AudioLines], deckcraft: ['office', Presentation],
  gridcraft: ['office', Table2], pdfcraft: ['office', FileText], wordcraft: ['office', BookOpen],
}

export function packageInfo(name: string) {
  const [category, icon, alias = ''] = Object.hasOwn(tools, name) ? tools[name]! : ['other' as const, Package]
  const suite = Object.hasOwn(tools, name) && name.includes('craft')
  const iconUrl = Object.hasOwn(icons, name) ? `/icons/${name}.png` : undefined
  return { category, icon, iconUrl, suite, keywords: `${name} ${alias} ${suite ? 'artcraft' : ''}`.toLowerCase() }
}
