export type RateLimit = { kind: string; percentUsed: number }

export type Hud = {
  model: string
  sessionId: string
  cwd: string
  startedAt: number
  contextTokens: number | null
  contextWindow: number
  contextPercent: number | null
  costUsd: number | null
  rateLimits: RateLimit[]
  inputTokens: number
  outputTokens: number
  cacheReadTokens: number
  cacheWriteTokens: number
  turns: number
  toolCalls: number
  lastTurnMs: number | null
  isWorking: boolean
}

/** How often each tool and skill has been used across letscode-cli sessions, plus what is available now. */
export type Usage = {
  tools: Record<string, number>
  skills: Record<string, number>
}

/** A file the session read or wrote, newest first: `running` while the tool runs. */
export type FileActivity = {
  path: string
  action: 'read' | 'write'
  status: 'running' | 'done' | 'failed'
  at: number
}

/** One Bash command the model ran this session, newest first. */
export type CommandRun = {
  id: string
  command: string
  description: string
  status: 'running' | 'done' | 'failed'
  /** Why it failed or how it ended unusually: exit code, denied, interrupted, backgrounded. */
  note: string | null
  startedAt: number
  elapsedMs: number | null
}

/** One finished main-loop turn for the History tab, newest first. */
export type TurnRecord = {
  at: number
  durationMs: number
  toolCalls: number
  outputTokens: number
  reason: string
}

/** How the main chat's model is being chosen, and why the last one was picked. A null tier is the session's own model. */
export type RouteView = { effort?: string; mode: 'auto' | 'forced'; tier: 'haiku' | 'sonnet' | 'opus' | null; reason: string }

export type HudTab = 'overview' | 'metrics' | 'files' | 'commands' | 'history'

declare module 'claude-code' {
  interface PluginState {
    'letscode-cli-hud': {
      hud: Hud | null
      usage: Usage | null
      files: FileActivity[]
      commands: CommandRun[]
      turns: TurnRecord[]
      tab: HudTab
      cmdScroll: number
      route: RouteView
    }
  }
}
