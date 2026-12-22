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

export type SavedGame = Summary & { id: string; reviewed: boolean }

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
    throw new Error('The Game Review server is not running. Start it again, then retry.')
  }
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.error ?? `Something went wrong (${response.status}).`)
  return data
}

export const messageOf = (e: unknown) => (e instanceof Error ? e.message : String(e))
