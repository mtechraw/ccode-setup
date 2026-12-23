import { expect, test } from 'claude-code/testing'

import {
  choose, decide, LABELS, LONG_CHAT_TOKENS, moveUp, parseLabel, ratingPrompt, tierOf,
} from '../hooks/route'
import type { Rated, RouteInput } from '../hooks/route'

const base: RouteInput = {
  text: 'what does this flag do?', isTyped: true, isCommand: false, lastAnswer: '',
  isMentorActive: false, pin: null, previous: 'sonnet', contextTokens: 10_000,
}
const fresh: Rated = { floor: null, previous: null, isOpusLoaded: false }

test('a mentor task turns automatic choice off, even with a forced model', () =>
  expect(decide({ ...base, isMentorActive: true, pin: 'haiku' })).toEqual({ tier: null, reason: 'mentor task' }))
test('a forced model beats rating', () =>
  expect(decide({ ...base, pin: 'haiku' })).toEqual({ tier: 'haiku', reason: 'you chose it' }))
test('a go-ahead keeps the model', () => {
  for (const text of ['yes', 'Go on', 'ok', 'continue', 'APPROVE IMPLEMENTATION'])
    expect(decide({ ...base, text })).toEqual({ tier: 'sonnet', reason: 'same task' })
})
test('a go-ahead to a plan moves to Opus', () =>
  expect(decide({ ...base, text: 'yes', lastAnswer: 'Here is the plan. Shall I build it?' }))
    .toEqual({ tier: 'opus', reason: 'approved plan' }))
test('commands use Opus; untyped turns keep the model, or use Opus first', () => {
  expect(decide({ ...base, isCommand: true })).toEqual({ tier: 'opus', reason: 'command' })
  expect(decide({ ...base, isTyped: false })).toEqual({ tier: 'sonnet', reason: 'same task' })
  expect(decide({ ...base, isTyped: false, previous: null })).toEqual({ tier: 'opus', reason: 'same task' })
})
test('a long chat only moves up', () => {
  expect(decide(base)).toEqual({ rate: true, floor: null })
  expect(decide({ ...base, contextTokens: LONG_CHAT_TOKENS + 1 })).toEqual({ rate: true, floor: 'sonnet' })
  expect(choose('small', { ...fresh, floor: 'sonnet', previous: 'sonnet' })).toEqual({ tier: 'sonnet', reason: 'long chat' })
  expect(choose('complex', { ...fresh, floor: 'sonnet' })).toEqual({ tier: 'opus', reason: 'complex' })
})
test('unsure goes one step up, and no rating means Opus', () => {
  expect(LABELS.map(l => choose(l, fresh).tier)).toEqual(['haiku', 'sonnet', 'sonnet', 'opus', 'opus'])
  expect(choose(undefined, fresh)).toEqual({ tier: 'opus', reason: 'could not rate' })
})
test('Sonnet is main only when it saves', () => {
  const loaded = { ...fresh, isOpusLoaded: true }
  expect(LABELS.map(l => choose(l, loaded).tier)).toEqual(['haiku', 'opus', 'opus', 'opus', 'opus'])
  expect(choose('normal', loaded)).toEqual({ tier: 'opus', reason: 'normal, Opus already loaded' })
  expect(choose('normal', { ...loaded, previous: 'sonnet' }).tier).toBe('sonnet')
})
test('helpers', () => {
  expect([moveUp('haiku', false), moveUp('haiku', true), moveUp('sonnet', false), moveUp('opus', false)]).toEqual(['sonnet', 'opus', 'opus', 'opus'])
  expect([tierOf('claude-haiku-5-5'), tierOf('claude-opus-5-6[1m]'), tierOf('claude-fable-5-2')]).toEqual(['haiku', 'opus', null])
  expect([parseLabel(' Normal-or-Complex\n'), parseLabel('small, I think')]).toEqual(['normal-or-complex', undefined])
})
test('a go-ahead is short: a longer message that starts with yes is rated', () => {
  expect(decide({ ...base, text: 'yes and also build a login page with google' })).toEqual({ rate: true, floor: null })
  expect(decide({ ...base, text: 'Yes, please!' })).toEqual({ tier: 'sonnet', reason: 'same task' })
})
test('a structured rating is read, and the rating prompt is cut to size', () => {
  expect([parseLabel('{"label":"complex"}'), parseLabel('{"label":"huge"}'), parseLabel('{')]).toEqual(['complex', undefined, undefined])
  const prompt = ratingPrompt('q'.repeat(5_000), `${'a'.repeat(500)}${'b'.repeat(1_000)}`)
  expect([prompt.split('q').length - 1 >= 4_000, prompt.includes('q'.repeat(4_001)), prompt.includes('ab'), prompt.includes('b'.repeat(1_000))])
    .toEqual([true, false, false, true])
})

test('a long message is rated by its start and its end', () => {
  const prompt = ratingPrompt(`START ${'log line\n'.repeat(5_000)} now redesign the login END`, '')
  expect([prompt.includes('START'), prompt.includes('now redesign the login END'), prompt.length < 4_200]).toEqual([true, true, true])
  expect(ratingPrompt('short', '')).toContain('<request>\nshort\n</request>')
})
