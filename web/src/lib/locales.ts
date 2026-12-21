/**
 * The bilingual prose the page renders.
 *
 * The command blocks are not repeated here: they are derived from the
 * published catalog and the request origin, so the two locales show exactly
 * the same commands. The package roster is not written here either: it comes
 * from the published catalog.
 */
import type { Locale } from './types'
import type { Category } from './package-info'

/** Prose for the published-package section. */
export interface CatalogCopy {
  readonly categories: Record<Category, string>
  readonly all: string
  readonly search: string
  readonly category: string
  readonly sort: string
  readonly newest: string
  readonly oldest: string
  readonly reset: string
  readonly noResults: string
  readonly install: string
  readonly total: (count: number) => string
  readonly pagination: { previous: string; next: string; pageSize: string; goToPage: (page: number) => string }
  readonly heading: string
  readonly caption: string
  readonly packageColumn: string
  readonly versionColumn: string
  readonly architectureColumn: string
  readonly publishedAtColumn: string
  readonly publishedAtUnknown: string
  readonly publishedToday: string
  readonly publishedYesterday: string
  readonly publishedDaysAgo: string
  readonly unavailable: string
  readonly updateColumn: string
  readonly updateChecked: string
  readonly updateUpdated: string
  readonly updateDeferred: string
  readonly updateUnknown: string
  readonly updateFailed: string
  readonly updateStale: string
  readonly updateTime: string
  readonly updateStages: Record<'candidate' | 'discovery' | 'downgrade' | 'immutable', string>
}

/** One in-page section shortcut. */
export interface NavSectionCopy {
  readonly href: string
  readonly label: string
}

/** Prose for the section navigation. */
export interface NavCopy {
  readonly label: string
  readonly sections: readonly NavSectionCopy[]
}

/** Prose for the fair-use section; the numbers come from REQUEST_LIMITS. */
export interface FairUseCopy {
  readonly heading: string
  readonly summary: string
  readonly limits: {
    readonly home: string
    readonly index: string
    readonly downloads: string
    readonly perFile: string
  }
  readonly unit: string
  readonly retry: string
}

/** Prose for the signing-key step; the command block is shared. */
export interface KeyStepCopy {
  readonly title: string
  readonly fingerprintSummary: string
  readonly fingerprintNote: string
}

/** Prose for the sources step. */
export interface SourcesStepCopy {
  readonly title: string
}

/** Prose for the update-and-install step. */
export interface InstallStepCopy {
  readonly title: string
  readonly updateOnly: string
  readonly unavailable: string
  readonly amd64Intro: string
  readonly arm64Intro: string
}

/** Labels for a command block's copy control. */
export interface CommandCopy {
  readonly copy: string
  readonly copied: string
  readonly failed: string
}

/** Prose for the collapsed device-credential details. */
export interface AuthDetailsCopy {
  readonly summary: string
  readonly intro: string
  readonly fileLabel: string
  readonly curlNote: string
}

export interface InstallStepsCopy {
  readonly key: KeyStepCopy
  readonly sources: SourcesStepCopy
  readonly install: InstallStepCopy
  readonly auth: AuthDetailsCopy
}

/** Prose for the anonymous public request counters. */
export interface PublicStatsCopy {
  readonly limited: string
  readonly heading: string
  readonly visits: string
  readonly downloads: string
  readonly note: string
  readonly trend: string
  readonly top: string
  readonly arch: string
  readonly unknown: string
}

/** The prose contract every locale satisfies. */
export interface HomepageCopy {
  readonly documentTitle: string
  readonly pageTitle: string
  readonly languageLabel: string
  readonly languageEnglish: string
  readonly languageChinese: string
  readonly themeLabel: string
  readonly themeToLight: string
  readonly themeToDark: string
  readonly githubLabel: string
  readonly githubStarsAlt: string
  readonly nav: NavCopy
  readonly catalog: CatalogCopy
  readonly stepsHeading: string
  readonly steps: InstallStepsCopy
  readonly commands: CommandCopy
  readonly fairUse: FairUseCopy
  readonly publicStats: PublicStatsCopy
}

/**
 * The request budgets the fair-use section states, in requests per minute.
 *
 * The numbers live in one place so the bilingual copy cannot drift from the
 * deployed limits; the deployment test binds them to the Worker's own
 * rate-limit bindings.
 */
export const REQUEST_LIMITS = {
  home: 120,
  index: 120,
  downloads: 60,
  perFile: 6,
} as const

const en: HomepageCopy = {
  documentTitle: 'apt-at-home',
  pageTitle: 'APT repository',
  languageLabel: 'Language',
  languageEnglish: 'English',
  languageChinese: '中文',
  themeLabel: 'Toggle theme',
  themeToLight: 'Switch to the light theme',
  themeToDark: 'Switch to the dark theme',
  githubLabel: 'apt-at-home on GitHub',
  githubStarsAlt: 'GitHub stars',
  nav: {
    label: 'Sections',
    sections: [
      { href: '#catalog', label: 'Packages' },
      { href: '#steps', label: 'Install' },
      { href: '#usage', label: 'Usage limits' },
    ],
  },
  catalog: {
    heading: 'Published packages',
    caption: 'Published packages',
    categories: { terminal: 'Terminal', development: 'Development', automation: 'Git & DevOps', ai: 'AI tools', design: 'Design', media: 'Audio & video', office: 'Office', other: 'Other' },
    all: 'All categories', category: 'Category', search: 'Find package or command',
    sort: 'Sort by', newest: 'Latest release', oldest: 'Oldest release', reset: 'Reset', noResults: 'No matching packages',
    install: 'Copy install command', total: n => `${n} ${n === 1 ? 'package' : 'packages'}`,
    pagination: { previous: 'Previous', next: 'Next', pageSize: 'Per page', goToPage: n => `Page ${n}` },
    packageColumn: 'Package',
    versionColumn: 'Upstream version',
    architectureColumn: 'Architecture',
    publishedAtColumn: 'Upstream release',
    publishedAtUnknown: '—',
    publishedToday: 'Today',
    publishedYesterday: 'Yesterday',
    publishedDaysAgo: '{days} days ago',
    unavailable: 'The published package list is unavailable right now.',
    updateColumn: 'Update health',
    updateChecked: 'Checked',
    updateUpdated: 'Updated and published',
    updateDeferred: 'Update deferred',
    updateUnknown: 'Update status unknown',
    updateFailed: 'Update run failed; package status unknown',
    updateStale: 'Update status is stale',
    updateTime: 'Checked at',
    updateStages: { candidate: 'Candidate', discovery: 'Discovery', downgrade: 'Downgrade', immutable: 'Immutable version' },
  },
  stepsHeading: 'Installation steps',
  steps: {
    key: {
      title: 'Install the signing key',
      fingerprintSummary: 'Verify the key fingerprint (optional)',
      fingerprintNote:
        'The download above trusts this server for the key. Compare the full primary fingerprint with a value you received through a separate, independently trusted channel; never trust a fingerprint printed by this page or the gateway.',
    },
    sources: {
      title: 'Add the repository',
    },
    install: {
      title: 'Update the index and optionally install a package',
      updateOnly: 'Update index only',
      unavailable: 'Repository access is unavailable. Contact the administrator.',
      amd64Intro: 'Only on amd64:',
      arm64Intro: 'Only on arm64:',
    },
    auth: {
      summary: 'Configure device credentials first',
      intro:
        'Replace DEVICE and TOKEN in the file with the credentials supplied by the administrator.',
      fileLabel: 'File contents ({machine} uses the full source address):',
      curlNote:
        'In the command below, replace DEVICE with the device name. Enter the token at the password prompt.',
    },
  },
  commands: {
    copy: 'Copy',
    copied: 'Copied',
    failed: 'Copy failed',
  },
  fairUse: {
    heading: 'Fair use',
    summary:
      'Requests are budgeted per shared public IP per minute, so a shared network, office, or proxy draws on the same budget.',
    limits: {
      home: 'Homepage requests',
      index: 'Index and metadata requests',
      downloads: 'All package file requests',
      perFile: 'One exact package file',
    },
    unit: 'requests/min',
    retry: 'If you are temporarily limited, wait about a minute and try again.',
  },
  publicStats: {
    heading: 'Last 30 days',
    limited: 'Rate limited (429)',
    visits: 'Visits',
    downloads: 'Download requests',
    trend: 'Daily downloads · UTC',
    top: 'Most downloaded',
    arch: 'By architecture',
    unknown: 'Unclassified',
    note: 'Approximate request counts, not unique visitors or completed installs.',
  },
}

const zh: HomepageCopy = {
  documentTitle: 'apt-at-home',
  pageTitle: 'APT 软件源',
  languageLabel: '语言',
  languageEnglish: 'English',
  languageChinese: '中文',
  themeLabel: '切换主题',
  themeToLight: '切换到浅色主题',
  themeToDark: '切换到深色主题',
  githubLabel: 'apt-at-home 的 GitHub 仓库',
  githubStarsAlt: 'GitHub 星标数',
  nav: {
    label: '页面导航',
    sections: [
      { href: '#catalog', label: '软件包' },
      { href: '#steps', label: '安装' },
      { href: '#usage', label: '使用限制' },
    ],
  },
  catalog: {
    heading: '已发布的软件包',
    caption: '已发布的软件包',
    categories: { terminal: '终端工具', development: '开发工具', automation: 'Git 与运维', ai: 'AI 工具', design: '图形设计', media: '影音制作', office: '办公文档', other: '其他' },
    all: '全部分类', category: '分类', search: '搜索软件包或命令',
    sort: '排序方式', newest: '最近发布', oldest: '最早发布', reset: '重置', noResults: '没有匹配的软件包',
    install: '复制安装命令', total: n => `共 ${n} 个软件包`,
    pagination: { previous: '上一页', next: '下一页', pageSize: '每页', goToPage: n => `第 ${n} 页` },
    packageColumn: '软件包',
    versionColumn: '上游版本',
    architectureColumn: '架构',
    publishedAtColumn: '上游发布',
    publishedAtUnknown: '—',
    publishedToday: '今天',
    publishedYesterday: '昨天',
    publishedDaysAgo: '{days} 天前',
    unavailable: '当前无法获取已发布的软件包列表。',
    updateColumn: '更新状态',
    updateChecked: '已检查',
    updateUpdated: '已更新并发布',
    updateDeferred: '更新已延期',
    updateUnknown: '更新状态未知',
    updateFailed: '更新任务失败；软件包状态未知',
    updateStale: '更新状态已过期',
    updateTime: '检查时间',
    updateStages: { candidate: '候选版本', discovery: '发现', downgrade: '降级', immutable: '不可变版本' },
  },
  stepsHeading: '安装步骤',
  steps: {
    key: {
      title: '安装签名公钥',
      fingerprintSummary: '校验公钥指纹（可选）',
      fingerprintNote:
        '上面的下载会为获取公钥而信任本服务器。请用单独、独立可信渠道获得的完整主密钥指纹逐字比对，不要信任本页或网关给出的指纹。',
    },
    sources: {
      title: '添加软件源',
    },
    install: {
      title: '更新索引，按需安装',
      updateOnly: '仅更新索引',
      unavailable: '软件源暂时不可用，请联系管理员。',
      amd64Intro: '仅 amd64：',
      arm64Intro: '仅 arm64：',
    },
    auth: {
      summary: '先配置设备凭据',
      intro:
        '在文件中将 DEVICE 和 TOKEN 替换为管理员提供的设备名和令牌。',
      fileLabel: '文件内容（{machine} 使用完整来源地址）：',
      curlNote:
        '在下方下载命令中替换 DEVICE，提示输入密码时再输入令牌。',
    },
  },
  commands: {
    copy: '复制',
    copied: '已复制',
    failed: '复制失败',
  },
  fairUse: {
    heading: '合理使用',
    summary:
      '请求按共享公网 IP 每分钟计量，共享网络、办公室或代理使用同一配额。',
    limits: {
      home: '首页请求',
      index: '索引与元数据请求',
      downloads: '所有软件包文件请求',
      perFile: '同一个软件包文件',
    },
    unit: '次请求/分钟',
    retry: '如果暂时受限，请等待约 1 分钟后重试。',
  },
  publicStats: {
    heading: '最近 30 天',
    limited: '限流次数（429）',
    visits: '访问次数',
    downloads: '下载请求数',
    trend: '每日下载 · UTC',
    top: '下载排行',
    arch: '架构分布',
    unknown: '未分类',
    note: '近似请求次数，不是独立访客数，也不是已完成的安装数。',
  },
}

const COPY: Record<Locale, HomepageCopy> = { en, zh }

/** The prose for one locale. */
export function copyFor(locale: Locale): HomepageCopy {
  return COPY[locale]
}
