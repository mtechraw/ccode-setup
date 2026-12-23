import { mock } from 'claude-code/testing'

export const OPUS = 'claude-opus-5-6'
const ANSWERS: Record<string, string> = { haiku: 'claude-haiku-5-5', sonnet: 'claude-sonnet-5-6', opus: OPUS }
export const ESCALATE = 'mcp__letscode-cli-hud__escalate'
export const HOUR = 3_600_000
export const ROW = { role: 'user', text: 'hi', toolUses: [] }

type World = {
  sent: { model: string; effort?: string; agentId?: string }[]
  ratings: string[]
  label: string | null
  model: string
  sessionId: string
  files: Set<string>
  /** What the plugin wrote, by path, and every file call in order. */
  written: Map<string, string>
  fileCalls: string[]
  isDiskFull: boolean
  panes: { id: string; columns?: number }[]
  rateLimits: { kind: string; percentUsed: number; resetsAt?: string }[]
  tokens: number | undefined
  unavailable: Set<string>
  lastAnswer: string
  registered: { name: string; model: string; isolation?: string; tools?: string[] }[]
  agents: { id: string; status: string; model?: string; description?: string; tokenCount?: number; startTime?: number; effort?: string }[]
  clock: ReturnType<typeof mock.clock>
}

/** Stands for the engine beneath the plugin, and drives turns through it. */
export function engine($: any, on: any, options: { env?: Record<string, string>; turns?: number; rateMs?: number; model?: string } = {}) {
  const clock = mock.clock(on)
  const world: World = {
    sent: [], ratings: [], label: 'small', model: options.model ?? OPUS, sessionId: 's1', files: new Set(), written: new Map(), fileCalls: [], isDiskFull: false, panes: [], rateLimits: [], tokens: 10_000,
    unavailable: new Set(), lastAnswer: '', registered: [], agents: [], clock,
  }
  mock.env(on, { LETSCODE_CLI_HUD: '1', HOME: '/home/m', ...options.env })
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('session.model', () => ({ value: world.model }))
  on('session.id', () => ({ value: world.sessionId }))
  on('session.cwd', () => ({ value: '/repo' }))
  on('session.turns', () => ({ value: options.turns ?? 0 }))
  on('session.usage', () => ({ value: { startedAt: 0, context: { tokens: world.tokens, window: 1_000_000 }, rateLimits: world.rateLimits } }))
  on('session.end', (_: any, e: any) => ({ sessionId: e.sessionId }))
  on('session.compact', (_: any, e: any) => (e.instructions === 'skip' ? { skip: 'no' } : { messages: [ROW] }))
  on('fs.exists', (_: any, e: any) => ({ value: world.files.has(e.path) }))
  on('fs.write', (_: any, e: any) => {
    if (world.isDiskFull) throw new Error('ENOSPC')
    world.fileCalls.push(`write ${e.path}`)
    world.written.set(e.path, e.text)
    return { value: undefined }
  })
  on('fs.rename', (_: any, e: any) => {
    world.fileCalls.push(`rename ${e.from} ${e.to}`)
    world.written.set(e.to, world.written.get(e.from)!)
    world.written.delete(e.from)
    return { value: undefined }
  })
  on('ui.open', (_: any, e: any) => {
    world.panes = [...world.panes, { id: e.id, columns: e.columns }]
    return { value: { isPlaced: true } }
  })
  on('ui.close', (_: any, e: any) => {
    world.panes = world.panes.filter(p => p.id !== e.id)
    return { value: undefined }
  })
  on('ui.panes', () => ({ value: world.panes }))
  on('command.register', (_: any, e: any) => ({ value: { command: e.name } }))
  on('command.run', () => ({ text: 'engine' }))
  on('tool.register', (_: any, e: any) => ({ value: { tool: `mcp__letscode-cli-hud__${e.name}` } }))
  on('agent.register', (_: any, e: any) => {
    world.registered.push({ name: e.name, model: e.model, isolation: e.isolation, tools: e.tools })
    return { value: { agent: `letscode-cli-hud:${e.name}` } }
  })
  on('agent.list', () => ({ value: world.agents }))
  on('agent.spawn', async (_: any, e: any) => {
    const agentId = `a${++spawned}`
    if (e.prompt === 'listed early') world.agents.push({ id: agentId, status: 'running' })
    await clock.sleep(10)
    if (e.prompt !== 'listed early') world.agents.push({ id: agentId, status: 'running' })
    return { model: e.model ?? OPUS, agentId }
  })
  on('prompt.compose', () => ({ sections: [{ id: 'intro', text: 'engine', scope: 'shared' }] }))
  on('tool.offer', () => ({ isOffered: true }))
  on('tool.call', (_: any, e: any) => (e.plan === 'reject' ? { result: {}, text: 'no', isError: true } : { result: {}, text: 'ok' }))
  on('prompt.submit', (_: any, e: any) => ({ text: e.text }))
  on('turn.start', (_: any, e: any) => ({ turnId: e.turnId }))
  on('turn.complete', () => ({ text: world.lastAnswer }))
  on('model.complete', async (_: any, e: any) => {
    world.ratings.push(e.prompt)
    if (options.rateMs) await clock.sleep(options.rateMs)
    return { value: world.label === null
      ? { isAnswered: false, reason: 'api-error' }
      : { isAnswered: true, model: 'claude-haiku-5-5', text: JSON.stringify({ label: world.label }), usage: { input_tokens: 7, output_tokens: 3, cache_read_input_tokens: 0, cache_creation_input_tokens: 0 } } }
  })
  on('turn.step', async function* (_: any, e: any) {
    if (world.unavailable.has('slow')) yield { kind: 'text', index: 0, text: 'x' }
    world.sent.push({ model: e.model, effort: e.effort, ...(e.agentId ? { agentId: e.agentId } : {}) })
    const isDown = world.unavailable.has(e.model)
    return {
      turnId: e.turnId, index: e.index, answer: '', toolUses: [], stopReason: isDown ? null : 'end_turn',
      usage: isDown ? null : { model: ANSWERS[e.model] ?? e.model, input_tokens: 1, output_tokens: 1, cache_read_input_tokens: 0, cache_creation_input_tokens: 0 },
    }
  })

  let spawned = 0
  let n = 0
  const submit = (text: string, extra: object = {}) =>
    $.prompt.submit({ text, wait: false, origin: { kind: 'composer' }, ...extra })
  const begin = async (text: string) => {
    const turnId = `t${++n}`
    await $.turn.start({ text, turnId })
    return turnId
  }
  const step = async (turnId: string, index = 0, agentId?: string) => {
    const stream = $.turn.step({ turnId, index, model: world.model, messageCount: 1, ...(agentId ? { agentId } : {}) })
    for await (const _ of stream) { /* drain */ }
    return world.sent.at(-1)!.model
  }
  const finish = (turnId: string) =>
    $.turn.complete({ turnId, reason: 'answer', durationMs: 1, answer: world.lastAnswer, usage: null })
  return {
    world, submit, begin, step, finish,
    start: (isInteractive = true) => $.session.start({ cwd: '/repo', surface: isInteractive ? 'terminal' : null, isInteractive }),
    end: (reason: string) => $.session.end({ reason, sessionId: world.sessionId, resume: {} }),
    /** One whole turn; answers with the model its step was sent to. */
    ask: async (text: string, extra: object = {}) => {
      await submit(text, extra)
      const turnId = await begin(text)
      const model = await step(turnId)
      await finish(turnId)
      return model
    },
    route: async (args: string) => (await $.command.run({ command: 'route', args })).text as string,
    escalate: async () => $.tool.call({ tool: ESCALATE, reason: 'harder' }),
  }
}

