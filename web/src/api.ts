export type Color = 'white' | 'black'
export type Label =
  | 'brilliant' | 'great' | 'best' | 'excellent' | 'good' | 'book' | 'forced'
  | 'inaccuracy' | 'mistake' | 'miss' | 'blunder'
export type Accuracy = Record<Color, number | null>
export type Step = { san: string; uci: string; fen: string }

export type Ply = Step & {
  label: Label
  number: number
  color: Color
  phase: string
  white: number
  eval: string
  clock: number | null
  line: Step[]
  text: string
}

export type Summary = {
  white: string
  black: string
  whiteElo: string | null
  blackElo: string | null
  result: string
  date: string
  timeControl: string | null
  termination: string | null
}

export type SavedGame = Summary & { id: string; reviewed: boolean; accuracy: Accuracy | null }

export type ListedGame = SavedGame & {
  pgn: string
  supported: boolean
  rules: string
  timeClass: string
  accuracies: Accuracy | null
}

export type Review = Summary & {
  startFen: string
  startWhite: number
  startEval: string
  opening: string | null
  accuracy: Accuracy
  phases: Record<string, Accuracy>
  keyMoments: number[]
  plies: Ply[]
  username: string | null
  chesscomAccuracy: Accuracy | null
}

export type Point = {
  id: string; date: string; opponent: string; result: string; color: Color; value: number
}
export type Brilliant = {
  id: string; date: string; opponent: string; result: string; color: Color
  ply: number; number: number; san: string; uci: string; fen: string
}
export type Group = { name: string; games: number; wins: number; accuracy: number | null; reviewed: number }
export type Trends = {
  games: number
  wins: number
  reviewed: number
  counted: number
  recent: number | null
  recentGames: number
  before: number | null
  beforeGames: number
  change: 'up' | 'down' | 'same' | 'unknown'
  accuracy: Point[]
  accuracyLine: (number | null)[]
  rating: Point[]
  labels: { label: Label; recent: number | null; before: number | null; line: (number | null)[] }[]
  brilliants: Brilliant[]
  phases: { name: string; accuracy: number; games: number }[]
  colors: Group[]
  openings: Group[]
}
export type TimeClass = 'blitz' | 'rapid'

export type Bulk = { total: number; left: number; failed: number }

export type ReviewState = { review?: Review; progress?: { done: number; total: number } }

export async function api<T>(path: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api/${path}`, body === undefined ? undefined : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  } catch {
    throw new Error('Game Review has stopped. Close it and open it again.')
  }
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.error ?? `Something went wrong (${response.status}).`)
  return data
}

/** The colour class for a number: good, alright or bad. Judged as displayed, so a shown 75 is never coloured as 74.6. */
export const tier = (shown: number, good: number, alright: number) =>
  shown >= good ? 'high' : shown >= alright ? 'middle' : 'low'
export const accuracyTier = (accuracy: number) => tier(Math.round(accuracy), 75, 55)

export const messageOf = (e: unknown) => (e instanceof Error ? e.message : String(e))
