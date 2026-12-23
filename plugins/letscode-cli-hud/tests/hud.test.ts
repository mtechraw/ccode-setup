import { expect, mock, test } from 'claude-code/testing'

import {
  byFrequency, clockTime, commandOutcome, compact, fileTouch, formatDuration, levelColor, meter, oneLine, relativeTo, splitPath, touchFile,
} from '../hooks/register'
import { engine } from './engine'

const USAGE = {
  startedAt: 0,
  context: { tokens: 84_000, window: 200_000, percent: 42 },
  rateLimits: [{ kind: 'five_hour', percentUsed: 23.5 }],
  cost: { usd: 1.234 },
}

const PROPS: any = {
  title: 'letscode', isFocused: false, bodyColumns: 60, placement: 'dock' as const,
  scroll: { top: 0, bodyRows: 60, contentRows: 60 }, view: {},
}

test('formats token counts, durations, times and colours', () => {
  expect(compact(950)).toBe('950')
  expect(compact(84_000)).toBe('84.0k')
  expect(compact(1_250_000)).toBe('1.3M')
  expect(compact(null)).toBe('–')
  expect(meter(50, 10)).toBe('█████░░░░░')
  expect(formatDuration(850)).toBe('850ms')
  expect(formatDuration(2_340)).toBe('2.3s')
  expect(formatDuration(65_000)).toBe('1m 05s')
  expect(formatDuration(null)).toBe('–')
  expect(clockTime(0)).toBe('–')
  expect(clockTime(new Date(2026, 0, 1, 9, 5, 7).getTime())).toBe('09:05:07')
  expect(levelColor(10)).toBe('#0dbc79')
  expect(levelColor(65)).toBe('#e5a93e')
  expect(levelColor(90)).toBe('#dc2626')
})

test('classifies file tools and keeps newest first', () => {
  expect(fileTouch('Read', { file_path: '/a.ts' })).toEqual({ path: '/a.ts', action: 'read' })
  expect(fileTouch('Edit', { file_path: '/b.ts' })).toEqual({ path: '/b.ts', action: 'write' })
  expect(fileTouch('NotebookEdit', { notebook_path: '/c.ipynb' })).toEqual({ path: '/c.ipynb', action: 'write' })
  expect(fileTouch('Bash', { command: 'ls' })).toBeNull()
  const list = touchFile([{ path: '/a', action: 'read', status: 'done', at: 1 }, { path: '/b', action: 'read', status: 'done', at: 2 }],
    { path: '/b', action: 'write', status: 'running', at: 3 })
  expect(list.map(f => `${f.path}:${f.action}:${f.status}`)).toEqual(['/b:write:running', '/a:read:done'])
})

test('classifies how a command ended', () => {
  expect(oneLine('npm   test\n  && ls')).toBe('npm test && ls')
  expect(commandOutcome({ deny: 'no' })).toEqual({ status: 'failed', note: 'denied' })
  expect(commandOutcome({ isError: true, text: 'Exit code 2\nboom' })).toEqual({ status: 'failed', note: 'exit 2' })
  expect(commandOutcome({ isError: true, text: 'boom' })).toEqual({ status: 'failed', note: 'error' })
  expect(commandOutcome({ result: { stdout: '', stderr: '', interrupted: true } })).toEqual({ status: 'failed', note: 'interrupted' })
  expect(commandOutcome({ result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: 'b1' } })).toEqual({ status: 'done', note: 'background' })
  expect(commandOutcome({ result: { stdout: 'ok', stderr: '', interrupted: false } })).toEqual({ status: 'done', note: null })
})

test('shortens paths', () => {
  expect(relativeTo('/repo', '/repo/src/a.ts')).toBe('src/a.ts')
  expect(relativeTo('/repo', '/other/a.ts')).toBe('/other/a.ts')
  expect(splitPath('/repo', '/repo/src/deep/a.ts')).toEqual(['src/deep', 'a.ts'])
  expect(splitPath('/repo', '/repo/a.ts')).toEqual(['.', 'a.ts'])
  expect(splitPath('/repo', '/tmp/x/hello.txt')).toEqual(['/tmp/x', 'hello.txt'])
})

test('orders this session\'s skills and tools by use, unused left out', () => {
  expect(byFrequency({ Bash: 9, Read: 3, Gone: 1, Edit: 0 })).toEqual([['Bash', 9], ['Read', 3], ['Gone', 1]])
  expect(byFrequency({})).toEqual([])
})

for (const isLetscodeCli of [true, false]) {
  test(`panel is ${isLetscodeCli ? 'shown' : 'hidden'} when LETSCODE_CLI_HUD is ${isLetscodeCli ? 'set' : 'unset'}`, async ($, on) => {
    mock.env(on, isLetscodeCli ? { LETSCODE_CLI_HUD: '1' } : {})
    mock.store(on, { 'usage-counts': { tools: { Bash: 12, Read: 4 }, skills: { simplify: 2 } } })
    mock.clock(on, { now: new Date(2026, 0, 1, 9, 0, 0).getTime() })
    on('tool.list', () => ({ value: [{ name: 'Read', description: '', mcp: false }, { name: 'Bash', description: '', mcp: false }] }))
    on('command.list', () => ({ value: [{ name: 'simplify', description: '', source: 'plugin' }, { name: 'help', description: '', source: 'builtin' }] }))
    on('session.model', () => ({ value: 'claude-opus-5-5' }))
    on('session.usage', () => ({ value: USAGE }))
    on('session.id', () => ({ value: 'abcdef1234567890' }))
    on('session.cwd', () => ({ value: '/repo' }))
    on('session.start', ($, e) => ({ cwd: e.cwd }))
    on('tool.call', ($, e) => e.tool === 'Bash'
      ? (e.command.includes('false') ? { result: { stdout: '', stderr: '', interrupted: false }, text: 'Exit code 1', isError: true } : { result: { stdout: 'ok', stderr: '', interrupted: false }, text: 'ok' })
      : { result: { type: 'text', file: { filePath: '/repo/src/app.ts', content: 'x', numLines: 1, startLine: 1, totalLines: 1 } }, text: 'x' })
    on('ui.open', () => ({ value: { isPlaced: true } }))
    on('ui.render', ($, e) => {
      const { Text } = $.ui.resolve(e)
      return h(Text, {}, 'engine default')
    })

    await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
    const ui = await $.ui.mount({ plugin: 'letscode-cli-hud', surface: 'terminal', component: 'Pane', requestId: 'letscode-cli-hud', props: PROPS })

    if (!isLetscodeCli) {
      expect(await ui.find({ text: 'claude-opus-5-5' })).toBeUndefined()
      expect(await ui.find({ text: 'loading…' })).toBeDefined()
      return
    }

    // Overview: header, context, usage ranking, files, timeline, signature.
    expect(await ui.find({ text: 'claude-opus-5-5' })).toBeDefined()
    expect(await ui.find({ text: '42.0%' })).toBeDefined()
    expect(await ui.find({ text: '$1.23' })).toBeDefined()
    expect(await ui.find({ text: '23.5%' })).toBeDefined()
    // Counts saved by an earlier session are ignored: a fresh session starts empty.
    expect(await ui.find({ text: 'No skills used yet' })).toBeDefined()
    expect(await ui.find({ text: 'No tools used yet' })).toBeDefined()
    expect(await ui.find({ key: 'tool:Bash' })).toBeUndefined()
    expect(await ui.find({ text: 'No file changes yet' })).toBeDefined()
    expect(await ui.find({ text: 'letscode HUD · by Mukesh Rawat' })).toBeDefined()

    await $.tool.call({ tool: 'Read', file_path: '/repo/src/app.ts' })
    await $.tool.call({ tool: 'Skill', skill: 'simplify' })
    expect(await ui.find({ key: 'tool:Read' })).toBeDefined()
    expect(await ui.find({ key: 'skill:simplify' })).toBeDefined()
    expect(await ui.find({ text: 'No skills used yet' })).toBeUndefined()
    expect(await ui.find({ text: 'No tools used yet' })).toBeUndefined()
    expect(await ui.find({ text: 'app.ts' })).toBeDefined()
    expect(await ui.find({ text: '✔ read' })).toBeDefined()
    expect(await ui.find({ text: 'src' })).toBeDefined()

    // Each tab shows its own section.
    await ui.press({ key: 'tab:metrics' })
    expect(await ui.find({ text: '▤ Token Usage' })).toBeDefined()
    expect(await ui.find({ text: '$1.2340' })).toBeDefined()
    expect(await ui.find({ text: 'File changes' })).toBeDefined()

    await $.tool.call({ tool: 'Bash', command: 'npm  test', description: 'Run tests' })
    await $.tool.call({ tool: 'Bash', command: 'false' })
    await ui.press({ key: 'tab:commands' })
    expect(await ui.find({ text: '$ Commands' })).toBeDefined()
    expect(await ui.find({ text: 'npm test' })).toBeDefined()
    expect(await ui.find({ text: 'false' })).toBeDefined()
    expect(await ui.find({ text: /failed · exit 1/ })).toBeDefined()
    expect(await ui.find({ text: /^ok · / })).toBeDefined()

    // The commands sit in one fixed-height box that scrolls a command at a time.
    expect(await ui.find({ key: 'cmd-window' })).toBeDefined()
    expect(await ui.find({ text: 'from #1 of 2' })).toBeDefined()
    await ui.press({ key: 'cmd-older' })
    expect(await ui.find({ text: 'from #2 of 2' })).toBeDefined()
    expect(await ui.find({ text: 'false' })).toBeUndefined()
    expect(await ui.find({ text: 'npm test' })).toBeDefined()
    await ui.press({ key: 'cmd-older' })
    expect(await ui.find({ text: 'from #2 of 2' })).toBeDefined()
    await ui.press({ key: 'cmd-newer' })
    expect(await ui.find({ text: 'false' })).toBeDefined()

    await ui.press({ key: 'tab:history' })
    expect(await ui.find({ text: '● Active Session' })).toBeDefined()
    expect(await ui.find({ text: 'abcdef12' })).toBeDefined()

    await ui.press({ key: 'tab:files' })
    expect(await ui.find({ text: '✎ Files' })).toBeDefined()
    expect(await ui.find({ text: '$ Commands' })).toBeUndefined()
  })
}

test('the dashboard stays closed until /hud, which opens and closes it', async ($, on) => {
  const e = engine($, on, { env: { LETSCODE_CLI_COLS: '150' } })
  await e.start()
  expect(e.world.panes).toEqual([])
  await $.command.run({ command: 'hud', args: '' } as any)
  expect(e.world.panes).toEqual([{ id: 'letscode-cli-hud', columns: 60 }])
  await $.command.run({ command: 'hud', args: '' } as any)
  expect(e.world.panes).toEqual([])
})

test('the dashboard names the model that answered, not the /model setting', async ($, on) => {
  const e = engine($, on)
  await e.start()
  await e.ask('hi')
  const ui = await $.ui.mount({ plugin: 'letscode-cli-hud', surface: 'terminal', component: 'Pane', requestId: 'letscode-cli-hud', props: PROPS })
  expect(await ui.find({ text: 'claude-haiku-5-5' })).toBeDefined()
  expect(await ui.find({ text: 'claude-opus-5-6' })).toBeUndefined()
})
