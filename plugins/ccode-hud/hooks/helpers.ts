// The three parallel helpers of a ccode session, and the limit on how many subagents run at once.
import type { EngineInterface, On } from 'claude-code'

const MAX_RUNNING = 3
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
] as const

// Sent once at the start of a chat. It must never vary: a changed system prompt loses the whole prompt cache.
const INSTRUCTION = `# Parallel helpers
Split independent work between subagents and start them in parallel, at most ${MAX_RUNNING} at once: ccode-hud:quick for searching, listing and running checks; ccode-hud:builder for normal coding, tests and docs; ccode-hud:expert for hard, separate parts. Do small jobs yourself. During an engineering-mentor task, follow the mentor's rules on subagents and models instead.`

let isEnabled = false
let starting = 0
const workflowAgents = new Set<string>()
/** Agents whose start is complete, so one listed while still starting isn't counted twice. */
const started = new Set<string>()

export async function startHelpers($: EngineInterface): Promise<void> {
  isEnabled = true
  for (const helper of HELPERS) await $.agent.register({ ...helper })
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
    const ahead = starting
    starting += 1
    try {
      const agents = await $.agent.list()
      const running = agents.filter(a => ACTIVE.has(a.status) && !workflowAgents.has(a.id))
      if (ahead === 0) for (const agent of running) started.add(agent.id)
      const alreadyListed = running.filter(a => !started.has(a.id)).length
      if (running.length + Math.max(0, ahead - alreadyListed) >= MAX_RUNNING) return { deny: `${MAX_RUNNING} are already running; wait for one to finish` }
      const result = await next(e)
      if (result.agentId) started.add(result.agentId)
      return result
    } finally {
      starting -= 1
    }
  })

  on('prompt.compose', async ($, e, next) => {
    const composed = await next(e)
    if (!isEnabled || !e.tools.includes('Agent')) return composed
    return { sections: [...composed.sections, { id: 'ccode-hud:helpers', text: INSTRUCTION, scope: 'session' as const }] }
  })
}
