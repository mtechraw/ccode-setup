import { expect, test } from 'claude-code/testing'

import { addUsage, EMPTY, statePath } from '../hooks/workspace'
import { engine, OPUS } from './engine'

const FILE = '/home/m/.local/state/letscode-cli/letscode-cli-12-34.json'
const RUN = { env: { LETSCODE_CLI_RUN_ID: 'letscode-cli-12-34' } }
const HAIKU = 'claude-haiku-5-5'

const stateOf = (e: any, path = FILE) => JSON.parse(e.world.written.get(path))

test('tokens add up for each model: input, output and cache writes', () => {
  const usage = { model: HAIKU, input_tokens: 100, output_tokens: 20, cache_creation_input_tokens: 5 }
  const once = addUsage({ ...EMPTY, tokens: { [OPUS]: 9 } }, usage)
  expect(once.tokens).toEqual({ [OPUS]: 9, [HAIKU]: 125 })
  expect(addUsage(once, usage).tokens[HAIKU]).toBe(250)
})

test('only a well-formed run ID names a file', () => {
  expect(statePath('/home/m', 'letscode-cli-12-34')).toBe(FILE)
  expect(['../x', 'letscode-cli-1', '', 'letscode-cli-1-2/../../x'].map(id => statePath('/home/m', id))).toEqual([null, null, null, null])
})

test('the list shows the model that answered, and why it was picked', async ($, on) => {
  const e = engine($, on, RUN)
  e.world.rateLimits = [{ kind: 'seven_day', percentUsed: 1 }, { kind: 'five_hour', percentUsed: 34, resetsAt: '2026-12-23T14:30:00Z' }]
  await e.start()
  await e.submit('hi')
  const turn = await e.begin('hi')
  expect(stateOf(e).main).toEqual({ model: HAIKU, isWorking: true })
  await e.step(turn)
  expect(stateOf(e)).toMatchObject({
    cwd: '/repo', context: { tokens: 10_000, window: 1_000_000 },
    limits: [{ kind: 'seven_day', percentUsed: 1 }, { kind: 'five_hour', percentUsed: 34 }],
    version: 1, main: { model: HAIKU, isWorking: true }, route: { mode: 'auto', reason: 'small' },
    fiveHour: { percentUsed: 34, resetsAt: '2026-12-23T14:30:00Z' }, tokens: { [HAIKU]: 12 }, // the rating's 10 and the answer's 2
  })
  await e.finish(turn)
  expect(stateOf(e).main).toEqual({ model: HAIKU, isWorking: false })
})

test('a model shows by its alias until it first answers, and moving up shows at once', async ($, on) => {
  const e = engine($, on, RUN)
  await e.start()
  await e.submit('hi')
  const turn = await e.begin('hi')
  await e.escalate()
  expect(stateOf(e)).toMatchObject({ main: { model: 'sonnet', isWorking: true }, route: { reason: 'harder than it looked' } })
  await e.step(turn)
  await e.finish(turn)
  await e.route('sonnet')
  await e.submit('hi 2')
  await e.begin('hi 2')
  expect(stateOf(e)).toMatchObject({ main: { model: 'claude-sonnet-5-6', isWorking: true }, route: { mode: 'forced', reason: 'you chose it' } })
})

test('subagents are listed with their task, and marked when they end', async ($, on) => {
  const e = engine($, on, RUN)
  await e.start()
  await e.submit('hi')
  const turn = await e.begin('hi')
  e.world.agents = [{ id: 'a1', status: 'running', model: 'claude-sonnet-5-6', description: 'write tests', tokenCount: 34, effort: 'high', startTime: 3 }]
  await e.step(turn, 0, 'a1')
  expect(stateOf(e).agents).toMatchObject([{ tokens: 34, startedAt: 3, effort: 'high', status: 'running', id: 'a1', model: 'claude-sonnet-5-6', label: 'write tests', isWorking: true, endedAt: null }])
  expect(stateOf(e).main.model).toBe(HAIKU)
  await e.world.clock.advance(5_000)
  e.world.agents = [{ id: 'a1', status: 'completed', model: 'claude-sonnet-5-6', description: 'write tests' }]
  await e.world.clock.advance(2_000)
  expect(stateOf(e).agents[0]).toMatchObject({ isWorking: false })
  const endedAt = stateOf(e).agents[0].endedAt
  await e.world.clock.advance(4_000)
  expect([typeof endedAt, stateOf(e).agents[0].endedAt]).toEqual(['number', endedAt])
})

test('a subagent that ended over a minute ago is dropped and stays gone', async ($, on) => {
  const e = engine($, on, RUN)
  await e.start()
  await e.submit('hi')
  const turn = await e.begin('hi')
  e.world.agents = [{ id: 'a1', status: 'completed', model: OPUS, description: 'd' }, { id: 'a2', status: 'running', model: OPUS, description: 'd' }]
  const ids = () => stateOf(e).agents.map((a: any) => a.id)
  await e.step(turn)
  expect(ids()).toEqual(['a1', 'a2'])
  await e.world.clock.advance(64_000)
  expect(ids()).toEqual(['a2'])
  await e.world.clock.advance(64_000)
  expect(ids()).toEqual(['a2'])
})

test('it refreshes every 2 seconds while working, and rests when idle', async ($, on) => {
  const e = engine($, on, RUN)
  await e.start()
  await e.submit('hi')
  const turn = await e.begin('hi')
  const before = e.world.fileCalls.length
  await e.world.clock.advance(6_000)
  expect(e.world.fileCalls.length).toBe(before + 6)
  await e.step(turn)
  await e.finish(turn)
  const idle = e.world.fileCalls.length
  await e.world.clock.advance(60_000)
  expect(e.world.fileCalls.length).toBe(idle)
})

test('a file is written under a temporary name and then moved', async ($, on) => {
  const e = engine($, on, RUN)
  await e.start()
  expect(e.world.fileCalls.slice(0, 2)).toEqual([`write ${FILE}.tmp`, `rename ${FILE}.tmp ${FILE}`])
})

test('a full disk does not break the turn', async ($, on) => {
  const e = engine($, on, RUN)
  await e.start()
  e.world.isDiskFull = true
  expect(await e.ask('hi')).toBe('haiku')
  e.world.isDiskFull = false
  await e.ask('hi 2')
  expect(stateOf(e).main.model).toBe(HAIKU)
})

test('each window writes its own file, and /clear keeps it', async ($, on) => {
  const e = engine($, on, { env: { LETSCODE_CLI_RUN_ID: 'letscode-cli-56-78' } })
  await e.start()
  await e.ask('hi')
  await $.session.end({ reason: 'clear', sessionId: 's1', resume: {} } as any)
  e.world.sessionId = 's2'
  await e.ask('hi again')
  expect([...e.world.written.keys()]).toEqual(['/home/m/.local/state/letscode-cli/letscode-cli-56-78.json'])
})

test('without a run ID nothing is written', async ($, on) => {
  const e = engine($, on)
  await e.start()
  await e.ask('hi')
  expect(e.world.fileCalls).toEqual([])
})

test('no prompt text reaches the file', async ($, on) => {
  const e = engine($, on, RUN)
  await e.start()
  e.world.lastAnswer = 'answer-secret'
  await e.ask('prompt-secret')
  await e.ask('yes')
  expect([...e.world.written.values()].join('')).not.toMatch(/secret/)
})

test('Esc while the question is being rated leaves the list idle', async ($, on) => {
  const e = engine($, on, { ...RUN, rateMs: 1_000 })
  await e.start()
  await e.submit('hi')
  const started = $.turn.start({ text: 'hi', turnId: 't-esc' })
  await e.world.clock.advance(500)
  await e.finish('t-esc')
  await e.world.clock.advance(1_000)
  await started
  expect(stateOf(e).main?.isWorking ?? false).toBe(false)
})
