import { useState } from 'react'
import type { FairUseCopy, PublicStatsCopy } from '@/lib/locales'
import type { Locale, PublicStats } from '@/lib/types'

/**
 * The anonymous request counters.
 *
 * The footer states what the numbers are: requests the server answered, not
 * people and not installations. Nothing here identifies a visitor, and the
 * counts are approximate, so the copy says so in the same breath.
 */
export function PublicStats({
  stats,
  copy,
  limits,
  locale,
}: {
  stats: PublicStats
  copy: PublicStatsCopy
  limits: FairUseCopy['limits']
  locale: Locale
}) {
  const [index, setIndex] = useState(29)
  const daily = stats.daily
  const selected = daily?.[index]
  const peak = Math.max(1, ...(daily ?? []).map(day => day.count))
  const { architectures } = stats
  const classified = architectures.amd64 + architectures.arm64 > 0
  const rules = Object.keys(stats.limited) as (keyof PublicStats['limited'])[]
  const limited = rules.reduce((sum, rule) => sum + stats.limited[rule], 0)
  const limitLabel = <>{copy.limited} <span className="text-foreground tabular-nums">{formatCount(locale, limited)}</span></>
  return (
    <footer className="public-stats">
      <h2 className="public-stats-heading">{copy.heading}</h2>
      <dl className="public-stats-list">
        <div className="public-stats-item">
          <dt>{copy.visits}</dt>
          <dd>{formatCount(locale, stats.visits)}</dd>
        </div>
        <div className="public-stats-item">
          <dt>{copy.downloads}</dt>
          <dd>{formatCount(locale, stats.downloads)}</dd>
        </div>
      </dl>
      {limited === 0 ? <span>{limitLabel}</span> : (
        <details>
          <summary className="cursor-pointer rounded-sm hover:text-foreground">{limitLabel}</summary>
          <dl className="mt-2 space-y-1">
            {rules.map(rule => (
              <div key={rule} className="flex justify-between gap-4">
                <dt>{limits[rule]}</dt>
                <dd className="text-foreground tabular-nums">{formatCount(locale, stats.limited[rule])}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
      {stats.downloads > 0 && (daily || classified) && (
        <div className={`grid w-full gap-6 py-3 sm:grid-cols-2 ${daily && classified ? 'lg:grid-cols-[2fr_1fr_1fr]' : ''}`}>
          {daily && selected && (
            <section className={`min-w-0 sm:col-span-2 ${classified ? 'lg:col-span-1' : ''}`}>
              <div className="flex flex-wrap justify-between gap-1">
                <h3 className="public-stats-heading">{copy.trend}</h3>
                <output className="tabular-nums">{selected.date} · {formatCount(locale, selected.count)}</output>
              </div>
              <div className="relative mt-3 flex h-24 items-end gap-0.5 rounded-sm border-b focus-within:ring-2 focus-within:ring-ring">
                {daily.map(({ date, count }, i) => (
                  <span key={date} className={`flex-1 rounded-t-sm bg-primary ${i === index ? '' : 'opacity-45'}`}
                    style={{ height: count ? `max(2px, ${100 * count / peak}%)` : 0 }} />
                ))}
                <input type="range" min={0} max={daily.length - 1} value={index} aria-label={copy.trend}
                  aria-valuetext={`${selected.date}: ${formatCount(locale, selected.count)}`}
                  className="absolute inset-0 h-full w-full cursor-crosshair opacity-0"
                  onChange={event => setIndex(event.currentTarget.valueAsNumber)}
                  onPointerMove={event => {
                    if (event.pointerType !== 'mouse') return
                    const box = event.currentTarget.getBoundingClientRect()
                    setIndex(Math.max(0, Math.min(daily.length - 1, Math.floor((event.clientX - box.left) * daily.length / box.width))))
                  }} />
              </div>
              <div className="mt-1 flex justify-between text-xs tabular-nums">
                <span>{daily[0]?.date.slice(5)}</span><span>{daily.at(-1)?.date.slice(5)}</span>
              </div>
            </section>
          )}
          {stats.top.length > 0 && (
            <section className="min-w-0">
              <h3 className="public-stats-heading">{copy.top}</h3>
              <ol className="mt-2 space-y-1">
                {stats.top.map(({ name, count }) => (
                  <li key={name} className="flex justify-between gap-3">
                    <span className="break-all font-mono text-sm">{name}</span>
                    <span className="text-foreground tabular-nums">{formatCount(locale, count)}</span>
                  </li>
                ))}
              </ol>
            </section>
          )}
          {classified && <section>
            <h3 className="public-stats-heading">{copy.arch}</h3>
            <dl className="mt-2 space-y-2">
              {(['amd64', 'arm64', 'unknown'] as const).map(arch => architectures[arch] > 0 && (
                <div key={arch}>
                  <div className="flex justify-between gap-3">
                    <dt>{arch === 'unknown' ? copy.unknown : arch}</dt>
                    <dd className="text-foreground tabular-nums">{formatCount(locale, architectures[arch])}</dd>
                  </div>
                  <div className="mt-1 h-1 rounded bg-muted">
                    <div className="h-full rounded bg-primary" style={{ width: `${100 * architectures[arch] / stats.downloads}%` }} />
                  </div>
                </div>
              ))}
            </dl>
          </section>}
        </div>
      )}
      <p className="public-stats-note">{copy.note}</p>
    </footer>
  )
}

/**
 * Formats a counter for the page locale.
 *
 * The same formatter runs on the server and in the browser, so the rendered
 * document and the hydrated page always carry the same digits.
 */
function formatCount(locale: Locale, value: number): string {
  return new Intl.NumberFormat(locale).format(value)
}
