import {
  Activity, AppWindow, Boxes, Braces, CodeXml, Container, Database, FolderSearch,
  GitBranch, GitFork, GitPullRequest, LayoutPanelLeft, Package, PanelsTopLeft,
  Rocket, Search, Settings, SquareTerminal, Terminal, TextCursor, Workflow, Zap, type LucideIcon,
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
  opencode: ['ai', CodeXml], pi: ['ai', SquareTerminal],
  'opencode-desktop': ['ai', AppWindow, 'opencode desktop'],
  'prompt-ferry': ['ai', Workflow, 'prompt ferry gateway mcp'],
}

export function packageInfo(name: string) {
  const [category, icon, alias = ''] = Object.hasOwn(tools, name) ? tools[name]! : ['other' as const, Package]
  const iconUrl = Object.hasOwn(icons, name) ? `/icons/${name}.png` : undefined
  return { category, icon, iconUrl, keywords: `${name} ${alias}`.toLowerCase() }
}
