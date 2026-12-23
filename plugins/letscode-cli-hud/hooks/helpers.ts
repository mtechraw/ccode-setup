// The parallel helpers of a letscode-cli session, and the limit on how many subagents run at once.
import type { EngineInterface, On } from 'claude-code'

import { tierOf, type Tier } from './route'

let maxRunning = 3
const limits = new Map<Tier, number>()
const reservations = new Map<Tier, number>()

function limit(value: string | null | undefined, fallback: number): number {
  return value && /^([1-9]|1[0-2])$/.test(value) ? Number(value) : fallback
}
const ACTIVE = new Set(['pending', 'running', 'waiting'])

const HELPERS = [
  {
    name: 'quick', model: 'haiku',
    description: 'Fast helper for searching, listing, looking things up and running existing checks. Not for writing code.',
    prompt: 'You are a fast helper for a coding assistant. Search, read, list or run the checks you are asked for, and change no files. Report only what was asked: paths with line numbers, short excerpts, pass or fail counts. If the task turns out to need judgment or code changes, stop and say so.',
  },
  {
    name: 'builder', model: 'sonnet',
    description: 'Helper for normal coding in parallel: a contained change, tests or docs with a clear goal.',
    prompt: 'You are a software engineer helping a lead. Do exactly the contained change you are given, follow the style of the surrounding code, and run the related checks. Stay inside the files you were given, because others may be working in parallel. Report what changed, what you ran and its result, and anything left open. If the task is harder or wider than described, stop and say so.',
  },
  {
    name: 'expert', model: 'opus',
    description: 'Helper for a hard, separate part: design, a difficult bug or security-sensitive code. Costs the most.',
    prompt: 'You are a senior software engineer helping a lead with one hard, separate part of a larger job. Find the cause or the right design before changing anything, stay inside your part, and verify your work. Report the result, the evidence for it, and the decisions the lead should know about.',
  },
  {
    name: 'explorer', model: 'haiku',
    description: 'Map a code path and its dependencies.',
    prompt: 'Follow the requested behavior from entry point to result. Return a short trace with file and line references. No edits.',
  },
  {
    name: 'sweep', model: 'haiku',
    description: 'Find every occurrence or group repeated failures.',
    prompt: 'Search the entire requested scope, list matches and summarize exceptions. Do not edit files.',
  },
  {
    name: 'researcher', model: 'sonnet',
    description: 'Investigate a question using permitted sources.',
    prompt: 'Cite evidence for each conclusion, distinguish uncertainties and explain the practical tradeoffs. Do not edit.',
  },
  {
    name: 'reviewer', model: 'sonnet',
    description: 'Independently verify a proposed patch.',
    prompt: 'Read the assigned diff and check it against the acceptance criteria. Report defects by severity with locations and missing coverage. Do not modify the work.',
  },
] as const

// Sent once at the start of a chat. It must never vary: a changed system prompt loses the whole prompt cache.
const instruction = () => `# Parallel helpers
Split independent work between subagents and start them in parallel, at most ${maxRunning} at once: letscode-cli-hud:quick for searching, listing and running checks; letscode-cli-hud:builder for normal coding, tests and docs; letscode-cli-hud:expert for hard, separate parts. Use letscode-cli-hud:explorer to trace code, letscode-cli-hud:sweep for exhaustive searches and letscode-cli-hud:researcher for sourced research. Give builders a scope, expected result and checks. For a letscode team task, supply its worktree and task name, share progress through letscode team note, and have letscode-cli-hud:reviewer inspect the diff before integration. Do small jobs yourself. During an engineering-mentor task, follow the mentor's rules on subagents and models instead.`

let isEnabled = false
let starting = 0
const workflowAgents = new Set<string>()
/** Agents whose start is complete, so one listed while still starting isn't counted twice. */
const started = new Set<string>()

export async function startHelpers($: EngineInterface): Promise<void> {
  isEnabled = true
  maxRunning = limit(await $.env.get('LETSCODE_MAX_AGENTS'), 3)
  limits.set('haiku', limit(await $.env.get('LETSCODE_MAX_HAIKU'), maxRunning))
  limits.set('sonnet', limit(await $.env.get('LETSCODE_MAX_SONNET'), maxRunning))
  limits.set('opus', limit(await $.env.get('LETSCODE_MAX_OPUS'), maxRunning))
  const isolate = (await $.env.get('LETSCODE_ISOLATE_BUILDERS')) === '1'
  for (const helper of HELPERS) {
    if (['builder', 'expert', 'quick'].includes(helper.name)) {
      await $.agent.register({ ...helper, ...(isolate && helper.name === 'builder' ? { isolation: 'worktree' as const } : {}) })
    } else {
      await $.agent.register({ ...helper, tools: ['Read', 'Grep', 'Glob', 'WebFetch', 'WebSearch'] })
    }
  }
}

export function connectHelpers(on: On): void {
  on('agent.spawn', async ($, e, next) => {
    if (!isEnabled) return next(e)
    if (e.workflow) {
      const result = await next(e)
      if (result.agentId) workflowAgents.add(result.agentId)
      return result
    }
    // Reserved before the list is read, so spawns made at the same moment see each other.
    const helper = HELPERS.find(h => e.subagentType === 'letscode-cli-hud:' + h.name)
    const tier = tierOf(e.model ?? helper?.model ?? e.parentModel)
    const pending = tier ? reservations.get(tier) ?? 0 : 0
    if (tier) reservations.set(tier, pending + 1)
    const ahead = starting
    starting += 1
    try {
      const agents = await $.agent.list()
      const running = agents.filter(a => ACTIVE.has(a.status) && !workflowAgents.has(a.id))
      if (ahead === 0) for (const agent of running) started.add(agent.id)
      const alreadyListed = running.filter(a => !started.has(a.id)).length
      if (running.length + Math.max(0, ahead - alreadyListed) >= maxRunning) return { deny: `${maxRunning} are already running; wait for one to finish` }
      if (tier && (limits.get(tier) ?? maxRunning) < maxRunning) {
        const same = running.filter(a => a.model && tierOf(a.model) === tier)
        const visible = same.filter(a => !started.has(a.id)).length
        if (same.length + Math.max(0, pending - visible) >= limits.get(tier)!) {
          return { deny: tier + ' helper limit reached' }
        }
      }
      const result = await next(e)
      if (result.agentId) started.add(result.agentId)
      return result
    } finally {
      starting -= 1
      if (tier) reservations.set(tier, reservations.get(tier)! - 1)
    }
  })

  on('prompt.compose', async ($, e, next) => {
    const composed = await next(e)
    if (!isEnabled || !e.tools.includes('Agent')) return composed
    return { sections: [...composed.sections, { id: 'letscode-cli-hud:helpers', text: instruction(), scope: 'session' as const }] }
  })
}
