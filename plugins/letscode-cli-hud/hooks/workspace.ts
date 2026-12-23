// What the model list beside the chat shows: kept here, and published as a JSON file for extras/letscode-cli-models to draw.
import type { EngineInterface, Timer } from 'claude-code'

import { tierOf } from './route'
import type { Tier } from './route'

export type WorkspaceState = {
  version: 1
  updatedAt: number
  cwd?: string
  loadedUntil?: number
  context?: { tokens?: number | null; window: number }
  limits?: { kind: string; percentUsed: number; resetsAt?: string | null }[]
  fiveHour: { percentUsed: number; resetsAt: string | null } | null
  route: { mode: 'auto' | 'forced'; reason: string; effort?: string }
  main: { model: string; isWorking: boolean } | null
  agents: { id: string; model: string; label: string; isWorking: boolean; endedAt: number | null; status: string; startedAt: number; activity: number; tokens?: number; effort?: string | number }[]
  /** By model id: input, output and cache writes. Cache reads are left out: they repeat the same chat on every step. */
  tokens: Record<string, number>
}

type Usage = { model: string; input_tokens: number; output_tokens: number; cache_creation_input_tokens: number }

const REFRESH_MS = 2_000
/** A finished subagent leaves the file after this; the list hides it sooner. */
const KEEP_ENDED_MS = 60_000
const ACTIVE = new Set(['pending', 'running', 'waiting'])

export const EMPTY: WorkspaceState = {
  version: 1, updatedAt: 0, fiveHour: null, route: { mode: 'auto', reason: 'no question yet' }, main: null, agents: [], tokens: {},
}

export function addUsage(state: WorkspaceState, usage: Usage): WorkspaceState {
  const added = usage.input_tokens + usage.output_tokens + usage.cache_creation_input_tokens
  return { ...state, tokens: { ...state.tokens, [usage.model]: (state.tokens[usage.model] ?? 0) + added } }
}

/** The run ID comes from the launcher and names a file, so anything but its exact format is refused. */
export function statePath(home: string, runId: string): string | null {
  return /^letscode-cli-[0-9]+-[0-9]+$/.test(runId) ? `${home}/.local/state/letscode-cli/${runId}.json` : null
}

let path: string | null = null
let state = EMPTY
let timer: Timer | null = null
let writing: Promise<void> | null = null
let isStale = false
const endedAt = new Map<string, number>()
/** The full id each tier last answered with, to show in place of the alias. */
const fullNames = new Map<Tier, string>()

export function noteCache(until: number): void {
  state = { ...state, loadedUntil: until / 1000 }
}

export function noteRoute(mode: 'auto' | 'forced', reason: string, effort?: string): void {
  state = { ...state, route: { mode, reason, effort } }
}

/** A null model keeps the last one shown. */
export function noteMain(model: string | null, isWorking: boolean): void {
  const tier = model === null ? null : tierOf(model)
  const shown = tier !== null && model === tier ? (fullNames.get(tier) ?? model) : (model ?? state.main?.model)
  state = { ...state, main: shown === undefined ? null : { model: shown, isWorking } }
}

export function noteUsage(usage: Usage): void {
  const tier = tierOf(usage.model)
  if (tier !== null) fullNames.set(tier, usage.model)
  state = addUsage(state, usage)
}

/** The model working on the main chat, or the last one that did. */
export function mainModel(): string | null {
  return state.main?.model ?? null
}

async function refresh($: EngineInterface): Promise<void> {
  const [now, listed, usage] = await Promise.all([$.clock.now(), $.agent.list(), $.session.usage()])
  for (const a of listed) {
    if (ACTIVE.has(a.status)) endedAt.delete(a.id) // a message can wake one that had finished
    else if (!endedAt.has(a.id)) endedAt.set(a.id, now)
  }
  const previous = new Map(state.agents.map(a => [a.id, a]))
  const agents = listed
    .map(a => {
      const old = previous.get(a.id)
      const activity = old && old.status === a.status && old.tokens === a.tokenCount ? old.activity : now
      return { id: a.id, model: a.model ?? 'unknown', label: a.description, isWorking: ACTIVE.has(a.status),
        endedAt: endedAt.get(a.id) ?? null, status: a.status, startedAt: a.startTime ?? old?.startedAt ?? now,
        tokens: a.tokenCount, effort: a.effort, activity }
    })
    .filter(a => a.endedAt === null || now - a.endedAt < KEEP_ENDED_MS)
  const limit = usage.rateLimits.find(r => r.kind === 'five_hour')
  state = {
    ...state, updatedAt: now, agents, context: { tokens: usage.context.tokens, window: usage.context.window },
    limits: usage.rateLimits.map(({ kind, percentUsed, resetsAt }) => ({ kind, percentUsed, resetsAt })),
    fiveHour: limit ? { percentUsed: limit.percentUsed, resetsAt: limit.resetsAt ?? null } : null,
  }
}

async function write($: EngineInterface, file: string): Promise<void> {
  do {
    isStale = false
    await refresh($)
    await $.fs.write(`${file}.tmp`, JSON.stringify(state))
    await $.fs.rename(`${file}.tmp`, file)
  } while (isStale)
}

/** Writes the state file. Never fails: the list is a view, and a full disk must not break a turn. */
export async function publish($: EngineInterface): Promise<void> {
  if (path === null) return
  isStale = true
  writing ??= write($, path).catch(() => undefined).finally(() => {
    writing = null
  })
  await writing
  const isWorking = state.main?.isWorking === true || state.agents.some(a => a.isWorking)
  if (isWorking && timer === null) timer = $.clock.every(REFRESH_MS, () => void publish($))
  if (!isWorking && timer !== null) {
    timer.cancel()
    timer = null
  }
}

export async function startWorkspace($: EngineInterface): Promise<void> {
  const [home, runId] = await Promise.all([$.env.get('HOME'), $.env.get('LETSCODE_CLI_RUN_ID')])
  path = home && runId ? statePath(home, runId) : null
  if (path) state = { ...EMPTY, cwd: await $.session.cwd() }
  await publish($)
}
