import { expect, test } from 'claude-code/testing'

import { engine, ESCALATE, HOUR, OPUS, ROW } from './engine'

test('a small query goes to Haiku for every step, rated once', async ($, on) => {
  const e = engine($, on)
  await e.start()
  await e.submit('what does this flag do?')
  const turn = await e.begin('what does this flag do?')
  expect([await e.step(turn, 0), await e.step(turn, 1), await e.step(turn, 2)]).toEqual(['haiku', 'haiku', 'haiku'])
  expect(e.world.sent.map(s => s.effort)).toEqual(['low', 'low', 'low'])
  expect(e.world.ratings.length).toBe(1)
})

test('subagent steps are never changed', async ($, on) => {
  const e = engine($, on)
  await e.start()
  await e.submit('hi')
  const turn = await e.begin('hi')
  expect(await e.step(turn, 0, 'a1')).toBe(OPUS)
})

test('without LETSCODE_CLI_HUD nothing is rated or changed', async ($, on) => {
  const e = engine($, on, { env: { LETSCODE_CLI_HUD: '' } })
  await e.start()
  expect(await e.ask('hi')).toBe(OPUS)
  expect(e.world.ratings).toEqual([])
})

test('a failed or unknown rating means Opus', async ($, on) => {
  const e = engine($, on)
  await e.start()
  e.world.label = null
  expect(await e.ask('hi')).toBe('opus')
  e.world.label = 'huge'
  expect(await e.ask('hi there')).toBe('opus')
})

test('a rating slower than 3 seconds means Opus', async ($, on) => {
  const e = engine($, on, { rateMs: 60_000 })
  await e.start()
  await e.submit('hi')
  const started = e.begin('hi')
  await e.world.clock.advance(3_000)
  expect(await e.step(await started)).toBe('opus')
})

test('escalate moves the rest of the turn up, and the next turn is rated afresh', async ($, on) => {
  const e = engine($, on)
  await e.start()
  await e.submit('hi')
  const turn = await e.begin('hi')
  expect(await e.step(turn, 0)).toBe('haiku')
  await e.escalate()
  expect(await e.step(turn, 1)).toBe('sonnet')
  await e.finish(turn)
  expect(await e.ask('and this?')).toBe('haiku')
  expect(e.world.ratings.length).toBe(2)
})

test('/route forces a model, returns to auto, and explains itself', async ($, on) => {
  const e = engine($, on)
  await e.start()
  expect(await e.route('sonnet')).toMatch(/Sonnet/)
  expect(await e.ask('hi')).toBe('sonnet')
  const answer = await e.escalate()
  expect(answer.text ?? answer.result).toBe('The user chose this model. Tell them a stronger one would help.')
  expect(await e.route('')).toMatch(/you chose it/)
  await e.route('auto')
  expect(await e.ask('hi again')).toBe('haiku')
  expect(await e.route('gpt')).toMatch(/auto, haiku, sonnet, opus/)
})

test('escalate changes nothing while a model is forced', async ($, on) => {
  const e = engine($, on)
  await e.start()
  await e.route('haiku')
  await e.submit('hi')
  const turn = await e.begin('hi')
  await e.step(turn, 0)
  await e.escalate()
  expect(await e.step(turn, 1)).toBe('haiku')
})

test('escalate is offered to the main chat only', async ($, on) => {
  const e = engine($, on)
  await e.start()
  const offer = (agentId?: string) => $.tool.offer({ tool: ESCALATE, provider: { kind: 'plugin', name: 'letscode-cli-hud' }, for: 'list', ...(agentId ? { agentId } : {}) } as any)
  expect([(await offer()).isOffered, (await offer('a1')).isOffered]).toEqual([true, false])
})

test('changing /model forces that model; one the router does not know is left alone', async ($, on) => {
  const e = engine($, on)
  await e.start()
  expect(await e.ask('hi')).toBe('haiku')
  e.world.model = 'claude-sonnet-5-6'
  expect(await e.ask('hi 2')).toBe('sonnet')
  expect(await e.ask('hi 3')).toBe('sonnet')
  e.world.model = 'claude-fable-5-2'
  expect(await e.ask('hi 4')).toBe('claude-fable-5-2')
})

test('starting with --model forces that model', async ($, on) => {
  const e = engine($, on, { env: { LETSCODE_CLI_FORCED_MODEL: 'sonnet' }, model: 'claude-sonnet-5-6' })
  await e.start()
  expect(await e.ask('hi')).toBe('sonnet')
  expect(e.world.ratings).toEqual([])
})

test('a prompt typed mid-turn leaves the running turn alone and gets its own choice later', async ($, on) => {
  const e = engine($, on)
  await e.start()
  await e.submit('hi')
  const turn = await e.begin('hi')
  await e.step(turn, 0)
  e.world.label = 'complex'
  await e.submit('build a login page', { turnId: turn })
  expect(await e.step(turn, 1)).toBe('haiku')
  await e.finish(turn)
  expect(await e.step(await e.begin('build a login page'))).toBe('opus')
})

test('an unavailable model is replaced by the session model for the rest of the turn', async ($, on) => {
  const e = engine($, on)
  await e.start()
  e.world.unavailable.add('haiku')
  await e.submit('hi')
  const turn = await e.begin('hi')
  await e.step(turn, 0)
  await e.step(turn, 1)
  expect(e.world.sent.map(s => s.model)).toEqual(['haiku', OPUS, OPUS])
  expect(await e.route('')).toMatch(/haiku unavailable/)
})

test('accepting a plan moves the rest of the turn to Opus; rejecting it does not', async ($, on) => {
  const e = engine($, on)
  await e.start()
  await e.submit('hi')
  const turn = await e.begin('hi')
  await $.tool.call({ tool: 'ExitPlanMode', plan: 'reject' } as any)
  expect(await e.step(turn, 0)).toBe('haiku')
  await $.tool.call({ tool: 'ExitPlanMode', plan: 'ok' } as any)
  expect(await e.step(turn, 1)).toBe('opus')
})

test('a go-ahead to a plan goes to Opus without a rating', async ($, on) => {
  const e = engine($, on)
  await e.start()
  e.world.lastAnswer = 'Here is the plan. Shall I build it?'
  expect(await e.ask('hi')).toBe('haiku')
  expect(await e.ask('yes')).toBe('opus')
  expect(e.world.ratings.length).toBe(1)
})

test('slash commands use Opus, and notifications keep the model', async ($, on) => {
  const e = engine($, on)
  await e.start()
  expect(await e.ask('hi')).toBe('haiku')
  expect(await e.ask('agent finished', { origin: { kind: 'task-notification' } })).toBe('haiku')
  expect(await e.ask('/code-review', { command: { name: 'code-review', args: '' } })).toBe('opus')
})

test('a mentor task leaves the model alone, even when it starts with this prompt', async ($, on) => {
  const e = engine($, on)
  await e.start()
  await e.submit('/engineering-mentor', { command: { name: 'engineering-mentor', args: '' } })
  e.world.files.add('/home/m/.claude/mentor-state/sessions/s1.json')
  expect(await e.step(await e.begin('/engineering-mentor'))).toBe(OPUS)
  e.world.files.clear()
  expect(await e.ask('hi')).toBe('haiku')
})

test('the mentor state folder can be moved', async ($, on) => {
  const e = engine($, on, { env: { MENTOR_STATE_DIR: '/state' } })
  e.world.files.add('/state/s1.json')
  await e.start()
  expect(await e.ask('hi')).toBe(OPUS)
})

test('Sonnet is main only while Opus has not loaded the chat', async ($, on) => {
  const e = engine($, on)
  await e.start()
  e.world.label = 'complex'
  expect(await e.ask('one')).toBe('opus')
  e.world.label = 'normal'
  expect(await e.ask('two')).toBe('opus')
  await e.world.clock.advance(HOUR + 60_000)
  expect(await e.ask('three')).toBe('sonnet')
})

test('/clear forgets that Opus loaded the chat', async ($, on) => {
  const e = engine($, on)
  await e.start()
  e.world.label = 'complex'
  await e.ask('one')
  await $.session.end({ reason: 'clear', sessionId: 's1', resume: {} } as any)
  e.world.label = 'normal'
  expect(await e.ask('two')).toBe('sonnet')
})

test('a compacted chat is no longer loaded by Opus, unless nothing was replaced', async ($, on) => {
  const e = engine($, on)
  await e.start()
  e.world.label = 'complex'
  await e.ask('one')
  e.world.label = 'normal'
  await $.session.compact({ trigger: 'manual', instructions: 'skip', messages: [ROW] } as any)
  await $.session.compact({ trigger: 'precompute', messages: [ROW] } as any)
  await $.session.compact({ trigger: 'manual', agentId: 'a1', messages: [ROW] } as any)
  expect(await e.ask('two')).toBe('opus')
  await $.session.compact({ trigger: 'manual', messages: [ROW] } as any)
  expect(await e.ask('three')).toBe('sonnet')
})

test('an interrupted step is not sent again', async ($, on) => {
  const e = engine($, on)
  await e.start()
  await e.submit('hi')
  const turnId = await e.begin('hi')
  e.world.unavailable.add('slow').add('haiku')
  for await (const _ of $.turn.step({ turnId, index: 0, model: OPUS, messageCount: 1 } as any)) break
  await e.world.clock.settle()
  expect(e.world.sent.length).toBeLessThan(2)
})

test('a resumed chat counts as loaded by Opus', async ($, on) => {
  const e = engine($, on, { turns: 5 })
  await e.start()
  e.world.label = 'normal'
  expect(await e.ask('one')).toBe('opus')
})

const FULL = '3 are already running; wait for one to finish'
const spawn = ($: any, extra: object = {}) => $.agent.spawn({
  tool_use_id: 'u1', prompt: 'p', description: 'd', subagentType: 'Explore', provider: { plugin: 'engine', tier: 'core' },
  parentModel: OPUS, background: true, fork: false, ...extra,
})
const running = (n: number, status = 'running') => Array.from({ length: n }, (_, i) => ({ id: `${status}${i}`, status }))

test('seven helpers are registered across the three models', async ($, on) => {
  const e = engine($, on)
  await e.start()
  expect(e.world.registered.find(a => a.name === 'quick')?.tools).toEqual(['Read', 'Grep', 'Glob', 'WebFetch', 'WebSearch'])
  expect(e.world.registered.map(({ name, model }) => ({ name, model }))).toEqual([
    { name: 'quick', model: 'haiku' }, { name: 'builder', model: 'sonnet' }, { name: 'expert', model: 'opus' },
    { name: 'explorer', model: 'haiku' }, { name: 'sweep', model: 'haiku' },
    { name: 'researcher', model: 'sonnet' }, { name: 'reviewer', model: 'sonnet' },
  ])
})

test('without LETSCODE_CLI_HUD there are no helpers, no limit and no instruction', async ($, on) => {
  const e = engine($, on, { env: { LETSCODE_CLI_HUD: '' } })
  await e.start()
  e.world.agents = running(3)
  const started = spawn($)
  await e.world.clock.advance(10)
  expect((await started).deny).toBeUndefined()
  expect(e.world.registered).toEqual([])
  expect((await $.prompt.compose({ model: OPUS, promptModel: OPUS, surfaces: [], tools: ['Agent'], outputStyle: null, traits: [] } as any)).sections.length).toBe(1)
})

test('a fourth subagent is refused, finished ones do not count', async ($, on) => {
  const e = engine($, on)
  await e.start()
  e.world.agents = running(3)
  expect((await spawn($)).deny).toBe(FULL)
  e.world.agents = [...running(2), ...running(5, 'completed')]
  const started = spawn($)
  await e.world.clock.advance(10)
  expect((await started).deny).toBeUndefined()
})

test('subagents started at the same moment count too', async ($, on) => {
  const e = engine($, on)
  await e.start()
  e.world.agents = running(1)
  const all = [spawn($), spawn($), spawn($)]
  await e.world.clock.advance(10)
  expect((await Promise.all(all)).map(r => r.deny ?? 'started')).toEqual(['started', 'started', FULL])
})

test('a subagent listed while it is still starting counts once', async ($, on) => {
  const e = engine($, on)
  await e.start()
  const all = []
  for (let i = 0; i < 4; i++) {
    all.push(spawn($, { prompt: 'listed early' }))
    await e.world.clock.settle()
  }
  await e.world.clock.advance(10)
  expect((await Promise.all(all)).map(r => r.deny ?? 'started')).toEqual(['started', 'started', 'started', FULL])
})

test('workflow agents are neither counted nor refused', async ($, on) => {
  const e = engine($, on)
  await e.start()
  const workflow = { runId: 'wf_1', index: 1 }
  for (let i = 0; i < 4; i++) {
    const started = spawn($, { workflow })
    await e.world.clock.advance(10)
    expect((await started).deny).toBeUndefined()
  }
  const started = spawn($)
  await e.world.clock.advance(10)
  expect((await started).deny).toBeUndefined()
})

test('the main chat always gets the same instruction about helpers', async ($, on) => {
  const e = engine($, on)
  await e.start()
  const text = async () => (await $.prompt.compose({ model: OPUS, promptModel: OPUS, surfaces: [], tools: ['Agent'], outputStyle: null, traits: [] } as any)).sections.at(-1)
  const first = await text()
  e.world.agents = running(3)
  await e.route('haiku')
  expect(await text()).toEqual(first)
  expect(first).toMatchObject({ id: 'letscode-cli-hud:helpers', scope: 'session' })
  expect(first!.text).toMatch(/at most 3 at once/)
  const subagent = await $.prompt.compose({ model: OPUS, promptModel: OPUS, surfaces: [], tools: ['Read'], outputStyle: null, traits: [] } as any)
  expect(subagent.sections.length).toBe(1)
})

test('/route wins over a /model typed just before it', async ($, on) => {
  const e = engine($, on)
  await e.start()
  e.world.model = 'claude-haiku-5-5'
  await e.route('opus')
  expect(await e.ask('hi')).toBe('opus')
  e.world.model = 'claude-sonnet-5-6'
  await e.route('auto')
  expect(await e.ask('hi 2')).toBe('haiku')
  // A /model after it still counts.
  e.world.model = OPUS
  expect(await e.ask('hi 3')).toBe('opus')
})

for (const tokens of [300_000, undefined]) {
  test(`a resumed chat with ${tokens ?? 'unknown'} tokens stays on Opus`, async ($, on) => {
    const e = engine($, on, { turns: 12 })
    await e.start()
    e.world.tokens = tokens
    expect(await e.ask('hi')).toBe('opus')
  })
}

test('a short resumed chat still sends a small question to Haiku', async ($, on) => {
  const e = engine($, on, { turns: 2 })
  await e.start()
  expect(await e.ask('hi')).toBe('haiku')
})

test('/resume inside letscode-cli forgets the first chat: "go on" is not its small question', async ($, on) => {
  const e = engine($, on)
  await e.start()
  expect(await e.ask('hi')).toBe('haiku')
  await e.end('resume')
  expect(await e.ask('go on')).toBe('opus')
})

test('/resume inside letscode-cli counts the other chat as loaded by Opus', async ($, on) => {
  const e = engine($, on)
  await e.start()
  await e.ask('hi')
  await e.end('resume')
  e.world.label = 'normal'
  expect(await e.ask('fix this function')).toBe('opus')
})

test('a claude -p started from inside the chat is left alone', async ($, on) => {
  const e = engine($, on, { env: { LETSCODE_CLI_RUN_ID: 'letscode-cli-12-34' } })
  await e.start(false)
  expect(await e.ask('hi')).toBe(OPUS)
  expect([e.world.ratings, e.world.fileCalls, e.world.registered]).toEqual([[], [], []])
})

test('session and model limits apply to parallel launches', async ($, on) => {
  const e = engine($, on, { env: { LETSCODE_MAX_AGENTS: '2', LETSCODE_MAX_OPUS: '1' } })
  await e.start()
  const launches = [spawn($, { model: OPUS }), spawn($, { model: OPUS })]
  await e.world.clock.advance(10)
  expect((await Promise.all(launches))[1].deny).toBe('opus helper limit reached')
  e.world.agents = running(2)
  expect((await spawn($)).deny).toMatch(/2 are already/)
})

test('optional worktree isolation applies only to builders and review has no edit tools', async ($, on) => {
  const e = engine($, on, { env: { LETSCODE_ISOLATE_BUILDERS: '1' } })
  await e.start()
  expect(e.world.registered.filter(a => a.isolation === 'worktree').map(a => a.name)).toEqual(['builder'])
  expect(e.world.registered.find(a => a.name === 'reviewer')?.tools).toEqual(['Read', 'Grep', 'Glob', 'WebFetch', 'WebSearch'])
})
