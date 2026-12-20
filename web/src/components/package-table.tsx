import { useEffect, useMemo, useRef, useState } from 'react'
import { Button, Input, Select } from '@cloudiful/ui/controls'
import { CopyButton, EmptyState } from '@cloudiful/ui/feedback'
import {
  columnFilteringFeature, createFilteredRowModel, createPaginatedRowModel, createSortedRowModel,
  rowPaginationFeature, rowSortingFeature, sortFn_text, tableFeatures, useTable, type ColumnDef,
} from '@tanstack/react-table'
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { categories, packageInfo } from '@/lib/package-info'
import type { HomepageCopy } from '@/lib/locales'
import { exactReleaseDate, relativeReleaseLabel } from '@/lib/release-date'
import type { PackageSummary, UpdateStatus } from '@/lib/types'
import { ArrowDown, ArrowUp, ArrowUpDown, CircleCheck, CircleHelp, CircleX, Search } from 'lucide-react'

const features = tableFeatures({
  columnFilteringFeature, filteredRowModel: createFilteredRowModel(),
  rowSortingFeature, sortedRowModel: createSortedRowModel(),
  rowPaginationFeature, paginatedRowModel: createPaginatedRowModel(),
})

type Tool = PackageSummary & ReturnType<typeof packageInfo>
const byName = { id: 'name', desc: false }

/**
 * The published-package table, or the status shown when the catalog could not
 * be read.
 *
 * The table is a real table with a caption and header scopes, and it scrolls
 * inside its own container on a narrow screen instead of widening the page.
 * The caption names the table for assistive technology and stays out of the
 * visible text, where the section heading already labels it. The upstream
 * release instant is formatted from the canonical value, never from the
 * browser's locale or clock, so the server and the browser agree.
 */
export function PackageTable({
  packages,
  copy,
  now,
  updateStatus,
}: {
  packages: readonly PackageSummary[] | null
  copy: HomepageCopy
  now: string
  updateStatus?: UpdateStatus | null
}) {
  if (packages === null || packages.length === 0) {
    return (
      <p className="text-muted-foreground" role="status">
        {copy.catalog.unavailable}
      </p>
    )
  }

  return <Catalog packages={packages} copy={copy} now={now} updateStatus={updateStatus} />
}

function PackageIcon({ tool, enabled }: { tool: Tool; enabled: boolean }) {
  const [loaded, setLoaded] = useState(false)
  return (
    <span className="tool-icon" data-category={tool.category} aria-hidden="true">
      {!loaded && <tool.icon size={18} />}
      {enabled && tool.iconUrl && (
        <img src={tool.iconUrl} alt="" width={28} height={28} loading="lazy" decoding="async"
          referrerPolicy="no-referrer" className={loaded ? 'object-contain' : 'absolute invisible'}
          onLoad={() => setLoaded(true)} onError={() => setLoaded(false)} />
      )}
    </span>
  )
}

function Catalog({ packages, copy, now, updateStatus }: {
  packages: readonly PackageSummary[]; copy: HomepageCopy; now: string; updateStatus?: UpdateStatus | null
}) {
  const [interactive, setInteractive] = useState(false)
  useEffect(() => setInteractive(true), [])
  const search = useRef<HTMLInputElement>(null)
  const labels = copy.catalog
  const tools = useMemo(() => packages.map(pkg => ({ ...pkg, ...packageInfo(pkg.name) })), [packages])
  const columns = useMemo<ColumnDef<typeof features, Tool>[]>(() => [
      { accessorKey: 'name', header: labels.packageColumn, sortFn: sortFn_text,
        filterFn: ({ original: tool }, _, term: string) =>
          `${tool.keywords} ${labels.categories[tool.category]} ${tool.architectures.join(' ')}`
            .toLowerCase().includes(term.trim().toLowerCase()),
        cell: ({ row: { original: tool } }) => (
        <div className="tool-name">
          <PackageIcon key={tool.name} tool={tool} enabled={interactive} />
          <code>{tool.name}</code>
        </div>
      ) },
      { accessorKey: 'category', header: labels.category,
        filterFn: ({ original }, _, value: string) => value === 'artcraft' ? original.suite : original.category === value,
        sortFn: (a, b) => categories.indexOf(a.original.category) - categories.indexOf(b.original.category),
        cell: ({ row }) => labels.categories[row.original.category] },
      { accessorKey: 'version', header: labels.versionColumn },
      { accessorKey: 'architectures', header: labels.architectureColumn, cell: ({ row }) => row.original.architectures.join(', ') },
      { accessorKey: 'upstreamPublishedAt', header: labels.publishedAtColumn, sortFn: sortFn_text,
        sortUndefined: 'last', cell: ({ row }) => publishedAtCell(row.original, copy, now) },
      { id: 'status', header: () => <span className="sr-only">{labels.updateColumn}</span>, cell: ({ row }) => (
        <UpdateIcon name={row.original.name} status={updateStatus} now={now} copy={copy} />
      ) },
      { id: 'install', header: () => <span className="sr-only">{labels.install}</span>, cell: ({ row }) => (
        interactive && <div role="group" aria-label={`${labels.install}: ${row.original.name}`} title={`sudo apt install ${row.original.name}`}>
          <CopyButton value={`sudo apt install ${row.original.name}`} labels={{ idle: labels.install, copied: copy.commands.copied, failed: copy.commands.failed }} />
        </div>
      ) },
    ], [copy, interactive, labels, now, updateStatus])
  const table = useTable({
    features, data: tools, columns, autoResetPageIndex: false,
    initialState: { sorting: [byName] },
    getRowId: tool => tool.name,
  })
  const query = String(table.getColumn('name')?.getFilterValue() ?? '')
  const category = String(table.getColumn('category')?.getFilterValue() ?? '')
  const order = table.state.sorting[0] ?? byName
  const sort = `${order.id}:${order.desc ? 'desc' : 'asc'}`
  const sortBy = (value: string) => {
    const [id = 'name', direction] = value.split(':')
    const primary = { id, desc: direction === 'desc' }
    table.setSorting(id === 'name' ? [primary] : [primary, byName])
    table.setPageIndex(0)
  }
  const { pageIndex, pageSize } = table.state.pagination
  const pages = table.getPageCount()
  const total = table.getRowCount()
  const start = pageIndex * pageSize
  useEffect(() => {
    if (pageIndex > 0 && pageIndex >= pages) table.setPageIndex(Math.max(0, pages - 1))
  }, [pageIndex, pages, table])
  const rows = interactive ? table.getRowModel().rows : table.getPrePaginatedRowModel().rows
  const reset = () => {
    table.resetColumnFilters()
    table.resetSorting()
    table.setPageIndex(0)
    search.current?.focus()
  }
  const filter = (id: string, value: string) => {
    table.getColumn(id)?.setFilterValue(value)
    table.setPageIndex(0)
  }
  const goTo = (index: number) => {
    table.setPageIndex(index)
    document.getElementById('catalog')?.scrollIntoView()
  }
  return <>
    {interactive && <div className="catalog-tools" role="search" aria-label={labels.caption}>
      <label className="relative"><Search size={16} aria-hidden className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
        <Input ref={search} type="search" className="w-full" aria-label={labels.search} placeholder={labels.search} value={query}
          onChange={e => filter('name', e.target.value)} />
      </label>
      <Select aria-label={labels.category} value={category} onChange={e => filter('category', e.target.value)}>
        <option value="">{labels.all} ({tools.length})</option>
        {categories.map(key => {
          const count = tools.filter(tool => tool.category === key).length
          return count > 0 && <option key={key} value={key}>{labels.categories[key]} ({count})</option>
        })}
        {tools.some(tool => tool.suite) && <option value="artcraft">ArtCraft ({tools.filter(tool => tool.suite).length})</option>}
      </Select>
      <Select aria-label={labels.sort} value={sort} onChange={e => sortBy(e.target.value)}>
        <option value="name:asc">{labels.packageColumn} A–Z</option><option value="name:desc">{labels.packageColumn} Z–A</option>
        <option value="category:asc">{labels.category} ↑</option><option value="category:desc">{labels.category} ↓</option>
        <option value="upstreamPublishedAt:desc">{labels.newest}</option><option value="upstreamPublishedAt:asc">{labels.oldest}</option>
      </Select>
      <Button variant="ghost" onClick={reset} disabled={!query && !category && sort === 'name:asc'}>{labels.reset}</Button>
    </div>}
    {rows.length === 0 ? <EmptyState role="status">{labels.noResults}</EmptyState> :
      <Table className="catalog-table">
        <TableCaption className="sr-only">{labels.caption}</TableCaption>
        <TableHeader>{table.getHeaderGroups().map(group => <TableRow key={group.id}>
          {group.headers.map(header => {
            const id = header.column.id
            const active = order.id === id
            const sortable = interactive && ['name', 'category', 'upstreamPublishedAt'].includes(id)
            const desc = active ? !order.desc : id === 'upstreamPublishedAt'
            const Icon = !active ? ArrowUpDown : order.desc ? ArrowDown : ArrowUp
            return <TableHead scope="col" key={header.id} aria-sort={active ? order.desc ? 'descending' : 'ascending' : undefined}>
              {sortable ? <button className="flex cursor-pointer items-center gap-1" onClick={() => sortBy(`${id}:${desc ? 'desc' : 'asc'}`)}>
                <table.FlexRender header={header} /><Icon size={14} aria-hidden />
              </button> : <table.FlexRender header={header} />}
            </TableHead>
          })}
        </TableRow>)}</TableHeader>
        <TableBody>{rows.map(row => <TableRow key={row.id}>
          {row.getAllCells().map(cell => {
            const Cell = cell.column.id === 'name' ? TableHead : TableCell
            return <Cell key={cell.id} scope={Cell === TableHead ? 'row' : undefined} data-field={cell.column.id}><table.FlexRender cell={cell} /></Cell>
          })}
        </TableRow>)}</TableBody>
      </Table>}
    {interactive && <nav aria-label={labels.caption} className="catalog-pages">
      <span role="status" className="mr-auto tabular-nums">
        {pages > 1 && `${start + 1}–${start + rows.length} / `}{labels.total(total)}
      </span>
      <label>{labels.pagination.pageSize} <Select value={pageSize} onChange={e => { table.setPageSize(Number(e.target.value)); table.setPageIndex(0) }}>
        {[10, 20, 50].map(n => <option key={n}>{n}</option>)}
      </Select></label>
      {pages > 1 && <div className="flex items-center gap-1">
        <Button variant="ghost" disabled={!table.getCanPreviousPage()} onClick={() => goTo(pageIndex - 1)}>{labels.pagination.previous}</Button>
        {Array.from({ length: pages }, (_, i) => <Button key={i} variant="ghost" aria-label={labels.pagination.goToPage(i + 1)}
          aria-current={pageIndex === i ? 'page' : undefined} onClick={() => goTo(i)}>{i + 1}</Button>)}
        <Button variant="ghost" disabled={!table.getCanNextPage()} onClick={() => goTo(pageIndex + 1)}>{labels.pagination.next}</Button>
      </div>}
    </nav>}
  </>
}

function UpdateIcon({ name, status, now, copy }: { name: string; status?: UpdateStatus | null; now: string; copy: HomepageCopy }) {
  const labels = copy.catalog
  const entry = status?.packages[name]
  const stale = status ? Date.parse(now) - Date.parse(status.checked_at) > 86_400_000 : false
  const healthy = !!entry && entry.outcome !== 'deferred' && !stale && status?.outcome !== 'failure'
  const deferred = entry?.outcome === 'deferred'
  const description = !status ? labels.updateUnknown
    : status.outcome === 'failure' ? labels.updateFailed
    : !entry ? labels.updateUnknown
    : deferred ? `${labels.updateDeferred}: ${entry.stage ? labels.updateStages[entry.stage] : ''}`
    : stale ? labels.updateStale
    : entry.outcome === 'updated' ? labels.updateUpdated : labels.updateChecked
  const detail = status ? `${description} · ${labels.updateTime}: ${status.checked_at}` : description
  const Icon = healthy ? CircleCheck : deferred ? CircleX : CircleHelp
  const icon = <Icon aria-hidden="true" size={17} className={healthy ? 'text-green-600' : deferred ? 'text-red-600' : 'text-muted-foreground'} />
  const className = 'update-status-control'
  return status ? (
    <span className="update-status-wrap"><a className={className} href={status.run_url} aria-label={detail}>{icon}<span role="tooltip" className="update-status-tooltip">{detail}</span></a></span>
  ) : (
    <span className="update-status-wrap"><span className={className} role="img" tabIndex={0} aria-label={detail}>{icon}<span role="tooltip" className="update-status-tooltip">{detail}</span></span></span>
  )
}

/** The release date cell: relative age first, then the UTC day, or an em dash when unknown. */
function publishedAtCell(pkg: PackageSummary, copy: HomepageCopy, now: string) {
  const publishedAt = pkg.upstreamPublishedAt
  if (publishedAt === undefined) {
    return copy.catalog.publishedAtUnknown
  }
  const exact = exactReleaseDate(publishedAt)
  const relative = relativeReleaseLabel(publishedAt, now, copy.catalog)
  if (relative === null) {
    return <time dateTime={publishedAt}>{exact}</time>
  }
  return (
    <span className="release-date">
      <span>{relative}</span>
      <span aria-hidden="true"> · </span>
      <time dateTime={publishedAt}>{exact}</time>
    </span>
  )
}
