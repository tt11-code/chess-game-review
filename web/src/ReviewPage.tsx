import { useEffect, useRef, useState } from 'react'
import { Chessboard } from 'react-chessboard'
import { pieces } from './pieces'
import { api, messageOf, type Color, type Label, type Review, type ReviewState } from './api'

export const LABELS: Record<Label, [name: string, icon: string]> = {
  brilliant: ['Brilliant', '!!'],
  great: ['Great', '!'],
  best: ['Best', '★'],
  excellent: ['Excellent', '✦'],
  good: ['Good', '✓'],
  book: ['Book', '≡'],
  forced: ['Forced', '→'],
  inaccuracy: ['Inaccuracy', '?!'],
  mistake: ['Mistake', '?'],
  miss: ['Miss', '×'],
  blunder: ['Blunder', '??'],
}
const LABEL_ORDER = Object.keys(LABELS) as Label[]
const ON_GRAPH: Label[] = ['brilliant', 'great', 'inaccuracy', 'mistake', 'miss', 'blunder']
const COLORS: Color[] = ['white', 'black']

export const Icon = ({ label }: { label: Label }) => (
  <span className={`icon ${label}`} role="img" aria-label={LABELS[label][0]} title={LABELS[label][0]}>
    {LABELS[label][1]}
  </span>
)

const HIGHLIGHT = { backgroundColor: 'color-mix(in srgb, var(--label) 60%, transparent)' }
/** The look every board shares. */
export const BOARD = {
  allowDragging: false,
  allowDrawingArrows: false,
  pieces,
  boardStyle: { borderRadius: 5, overflow: 'hidden' },
  darkSquareStyle: { backgroundColor: '#739552' },
  lightSquareStyle: { backgroundColor: '#ebecd0' },
}
export const moveHighlight = (uci: string) => ({ [uci.slice(0, 2)]: HIGHLIGHT, [uci.slice(2, 4)]: HIGHLIGHT })

/** The move's label, on the corner of the square it went to. */
export function Badge({ label, uci, flipped }: { label: Label; uci: string; flipped: boolean }) {
  const file = uci.charCodeAt(2) - 97
  const rank = Number(uci[3]) - 1
  return (
    <div className="badge" style={{
      left: `${(flipped ? 8 - file : file + 1) * 12.5}%`,
      top: `${(flipped ? rank : 7 - rank) * 12.5}%`,
    }}><Icon label={label} /></div>
  )
}

/** Only the brilliants on the stats page link to a move. */
const Back = ({ ply }: { ply?: number }) => (ply === undefined ? <a href="#/">← All games</a> : <a href="#/stats">← Stats</a>)

const score = (n: number | null | undefined) => (n == null ? '–' : n.toFixed(1))

function clockText(seconds: number | null | undefined) {
  if (seconds == null) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor(seconds / 60) % 60
  return `${hours ? `${hours}:${pad(minutes)}` : minutes}:${pad(Math.floor(seconds) % 60)}`
}

export function ReviewPage({ id, ply }: { id: string; ply?: number }) {
  const [state, setState] = useState<ReviewState>({})
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>
    let stopped = false
    async function poll() {
      try {
        const next = await api<ReviewState>(`reviews/${id}`)
        if (stopped) return
        setState(next)
        if (!next.review) timer = setTimeout(poll, 700)
      } catch (e) {
        if (!stopped) setError(messageOf(e))
      }
    }
    poll()
    return () => { stopped = true; clearTimeout(timer) }
  }, [id, attempt])

  if (state.review) return <Viewer review={state.review} start={ply} />
  const { done, total } = state.progress ?? { done: 0, total: 0 }
  return (
    <main className="waiting">
      <Back ply={ply} />
      {error ? (
        <>
          <p className="error" role="alert">{error}</p>
          <button className="primary" onClick={() => { setError(''); setAttempt(attempt + 1) }}>Try again</button>
        </>
      ) : (
        <>
          <h1>{total ? 'Analysing the game' : 'Waiting to start'}</h1>
          <progress aria-label="Analysis progress" value={total ? done : undefined} max={total || undefined} />
          <p>{total ? `${done} of ${total} positions` : 'This usually takes about a minute.'}</p>
        </>
      )}
    </main>
  )
}

function Viewer({ review, start }: { review: Review; start?: number }) {
  const { plies } = review
  const [ply, setPly] = useState(Math.min(start ?? 0, plies.length)) // 0 is the starting position, n is after move n
  const [lineStep, setLineStep] = useState<number | null>(null) // place in the engine's line, if playing it
  const [flipped, setFlipped] = useState(review.black.toLowerCase() === review.username?.toLowerCase())
  const [arrow, setArrow] = useState(localStorage.getItem('arrow') !== 'off')
  const moveList = useRef<HTMLOListElement>(null)

  const current = plies[ply - 1]
  const inLine = lineStep === null ? undefined : current?.line[lineStep]
  const shown = inLine ?? current
  // The engine's line starts before the move, so it keeps that position's evaluation.
  const scored = inLine ? plies[ply - 2] : current
  const white = scored?.white ?? review.startWhite
  const evalText = scored?.eval ?? review.startEval

  const go = (n: number) => {
    setPly(Math.max(0, Math.min(plies.length, n)))
    setLineStep(null)
  }
  const step = (by: number) => {
    if (lineStep === null || !current) return go(ply + by)
    const next = lineStep + by
    setLineStep(next < 0 ? null : Math.min(next, current.line.length - 1))
  }

  const toggleBest = () => setLineStep(inLine ? null : 0)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target instanceof HTMLInputElement && e.target.type === 'range') || e.ctrlKey || e.altKey || e.metaKey) return
      if (e.key === 'ArrowLeft') step(-1)
      else if (e.key === 'ArrowRight') step(1)
      else if (e.key === 'Home') go(0)
      else if (e.key === 'End') go(plies.length)
      else if (e.key === 'b' && (inLine || missedBest)) toggleBest()
      else if (e.key === 'Escape') setLineStep(null)
      else return
      e.preventDefault()
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  })

  useEffect(() => {
    const list = moveList.current
    const active = list?.querySelector<HTMLElement>('[aria-current]')
    if (list) list.scrollTop = active ? active.offsetTop - list.clientHeight / 2 : 0
  }, [ply])

  const best = current?.line[0]
  const missedBest = best && best.uci !== current.uci

  const player = (color: Color) => (
    <div className="player">
      <span><i className={`chip ${color}`} />{review[color]} <small>{review[`${color}Elo`]}</small></span>
      <span className="clock">{clockText(plies.slice(0, ply).findLast((p) => p.color === color)?.clock)}</span>
    </div>
  )

  const rows = Map.groupBy(plies.map((p, i) => ({ ...p, n: i + 1 })), (p) => p.number)

  return (
    <main className="review">
      <div className="board-side">
        <div className={`evalbar ${flipped ? 'flipped' : ''}`} role="img" aria-label={`Evaluation ${evalText}`}>
          <div style={{ height: `${white * 100}%` }} />
          <span className={white >= 0.5 ? 'white' : 'black'}>{evalText}</span>
        </div>
        <div className="board-column">
          {player(flipped ? 'white' : 'black')}
          <div className={`board ${inLine ? 'best' : current?.label ?? ''}`}>
            <Chessboard options={{
              ...BOARD,
              id: 'review',
              position: shown?.fen ?? review.startFen,
              boardOrientation: flipped ? 'black' : 'white',
              animationDurationInMs: 150,
              darkSquareNotationStyle: { color: '#ebecd0', fontWeight: 700 },
              lightSquareNotationStyle: { color: '#5d7a41', fontWeight: 700 },
              squareStyles: shown ? moveHighlight(shown.uci) : {},
              arrows: arrow && missedBest && !inLine
                ? [{ startSquare: best.uci.slice(0, 2), endSquare: best.uci.slice(2, 4), color: '#3f7d0f' }] : [],
            }} />
            {current && !inLine && <Badge label={current.label} uci={current.uci} flipped={flipped} />}
          </div>
          {player(flipped ? 'black' : 'white')}
          <div className="controls">
            <button onClick={() => go(0)} aria-label="Go to start">«</button>
            <button onClick={() => step(-1)} aria-label="Previous move">‹</button>
            <button onClick={() => step(1)} aria-label="Next move">›</button>
            <button onClick={() => go(plies.length)} aria-label="Go to end">»</button>
            <label>
              <input type="checkbox" checked={arrow} onChange={(e) => {
                setArrow(e.target.checked)
                localStorage.setItem('arrow', e.target.checked ? 'on' : 'off')
              }} />
              Best-move arrow
            </label>
            <button onClick={() => setFlipped(!flipped)}>Flip board</button>
          </div>
        </div>
      </div>

      <div className="panel">
        <header>
          <Back ply={start} />
          <span>{review.termination ?? review.result}</span>
        </header>

        <section className="card" aria-live="polite">
          {current ? (
            <>
              <h2>
                <Icon label={current.label} />
                {current.number}{current.color === 'white' ? '.' : '…'} {current.san}
                <span className={`label ${current.label}`}>{LABELS[current.label][0]}</span>
                <span className="eval">{current.eval}</span>
              </h2>
              {current.text && <p>{current.text}</p>}
              <p className="line">
                Engine line:{' '}
                {current.line.map((s, i) => (
                  <button key={i} aria-pressed={i === lineStep} onClick={() => setLineStep(i)}>{s.san}</button>
                ))}
              </p>
              {(inLine || missedBest) && (
                <button className="show-best" onClick={toggleBest}>
                  {inLine ? 'Back to the game' : `Show best move: ${best?.san}`}
                </button>
              )}
            </>
          ) : (
            <>
              <h2>{review.opening ?? 'Starting position'}</h2>
              <p>Use the arrow keys, the graph or the move list to step through the game.</p>
            </>
          )}
        </section>

        <div className="graph">
          <svg viewBox={`0 0 ${plies.length} 1`} preserveAspectRatio="none" aria-hidden="true">
            <polygon points={['0,1', `0,${1 - review.startWhite}`,
              ...plies.map((p, i) => `${i + 1},${1 - p.white}`), `${plies.length},1`].join(' ')} />
          </svg>
          <div className="middle" />
          <div className="cursor" style={{ left: `${(ply / plies.length) * 100}%` }} />
          {plies.map((p, i) => ON_GRAPH.includes(p.label) && (
            <i key={i} className={`dot ${p.label}`}
              style={{ left: `${((i + 1) / plies.length) * 100}%`, top: `${(1 - p.white) * 100}%` }} />
          ))}
          <input type="range" min={0} max={plies.length} value={ply} aria-label="Move, on the evaluation graph"
            aria-valuetext={current ? `${current.san}, ${LABELS[current.label][0]}, ${current.eval}` : 'Start'}
            onChange={(e) => go(Number(e.target.value))} />
        </div>

        <ol className="moves" ref={moveList}>
          {[...rows].map(([number, pair]) => (
            <li key={number}>
              <span>{number}.</span>
              {COLORS.map((color) => {
                const p = pair.find((x) => x.color === color)
                return p ? (
                  <button key={color} aria-current={p.n === ply || undefined} onClick={() => go(p.n)}>
                    <Icon label={p.label} />{p.san}
                  </button>
                ) : <span key={color} />
              })}
            </li>
          ))}
        </ol>

        <section>
          <h2>Key moments</h2>
          {!review.keyMoments.length && <p>No big swings in this game.</p>}
          <div className="moments">
            {review.keyMoments.map((i) => {
              const p = plies[i]!
              return (
                <button key={i} onClick={() => go(i + 1)}>
                  <Icon label={p.label} />{p.number}{p.color === 'white' ? '.' : '…'} {p.san}
                </button>
              )
            })}
          </div>
        </section>

        <table>
          <thead>
            <tr><th scope="col">Accuracy</th>{COLORS.map((c) => <th key={c} scope="col">{review[c]}</th>)}</tr>
          </thead>
          <tbody>
            <tr className="total">
              <th scope="row">This review</th>
              {COLORS.map((c) => <td key={c}><b className={c}>{score(review.accuracy[c])}</b></td>)}
            </tr>
            {review.chesscomAccuracy && (
              <tr>
                <th scope="row">chess.com</th>
                {COLORS.map((c) => <td key={c}>{score(review.chesscomAccuracy?.[c])}</td>)}
              </tr>
            )}
            {['opening', 'middlegame', 'endgame'].filter((name) => review.phases[name]).map((name) => (
              <tr key={name}>
                <th scope="row" className="phase">{name}</th>
                {COLORS.map((c) => <td key={c}>{score(review.phases[name]?.[c])}</td>)}
              </tr>
            ))}
            {LABEL_ORDER.map((label, i) => (
              <tr key={label} className={i ? '' : 'first'}>
                <th scope="row"><Icon label={label} />{LABELS[label][0]}</th>
                {COLORS.map((c) => (
                  <td key={c}>{plies.filter((p) => p.label === label && p.color === c).length}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </main>
  )
}
