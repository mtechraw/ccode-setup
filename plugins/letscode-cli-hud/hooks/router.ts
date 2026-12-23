// Applies the rules in route.ts: picks the model for each turn of the main chat and sends its steps to it.
import { atom, read, update } from 'claude-code'
import type { EngineInterface, On, PromptSubmitInput, TurnCompleteInput } from 'claude-code'

import type { RouteView } from '../types'
import {
  choose, decide, effortFor, moveUp, OPUS_LOADED_MS, parseLabel, RATING_RULES, RATING_SCHEMA, ratingPrompt, tierOf, TIERS,
} from './route'
import type { Choice, Tier } from './route'
import { noteCache, noteMain, noteRoute, noteUsage, publish } from './workspace'

export const route = atom({ plugin: 'letscode-cli-hud', key: 'route' } as const, { mode: 'auto', tier: null, reason: 'no question yet' })

const RATING_TIMEOUT_MS = 3_000
const MAX_PENDING = 20
const ESCALATE = /^mcp__letscode-cli-hud__escalate$/
const TYPED = new Set(['composer', 'bridge', 'sdk', 'unclassified'])
const NAMES: Record<Tier, string> = { haiku: 'Haiku', sonnet: 'Sonnet', opus: 'Opus' }

type Prompt = { text: string; isTyped: boolean; isCommand: boolean; isMidTurn: boolean }

/** Haiku's rating of the query, or undefined when it fails or takes too long. */
async function rate($: EngineInterface, text: string, lastAnswer: string) {
  const stop = new AbortController()
  let giveUp = () => {}
  const late = new Promise<undefined>(resolve => {
    giveUp = () => resolve(undefined)
  })
  const timer = $.clock.after(RATING_TIMEOUT_MS, () => {
    giveUp()
    stop.abort()
  })
  const rated = $.model.complete(
    { model: 'haiku', system: RATING_RULES, prompt: ratingPrompt(text, lastAnswer), schema: RATING_SCHEMA, maxTokens: 64 },
    { signal: stop.signal },
  ).then(reply => {
    if (!reply.isAnswered) return undefined
    if (reply.model) noteUsage({ ...reply.usage, model: reply.model })
    return parseLabel(reply.text)
  }, () => undefined)
  const label = await Promise.race([rated, late])
  timer.cancel()
  return label
}

async function isMentorActive($: EngineInterface): Promise<boolean> {
  const [moved, home, sessionId] = await Promise.all([$.env.get('MENTOR_STATE_DIR'), $.env.get('HOME'), $.session.id()])
  const folder = moved || `${home}/.claude/mentor-state/sessions`
  return $.fs.exists(`${folder}/${sessionId.replace(/[^A-Za-z0-9_-]/g, '_')}.json`)
}

let isEnabled = false
/** The model the person forced: a tier, `other` for one the router doesn't handle, or null for automatic. */
let pin: Tier | 'other' | null = null
let sessionModel = ''
let fixedEffort = false
let previousEffort: Choice['effort']
let previous: Tier | null = null
let opusAnsweredAt: number | null = null
function rememberOpus(at: number | null) {
  opusAnsweredAt = at
  noteCache(at === null ? 0 : at + OPUS_LOADED_MS)
}
let lastAnswer = ''
let pending: Prompt[] = []
const turns = new Map<string, Choice>()
let currentTurn: string | null = null
let endedTurn: string | null = null
/** True until the first answer in a resumed chat: its size may not be known yet. */
let isResumed = false

async function show($: EngineInterface, choice: Choice): Promise<void> {
  const mode = pin === null ? 'auto' : 'forced'
  noteRoute(mode, choice.reason, choice.effort)
  if (currentTurn !== null) noteMain(choice.tier ?? sessionModel, true)
  await update($, route, (): RouteView => ({ mode, ...choice })).catch(() => undefined)
  await publish($)
}

async function isOpusLoaded($: EngineInterface): Promise<boolean> {
  return opusAnsweredAt !== null && (await $.clock.now()) - opusAnsweredAt < OPUS_LOADED_MS
}

/** Finds the submitted prompt a turn starts with, and forgets the ones before it. */
function takePrompt(text: string): Prompt {
  let index = pending.findLastIndex(p => p.text === text)
  if (index < 0) index = pending.findLastIndex(p => !p.isMidTurn)
  const found = pending[index] ?? { text, isTyped: text !== '', isCommand: text.startsWith('/'), isMidTurn: false }
  pending = pending.slice(index + 1)
  return found
}

function forget() {
  previousEffort = undefined
  previous = null
  rememberOpus(null)
  lastAnswer = ''
  pending = []
  isResumed = false
}

/** A resumed chat may still be loaded, and the plugin can't tell, so it counts as answered by Opus just now. */
async function noteResumed($: EngineInterface): Promise<void> {
  forget()
  previous = 'opus'
  isResumed = true
  rememberOpus(await $.clock.now())
}

async function pick($: EngineInterface, text: string): Promise<Choice> {
  const prompt = takePrompt(text)
  const model = await $.session.model()
  if (model !== sessionModel) {
    sessionModel = model
    pin = tierOf(model) ?? 'other'
  }
  const [mentor, usage] = await Promise.all([isMentorActive($), $.session.usage()])
  if (!mentor && (pin === 'other' || (pin === null && tierOf(model) === null))) return { tier: null, reason: 'your own model' }
  const decision = decide({
    ...prompt, lastAnswer, isMentorActive: mentor, pin: pin === 'other' ? null : pin, previous,
    contextTokens: usage.context.tokens ?? (isResumed ? Infinity : 0),
  })
  if (!('rate' in decision)) {
    if (!decision.tier || pin || fixedEffort) return decision
    return { ...decision, effort: decision.reason === 'same task' ? previousEffort ?? 'high' : 'high' }
  }
  const label = await rate($, prompt.text, lastAnswer)
  const choice = choose(label, { floor: decision.floor, previous, isOpusLoaded: await isOpusLoaded($) })
  return fixedEffort ? choice : { ...choice, effort: effortFor(label) }
}

/** Moves the running turn to a stronger model; answers why not when it can't. */
async function raise($: EngineInterface, target: 'next' | 'opus', reason: string): Promise<string | null> {
  if (pin !== null) return 'The user chose this model. Tell them a stronger one would help.'
  const choice = currentTurn === null ? undefined : turns.get(currentTurn)
  if (currentTurn === null || !choice?.tier) return 'The model is not chosen automatically in this turn.'
  if (choice.tier === 'opus') return 'This turn already runs on the strongest model.'
  const next: Choice = { tier: target === 'opus' ? 'opus' : moveUp(choice.tier, await isOpusLoaded($)), reason }
  if (!fixedEffort) next.effort = next.tier === 'opus' ? 'high' : 'medium'
  turns.set(currentTurn, next)
  await show($, next)
  return null
}

/** Call from session.start in letscode-cli sessions only: until then every hook here passes through. */
export async function startRouter($: EngineInterface) {
  isEnabled = true
  const [model, forced, count] = await Promise.all([
    $.session.model(), $.env.get('LETSCODE_CLI_FORCED_MODEL'), $.session.turns(),
  ])
  fixedEffort = Boolean(await $.env.get('LETSCODE_CLI_FIXED_EFFORT') || await $.env.get('CLAUDE_CODE_EFFORT_LEVEL'))
  sessionModel = model
  pin = forced ? (tierOf(model) ?? 'other') : null
  if (count > 0) await noteResumed($)
  await Promise.all([
    $.command.register({ name: 'route', description: 'Choose the model for this chat, or let letscode choose for each question', argumentHint: '[auto|haiku|sonnet|opus]' }),
    $.tool.register({
      name: 'escalate',
      description: 'Use when this task is harder than it looked. The rest of this turn moves to a stronger model.',
      inputSchema: { type: 'object', properties: { reason: { type: 'string', description: 'Why it is harder, in a few words' } }, required: ['reason'] },
      isDeferred: false,
    }),
  ]).catch(() => undefined)
}

/** Notes a prompt before it enters the session; the answer takes it back when it was dropped. */
export function noteSubmitted(e: PromptSubmitInput) {
  const prompt: Prompt = {
    text: e.text, isTyped: TYPED.has(e.origin.kind) && e.isMeta !== true, isCommand: e.command !== undefined, isMidTurn: e.turnId !== undefined,
  }
  pending = [...pending, prompt].slice(-MAX_PENDING)
  return () => {
    pending = pending.filter(p => p !== prompt)
  }
}

export function noteCompleted(e: TurnCompleteInput) {
  if (e.agentId !== undefined) return
  lastAnswer = e.answer ?? ''
  endedTurn = e.turnId
  if (currentTurn === e.turnId) currentTurn = null
  noteMain(null, false)
}

export function connectRouter(on: On): void {
  on('session.end', async ($, e, next) => {
    if (e.reason === 'clear') forget()
    if (isEnabled && e.reason === 'resume') await noteResumed($)
    return next(e)
  })

  on('session.compact', async ($, e, next) => {
    const result = await next(e)
    // The summary replaced what Opus had loaded. A precompute replaces nothing yet.
    if (e.agentId === undefined && e.trigger !== 'precompute' && !('skip' in result)) {
      rememberOpus(null)
      isResumed = false
    }
    return result
  })

  on('command.run', { command: 'route' }, async ($, e, next) => {
    if (!isEnabled) return next(e)
    const asked = e.args.trim().toLowerCase()
    if (asked === '') {
      const now = await read($, route)
      return { text: `Model choice: ${now.mode}. Last: ${now.tier ? NAMES[now.tier] : 'your own model'} (${now.reason})${now.effort ? ` · effort: ${now.effort}` : ''}.` }
    }
    if (asked === 'auto') {
      pin = null
      sessionModel = await $.session.model() // so an earlier /model doesn't override this
      await show($, { tier: null, reason: 'waiting for a question' })
      return { text: 'letscode chooses the model for each question.' }
    }
    const tier = TIERS.find(t => t === asked)
    if (!tier) return { text: 'Use one of: auto, haiku, sonnet, opus.' }
    pin = tier
    sessionModel = await $.session.model()
    await show($, { tier, reason: 'you chose it' })
    return { text: `${NAMES[tier]} answers every question until you type /route auto.` }
  })

  on('tool.offer', { tool: ESCALATE }, async ($, e, next) =>
    e.agentId === undefined ? next(e) : { isOffered: false })

  on('tool.call', { tool: ESCALATE }, async ($, e, next) => {
    if (!isEnabled) return next(e)
    const problem = e.agentId === undefined ? await raise($, 'next', 'harder than it looked') : 'Report back to the main chat instead.'
    return { result: problem ?? 'Done. A stronger model continues from here.' }
  })

  on('tool.call', { tool: 'ExitPlanMode' }, async ($, e, next) => {
    const result = await next(e)
    if (isEnabled && e.agentId === undefined && !('deny' in result && result.deny) && result.isError !== true) await raise($, 'opus', 'approved plan')
    return result
  })

  on('turn.start', async ($, e, next) => {
    if (!isEnabled) return next(e)
    if (e.agentId !== undefined) {
      await publish($)
      return next(e)
    }
    // Decided here, not at prompt.submit: the mentor's own hook has run by now, so its state is current.
    const choice = await pick($, e.text).catch((): Choice => ({ tier: null, reason: 'could not choose' }))
    if (endedTurn === e.turnId) return next(e) // Esc while it was being rated
    turns.clear()
    turns.set(e.turnId, choice)
    currentTurn = e.turnId
    await show($, choice)
    return next(e)
  })

  on('turn.step', async function* ($, e, next) {
    const choice = e.agentId === undefined ? turns.get(e.turnId) : undefined
    const tier = choice?.tier
    const request = tier ? { ...e, model: tier } : e
    if (choice?.effort) request.effort = choice.effort
    let result = yield* next(request)
    if (tier && result.usage === null && !next.signal.aborted) {
      const instead: Choice = { tier: null, reason: `${tier} unavailable` }
      turns.set(e.turnId, instead)
      await show($, instead)
      result = yield* next(e)
    }
    if (isEnabled && result.usage !== null) {
      noteUsage(result.usage)
      if (e.agentId === undefined) {
        noteMain(result.usage.model, true)
        previousEffort = turns.get(e.turnId)?.effort
        previous = tierOf(result.usage.model)
        isResumed = false
        if (previous === 'opus') rememberOpus(await $.clock.now())
      }
      await publish($)
    }
    return result
  })
}
