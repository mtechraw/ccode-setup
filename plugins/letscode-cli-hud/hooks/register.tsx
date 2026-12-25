// letscode-cli HUD by Mukesh Rawat: a live usage dashboard for sessions started by `letscode claude`, opened with /hud.
// It also connects model choice (router.ts), helpers (helpers.ts) and the published state (workspace.ts).
import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register, RenderChildren } from 'claude-code'

import type { CommandRun, FileActivity, Hud, HudTab, TurnRecord, Usage } from '../types'
import { connectHelpers, startHelpers } from './helpers'
import { mainModel, publish, startWorkspace } from './workspace'
import { connectRouter, noteCompleted, noteSubmitted, startRouter } from './router'

const AUTHOR = 'Mukesh Rawat'
const PANE = 'letscode-cli-hud'
const WIDTH_SHARE = 0.4 // the panel takes 40% of the window
const MAX_COMMANDS = 500
const CMD_WINDOW_ROWS = 12 // about 250px at a usual terminal line height
const MAX_TURNS = 40

const hud = atom({ plugin: 'letscode-cli-hud', key: 'hud' } as const, null)
const usage = atom({ plugin: 'letscode-cli-hud', key: 'usage' } as const, null)
const files = atom({ plugin: 'letscode-cli-hud', key: 'files' } as const, [])
const commands = atom({ plugin: 'letscode-cli-hud', key: 'commands' } as const, [])
const turnLog = atom({ plugin: 'letscode-cli-hud', key: 'turns' } as const, [])
const tab = atom({ plugin: 'letscode-cli-hud', key: 'tab' } as const, 'overview')
const cmdScroll = atom({ plugin: 'letscode-cli-hud', key: 'cmdScroll' } as const, 0)

// Dark dashboard palette: amber accent, white text, and one colour per token kind.
const C = {
  accent: '#e5a93e',
  text: '#ffffff',
  border: '#2a2a31',
  violet: '#6366f1',
  success: '#0dbc79',
  warning: '#e5a93e',
  error: '#dc2626',
  input: '#2472c8',
  output: '#0dbc79',
  cached: '#bc3fbc',
  cacheWrite: '#d670d6',
} as const

const TABS: [HudTab, string, string][] = [
  ['overview', '1', 'Overview'],
  ['metrics', '2', 'Metrics'],
  ['files', '3', 'Files'],
  ['commands', '4', 'Commands'],
  ['history', '5', 'History'],
]

const STATUS_ICON: Record<CommandRun['status'], [string, string]> = {
  running: ['◐', C.accent],
  done: ['✔', C.success],
  failed: ['✘', C.error],
}

const FILE_STATUS: Record<FileActivity['action'], Record<FileActivity['status'], [string, string]>> = {
  read: { running: ['◐ reading', C.input], done: ['✔ read', C.success], failed: ['✘ read failed', C.error] },
  write: { running: ['✎ writing', C.accent], done: ['✔ written', C.success], failed: ['✘ write failed', C.error] },
}

const RATE_LIMIT_LABELS: Record<string, string> = { five_hour: '5h limit', seven_day: '7d limit', spend_limit: 'Spend' }

const EMPTY: Hud = {
  model: '…',
  sessionId: '',
  cwd: '',
  startedAt: 0,
  contextTokens: null,
  contextWindow: 0,
  contextPercent: null,
  costUsd: null,
  rateLimits: [],
  inputTokens: 0,
  outputTokens: 0,
  cacheReadTokens: 0,
  cacheWriteTokens: 0,
  turns: 0,
  toolCalls: 0,
  lastTurnMs: null,
  isWorking: false,
}

export function compact(n: number | null): string {
  if (n === null) return '–'
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`
  return String(n)
}

export function levelColor(percent: number): string {
  if (percent < 50) return C.success
  if (percent < 80) return C.warning
  return C.error
}

export function meter(percent: number, width: number): string {
  const filled = Math.round((Math.min(100, Math.max(0, percent)) / 100) * width)
  return '█'.repeat(filled) + '░'.repeat(width - filled)
}

export function formatDuration(ms: number | null): string {
  if (ms === null) return '–'
  if (ms < 1000) return `${Math.round(ms)}ms`
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)}s`
  const minutes = Math.floor(ms / 60_000)
  return `${minutes}m ${String(Math.round((ms % 60_000) / 1000)).padStart(2, '0')}s`
}

export function clockTime(ms: number): string {
  if (!ms) return '–'
  const d = new Date(ms)
  return [d.getHours(), d.getMinutes(), d.getSeconds()].map(n => String(n).padStart(2, '0')).join(':')
}

/** Names used this session, most used first, ties alphabetical. */
export function byFrequency(counts: Record<string, number>): [string, number][] {
  return Object.entries(counts)
    .filter(([, n]) => n > 0)
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
}

/** Which file a tool call touches and how, or null for tools that touch no single file. */
export function fileTouch(tool: string, input: Record<string, unknown>): Pick<FileActivity, 'path' | 'action'> | null {
  const path = input.file_path ?? input.notebook_path
  if (typeof path !== 'string') return null
  if (tool === 'Read') return { path, action: 'read' }
  if (tool === 'Edit' || tool === 'Write' || tool === 'NotebookEdit') return { path, action: 'write' }
  return null
}

/** Moves the file to the top with its newest action and status. */
export function touchFile(list: FileActivity[], next: FileActivity): FileActivity[] {
  return [next, ...list.filter(f => f.path !== next.path)]
}

/** Collapses a command's whitespace so it reads on one wrapped run of lines. */
export function oneLine(text: string): string {
  return text.replace(/\s+/g, ' ').trim()
}

/** How a Bash call ended: failed on a deny, an error result or an interrupt; a note says why. */
export function commandOutcome(result: {
  deny?: string
  isError?: boolean
  text?: string
  result?: unknown
}): Pick<CommandRun, 'status' | 'note'> {
  if (typeof result.deny === 'string') return { status: 'failed', note: 'denied' }
  const record = (result.result ?? {}) as Record<string, unknown>
  if (result.isError === true) {
    const code = /exit code (\d+)/i.exec(result.text ?? '')?.[1]
    return { status: 'failed', note: code ? `exit ${code}` : 'error' }
  }
  if (record.interrupted === true) return { status: 'failed', note: 'interrupted' }
  if (typeof record.timedOutAfterMs === 'number') return { status: 'done', note: 'timed out → background' }
  if (typeof record.backgroundTaskId === 'string') return { status: 'done', note: 'background' }
  return { status: 'done', note: null }
}

export function relativeTo(cwd: string, path: string): string {
  return cwd && path.startsWith(`${cwd}/`) ? path.slice(cwd.length + 1) : path
}

/** A path as [folder, file name], the folder relative to cwd ('.' for cwd itself). */
export function splitPath(cwd: string, path: string): [string, string] {
  const rel = relativeTo(cwd, path)
  const cut = rel.lastIndexOf('/')
  return cut < 0 ? ['.', rel] : [rel.slice(0, cut) || '/', rel.slice(cut + 1)]
}

/** Counts start empty each session: the HUD shows only what this session used. */
async function resetUsage($: EngineInterface): Promise<void> {
  await update($, usage, (): Usage => ({ tools: {}, skills: {} }))
}

async function countUse($: EngineInterface, kind: 'tools' | 'skills', name: string): Promise<void> {
  await update($, usage, prev => {
    if (prev === null) return prev
    return { ...prev, [kind]: { ...prev[kind], [name]: (prev[kind][name] ?? 0) + 1 } }
  })
}

async function setFile($: EngineInterface, activity: FileActivity): Promise<void> {
  await update($, files, list => touchFile(list, activity))
}

async function setCommand($: EngineInterface, run: CommandRun): Promise<void> {
  await update($, commands, list => [run, ...list.filter(r => r.id !== run.id)].slice(0, MAX_COMMANDS))
}

async function refresh($: EngineInterface, change: (prev: Hud) => Partial<Hud>): Promise<void> {
  const [model, measured] = await Promise.all([$.session.model(), $.session.usage()])
  await update($, hud, current => {
    const base = current ?? EMPTY
    return {
      ...base,
      ...change(base),
      model: mainModel() ?? model,
      startedAt: measured.startedAt,
      contextTokens: measured.context.tokens ?? null,
      contextWindow: measured.context.window,
      contextPercent: measured.context.percent ?? null,
      costUsd: measured.cost?.usd ?? null,
      rateLimits: measured.rateLimits.map(r => ({ kind: r.kind, percentUsed: r.percentUsed })),
    }
  })
}

export const register: Register = on => {
  connectRouter(on)
  connectHelpers(on)

  // Only sessions started by `letscode claude` set this, so other Claude sessions never fill the
  // snapshot or open the panel.
  let isEnabled = false
  let turnToolCalls = 0

  on('session.start', async ($, e, next) => {
    // A `claude -p` that Claude runs inside the chat inherits LETSCODE_CLI_HUD, but it has nobody at the prompt.
    isEnabled = e.isInteractive && (await $.env.get('LETSCODE_CLI_HUD')) === '1'
    if (isEnabled) {
      await startWorkspace($).catch(() => undefined)
      await startRouter($).catch(() => undefined)
      await startHelpers($).catch(() => undefined)
      const [sessionId, cwd] = await Promise.all([$.session.id(), $.session.cwd()])
      await Promise.all([refresh($, () => ({ sessionId, cwd })), resetUsage($)]).catch(() => undefined)
      await $.command.register({ name: 'hud', description: 'Open or close the dashboard (metrics, files, commands, history)' }).catch(() => undefined)
    }
    return next(e)
  })

  on('command.run', { command: 'hud' }, async ($, e, next) => {
    if (!isEnabled) return next(e)
    if ((await $.ui.panes()).some(pane => pane.id === PANE)) {
      await $.ui.close({ id: PANE })
      return { text: 'Dashboard closed.' }
    }
    // Docked beside the chat. The dock takes its width only when it opens, so letscode-cli passes the chat pane's width in LETSCODE_CLI_COLS.
    const chatColumns = Number(await $.env.get('LETSCODE_CLI_COLS')) || 0
    const columns = chatColumns > 0 ? Math.round(chatColumns * WIDTH_SHARE) : undefined
    await $.ui.open({ id: PANE, title: 'letscode', ...(columns ? { columns } : {}) })
    return { text: 'Dashboard opened. Type /hud again to close it.' }
  })

  on('prompt.submit', async ($, e, next) => {
    if (!isEnabled) return next(e)
    turnToolCalls = 0
    const takeBack = noteSubmitted(e)
    await update($, hud, prev => prev && { ...prev, isWorking: true }).catch(() => undefined)
    const result = await next(e)
    if ('drop' in result) takeBack()
    return result
  })

  on('tool.call', async ($, e, next) => {
    if (!isEnabled) return next(e)
    const input = e as unknown as Record<string, unknown>
    const startedAt = await $.clock.now()
    const id = typeof input.tool_use_id === 'string' ? input.tool_use_id : `${e.tool}-${startedAt}`
    const touch = fileTouch(e.tool, input)
    const sensitive = e.tool === 'Bash' && /password|passwd|secret|token|api[_-]?key|authorization|bearer|credential|:\/\/[^/\s]+@|--user\b|(?:^|\s)-u\s/i.test(e.command + ' ' + (e.description ?? ''))
    const run: CommandRun | null = e.tool === 'Bash'
      ? { id, command: sensitive ? '[sensitive command hidden]' : oneLine(e.command), description: sensitive ? '' : oneLine(e.description ?? ''), status: 'running', note: null, startedAt, elapsedMs: null }
      : null
    await Promise.all([
      run ? setCommand($, run) : undefined,
      touch ? setFile($, { ...touch, status: 'running', at: startedAt }) : undefined,
    ]).catch(() => undefined)

    const result = await next(e)

    const status = 'deny' in result || result.isError === true ? 'failed' : 'done'
    const endedAt = await $.clock.now().catch(() => startedAt)
    turnToolCalls += 1
    const isSkill = e.tool === 'Skill' && typeof input.skill === 'string'
    await Promise.all([
      run ? setCommand($, { ...run, ...commandOutcome(result), elapsedMs: endedAt - startedAt }) : undefined,
      touch ? setFile($, { ...touch, status, at: endedAt }) : undefined,
      update($, hud, prev => prev && { ...prev, toolCalls: prev.toolCalls + 1 }),
      countUse($, isSkill ? 'skills' : 'tools', isSkill ? String(input.skill) : e.tool),
    ]).catch(() => undefined)
    return result
  })

  on('turn.complete', async ($, e, next) => {
    const result = await next(e)
    if (!isEnabled) return result
    noteCompleted(e)
    await publish($)
    const u = e.usage
    const isMain = e.agentId === undefined
    await refresh($, prev => ({
      inputTokens: prev.inputTokens + (u?.input_tokens ?? 0),
      outputTokens: prev.outputTokens + (u?.output_tokens ?? 0),
      cacheReadTokens: prev.cacheReadTokens + (u?.cache_read_input_tokens ?? 0),
      cacheWriteTokens: prev.cacheWriteTokens + (u?.cache_creation_input_tokens ?? 0),
      ...(isMain ? { turns: prev.turns + 1, lastTurnMs: e.durationMs, isWorking: false } : {}),
    })).catch(() => undefined)
    if (isMain) {
      const record: TurnRecord = {
        at: await $.clock.now(),
        durationMs: e.durationMs,
        toolCalls: turnToolCalls,
        outputTokens: u?.output_tokens ?? 0,
        reason: e.reason,
      }
      await update($, turnLog, list => [record, ...list].slice(0, MAX_TURNS)).catch(() => undefined)
    }
    return result
  })

  on('session.measure', async ($, e, next) => {
    const result = await next(e)
    if (isEnabled) await refresh($, () => ({})).catch(() => undefined)
    return result
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    // Always read, even before session.start has run: the reads are what redraw the panel once the
    // data lands.
    const [snap, used, touched, ran, history, active, cmdOffset] = await Promise.all([
      read($, hud), read($, usage), read($, files), read($, commands), read($, turnLog), read($, tab), read($, cmdScroll),
    ])
    const { Box, Text, Button } = $.ui.resolve(e)
    if (snap === null) return <Text color={C.text}>loading…</Text>

    const width = Math.max(20, e.props.bodyColumns)
    const percent = snap.contextPercent ?? 0
    const cachedTokens = snap.cacheReadTokens + snap.cacheWriteTokens
    const writes = touched.filter(f => f.action === 'write').length

    const rule = (key: string) => <Text key={key} color={C.border}>{'─'.repeat(width)}</Text>
    const heading = (key: string, icon: string, title: string, color: string = C.text, aside?: string, asideColor?: string) => (
      <Box key={key} justifyContent="space-between" width={width}>
        <Text color={color} bold>{`${icon} ${title}`}</Text>
        {aside === undefined ? null : <Text color={asideColor ?? C.text}>{aside}</Text>}
      </Box>
    )
    const row = (key: string, label: string, labelColor: string, value: string, valueColor: string = C.text) => (
      <Box key={key} justifyContent="space-between" width={width}>
        <Box flexShrink={1}>
          <Text color={labelColor} wrap="truncate">{label}</Text>
        </Box>
        <Box flexShrink={0} marginLeft={1}>
          <Text color={valueColor} bold>{value}</Text>
        </Box>
      </Box>
    )
    const bar = (key: string, share: number, color: string, barWidth = width) => {
      const filled = Math.round((Math.min(100, Math.max(0, share)) / 100) * barWidth)
      return (
        <Text key={key}>
          <Text color={color}>{'━'.repeat(filled)}</Text>
          <Text color={C.border}>{'━'.repeat(barWidth - filled)}</Text>
        </Text>
      )
    }
    const card = (key: string, children: RenderChildren[]) => (
      <Box key={key} flexDirection="column" borderStyle="round" borderColor={C.border} paddingX={1} width={width}>
        {children}
      </Box>
    )
    const tokenShare = (n: number) => (snap.contextWindow ? (n / snap.contextWindow) * 100 : 0)
    const inner = width - 4 // inside a card's border and padding

    const header = (
      <Box key="header" flexDirection="column" width={width}>
        <Box justifyContent="space-between" width={width}>
          <Text color={C.accent} bold>◆ letscode</Text>
          {snap.isWorking ? <Text color={C.accent}>● working…</Text> : <Text color={C.success}>● idle</Text>}
        </Box>
        <Text color={C.text} wrap="truncate">{snap.model}</Text>
      </Box>
    )

    const tabs = (
      <Box key="tabs" columnGap={2} flexWrap="wrap" width={width}>
        {TABS.map(([id, hotkey, name]) => {
          const badge = id === 'files' ? touched.length : id === 'commands' ? ran.length : 0
          const label = badge > 0 ? `${name} ${badge}` : name
          return (
            <Button key={`tab:${id}`} label={label} hotkey={hotkey} plain dimColor={active !== id}
              onPress={() => update($, tab, () => id)} />
          )
        })}
      </Box>
    )

    const contextBlock = [
      heading('ctx-h', '◔', 'Context Window', C.text, snap.contextPercent === null ? '–' : `${percent.toFixed(1)}%`, levelColor(percent)),
      bar('ctx-bar', percent, levelColor(percent)),
      row('ctx-used', 'Used', C.text, `${compact(snap.contextTokens)} / ${compact(snap.contextWindow)}`, C.text),
    ]

    // Small stat tiles, two to a row.
    const tile = (key: string, value: string, label: string, color: string) => (
      <Box key={key} flexDirection="column" borderStyle="round" borderColor={C.border} paddingX={1} width={Math.floor((width - 1) / 2)}>
        <Text color={color} bold>{value}</Text>
        <Text color={C.text}>{label}</Text>
      </Box>
    )

    const metrics = [
      card('m-tokens', [
        heading('t-h', '▤', 'Token Usage'),
        row('t-in', 'Input', C.text, compact(snap.inputTokens)),
        bar('t-in-bar', tokenShare(snap.inputTokens), C.input, inner),
        row('t-out', 'Output', C.text, compact(snap.outputTokens)),
        bar('t-out-bar', tokenShare(snap.outputTokens), C.output, inner),
        row('t-cache', 'Cached', C.text, compact(cachedTokens)),
        bar('t-cache-bar', tokenShare(cachedTokens), C.cached, inner),
        row('t-cache-split', '  read · write', C.text, `${compact(snap.cacheReadTokens)} · ${compact(snap.cacheWriteTokens)}`, C.text),
      ]),
      card('m-context', [
        heading('c-h', '◔', 'Context Window', C.text, snap.contextPercent === null ? '–' : `${percent.toFixed(1)}%`, levelColor(percent)),
        bar('c-bar', percent, levelColor(percent), inner),
        row('c-used', 'Used', C.text, `${compact(snap.contextTokens)} / ${compact(snap.contextWindow)}`),
      ]),
      card('m-cost', [
        heading('$-h', '$', 'Cost', C.text, snap.costUsd === null ? '–' : `$${snap.costUsd.toFixed(4)}`, C.accent),
        ...snap.rateLimits.map(r => row(`rl-${r.kind}`, RATE_LIMIT_LABELS[r.kind] ?? r.kind, C.text, `${r.percentUsed}%`, levelColor(r.percentUsed))),
      ]),
      <Box key="m-stats-1" columnGap={1} width={width}>
        {tile('s-files', String(writes), 'File changes', C.accent)}
        {tile('s-tools', String(snap.toolCalls), 'Tool calls', C.violet)}
      </Box>,
      <Box key="m-stats-2" columnGap={1} width={width}>
        {tile('s-turns', String(snap.turns), 'Turns', C.input)}
        {tile('s-last', formatDuration(snap.lastTurnMs), 'Last turn', C.output)}
      </Box>,
    ]

    // Only what this session used, most used first; an empty list says so under its heading.
    const ranked = (kind: string, counts: Record<string, number>, color: string, empty: string) => {
      const used = byFrequency(counts)
      return used.length === 0
        ? [<Text key={`${kind}:none`} color={C.text}>{empty}</Text>]
        : used.map(([name, n]) => row(`${kind}:${name}`, name, C.text, String(n), color))
    }
    const usageBlock = used === null ? [] : [
      heading('sk-h', '★', 'Skills', C.cached, 'this session · most used first'),
      ...ranked('skill', used.skills, C.cached, 'No skills used yet'),
      rule('sk-rule'),
      heading('tl-h', '⚒', 'Tools', C.input, 'this session · most used first'),
      ...ranked('tool', used.tools, C.input, 'No tools used yet'),
    ]

    const fileRows = (limit: number) => [
      heading('f-h', '✎', 'Files', C.accent, touched.length ? `${touched.length} this session · newest first` : undefined),
      touched.length === 0 ? <Text key="f-none" color={C.text}>No file changes yet</Text> : null,
      ...touched.slice(0, limit).map(f => {
        const [label, color] = FILE_STATUS[f.action][f.status]
        const [folder, name] = splitPath(snap.cwd, f.path)
        // The file name and its status always show; only the folder line is trimmed, from the left.
        return (
          <Box key={`file:${f.path}`} flexDirection="column" width={width}>
            {row(`fr:${f.path}`, name, f.status === 'running' ? color : C.text, label, color)}
            <Box width={width}>
              <Box flexShrink={0}>
                <Text color={C.text}>{`  ${clockTime(f.at)}  `}</Text>
              </Box>
              <Box flexShrink={1}>
                <Text color={C.text} wrap="truncate-start">{folder}</Text>
              </Box>
            </Box>
          </Box>
        )
      }),
    ]

    const failedCount = ran.filter(r => r.status === 'failed').length
    // Commands live in one fixed-height box (about 250px) that scrolls on its own, a command at a time:
    // [ shows newer, ] shows older. Long commands wrap inside the box.
    const offset = Math.min(cmdOffset, Math.max(0, ran.length - 1))
    const commandEntry = (r: CommandRun) => {
      const [icon, color] = STATUS_ICON[r.status]
      const outcome = r.status === 'running' ? 'running' : r.status === 'failed' ? `failed${r.note ? ` · ${r.note}` : ''}` : `ok${r.note ? ` · ${r.note}` : ''}`
      return (
        <Box key={`cmd:${r.id}`} flexDirection="column" width={inner} flexShrink={0} marginBottom={1}>
          <Box width={inner}>
            <Box flexShrink={0}>
              <Text color={color}>{`${icon} `}</Text>
            </Box>
            <Box flexShrink={1}>
              <Text color={r.status === 'failed' ? C.error : C.text} bold>{r.command}</Text>
            </Box>
          </Box>
          <Box justifyContent="space-between" width={inner} paddingLeft={2}>
            <Box flexShrink={1}>
              <Text color={C.text} wrap="truncate">{`${clockTime(r.startedAt)}  ${r.description}`}</Text>
            </Box>
            <Box flexShrink={0} marginLeft={1}>
              <Text color={color}>{r.status === 'running' ? outcome : `${outcome} · ${formatDuration(r.elapsedMs)}`}</Text>
            </Box>
          </Box>
        </Box>
      )
    }
    const scrollTo = (next: number) => update($, cmdScroll, () => Math.max(0, Math.min(next, ran.length - 1)))
    const commandRows = [
      heading('cmd-h', '$', 'Commands', C.violet,
        ran.length ? `✔ ${ran.length - failedCount - ran.filter(r => r.status === 'running').length}  ✘ ${failedCount} · newest first` : undefined),
      <Box key="cmd-window" flexDirection="column" height={CMD_WINDOW_ROWS} overflow="hidden" width={width}
        borderStyle="round" borderColor={C.border} paddingX={1}>
        {ran.length === 0
          ? <Text color={C.text}>No commands run yet</Text>
          : ran.slice(offset).map(commandEntry)}
      </Box>,
      ran.length > 1
        ? (
          <Box key="cmd-scroll" justifyContent="space-between" width={width}>
            <Box columnGap={2}>
              <Button key="cmd-newer" label="▲ newer" hotkey="[" plain dimColor={offset === 0} onPress={() => scrollTo(offset - 1)} />
              <Button key="cmd-older" label="▼ older" hotkey="]" plain dimColor={offset >= ran.length - 1} onPress={() => scrollTo(offset + 1)} />
            </Box>
            <Text color={C.text}>{`from #${offset + 1} of ${ran.length}`}</Text>
          </Box>
        )
        : null,
    ]

    const historyRows = [
      card('h-session', [
        heading('hs-h', '●', 'Active Session', C.success, snap.sessionId.slice(0, 8), C.text),
        <Text key="hs-cwd" color={C.text} wrap="truncate">{snap.cwd}</Text>,
        row('hs-start', `started ${clockTime(snap.startedAt)}`, C.text, snap.costUsd === null ? '–' : `$${snap.costUsd.toFixed(4)}`, C.accent),
      ]),
      heading('ht-h', '↺', 'Turns', C.text, history.length ? 'newest first' : undefined),
      history.length === 0 ? <Text key="ht-none" color={C.text}>No finished turns yet</Text> : null,
      ...history.map((t, i) => row(
        `turn:${t.at}`,
        `#${snap.turns - i}  ${clockTime(t.at)}  ${t.toolCalls} tools  ${compact(t.outputTokens)} out${t.reason === 'answer' ? '' : `  (${t.reason})`}`,
        t.reason === 'answer' ? C.text : C.error,
        formatDuration(t.durationMs),
        C.text,
      )),
    ]

    const body = {
      overview: [
        ...contextBlock,
        row('o-tokens', `in ${compact(snap.inputTokens)} · out ${compact(snap.outputTokens)} · cached ${compact(cachedTokens)}`, C.text,
          snap.costUsd === null ? '–' : `$${snap.costUsd.toFixed(2)}`, C.accent),
        ...snap.rateLimits.map(r => row(`o-rl-${r.kind}`, RATE_LIMIT_LABELS[r.kind] ?? r.kind, C.text, `${r.percentUsed}%`, levelColor(r.percentUsed))),
        rule('o-r1'),
        ...usageBlock,
        rule('o-r2'),
        ...fileRows(Number.MAX_SAFE_INTEGER),
        rule('o-r3'),
        ...commandRows,
      ],
      metrics,
      files: fileRows(Number.MAX_SAFE_INTEGER),
      commands: commandRows,
      history: historyRows,
    }[active]

    return (
      <Box flexDirection="column" width={width}>
        {header}
        {tabs}
        {rule('top-rule')}
        {body}
        {rule('foot-rule')}
        <Text color={C.text}>{`letscode HUD · by ${AUTHOR}`}</Text>
      </Box>
    )
  })
}
