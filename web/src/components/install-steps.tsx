import * as React from 'react'
import { Select } from '@cloudiful/ui/controls'

import { CommandBlock } from '@/components/command-block'
import {
  authCommands,
  installCommands,
  keyCommand,
  sourcesCommand,
} from '@/lib/catalog'
import type { HomepageCopy } from '@/lib/locales'
import type { AppProps, PackageSummary } from '@/lib/types'

/**
 * The ordered installation steps.
 *
 * Each step is a title and its commands: the commands say what to run, so no
 * step repeats itself in an introductory paragraph. The command blocks are the
 * same in every locale apart from the request origin, so the two locales show
 * exactly the same commands.
 */
export function InstallSteps({
  origin,
  packages,
  copy,
  access,
}: {
  access: AppProps['access']
  origin: string
  packages: readonly PackageSummary[] | null
  copy: HomepageCopy
}) {
  const [selected, setSelected] = React.useState('')
  const [interactive, setInteractive] = React.useState(false)
  React.useEffect(() => setInteractive(true), [])
  const install = copy.steps.install
  const choices = packages ?? []
  const chosen = choices.filter(pkg => pkg.name === selected)
  if (access === 'unavailable') return <p role="status">{install.unavailable}</p>

  return (
    <ol className="steps">
      <li>
        <h3 className="font-medium">{copy.steps.key.title}</h3>
        {access === 'required' && <AuthDetails origin={origin} copy={copy} />}
        <CommandBlock command={keyCommand(origin, access === 'required')} labels={copy.commands} />
        <details className="more">
          <summary>{copy.steps.key.fingerprintSummary}</summary>
          <p>{copy.steps.key.fingerprintNote}</p>
          <CommandBlock
            command="gpg --show-keys /etc/apt/keyrings/apt-at-home.asc"
            labels={copy.commands}
          />
        </details>
      </li>
      <li>
        <h3 className="font-medium">{copy.steps.sources.title}</h3>
        <CommandBlock command={sourcesCommand(origin)} labels={copy.commands} />
      </li>
      <li>
        <h3 className="font-medium">{install.title}</h3>
        {interactive && choices.length > 0 && (
          <label className="install-choice">
            {copy.catalog.packageColumn}
            <Select value={selected} onChange={event => setSelected(event.target.value)}>
              <option value="">{install.updateOnly}</option>
              {choices.map(pkg => <option key={pkg.name} value={pkg.name}>
                {pkg.name}{pkg.architectures.length === 1 ? ` (${pkg.architectures[0]})` : ''}
              </option>)}
            </Select>
          </label>
        )}
        {installCommands(chosen, {
          amd64: copy.steps.install.amd64Intro,
          arm64: copy.steps.install.arm64Intro,
        }).map((block) => (
          <div key={block.command}>
            {block.label ? <p className="my-2">{block.label}</p> : null}
            <CommandBlock command={block.command} labels={copy.commands} />
          </div>
        ))}
      </li>
    </ol>
  )
}

/**
 * The collapsed device-credential guidance.
 *
 * The repository serves downloads anonymously while the credential gate stays
 * disabled. This block is collapsed by default and only documents the extra
 * steps that become necessary if the operator re-enables authentication; it
 * never carries a real token, only placeholders.
 */
function AuthDetails({ origin, copy }: { origin: string; copy: HomepageCopy }) {
  const [credential = '', machine = ''] = authCommands(origin)

  return (
    <details className="more" open>
      <summary>{copy.steps.auth.summary}</summary>
      <p>{copy.steps.auth.intro}</p>
      <CommandBlock command={credential} labels={copy.commands} />
      <p>{keywordProse(copy.steps.auth.fileLabel)}</p>
      <CommandBlock command={machine} labels={copy.commands} />
      <p>{copy.steps.auth.curlNote}</p>
    </details>
  )
}

/**
 * Renders prose that names the `machine` keyword as code.
 *
 * The keyword is marked in the copy, so both locales show it the same way
 * without either of them carrying markup.
 */
function keywordProse(text: string): React.ReactNode {
  return text.split('{machine}').flatMap((part, index) =>
    index === 0 ? [part] : [<code key={index}>machine</code>, part],
  )
}
