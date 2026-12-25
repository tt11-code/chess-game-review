import { useEffect, useRef, useState, type PointerEvent } from 'react'
import { Chessboard } from 'react-chessboard'
import { accuracyTier, api, messageOf, tier, type Brilliant, type Group, type Label, type Point, type TimeClass, type Trends } from './api'
import { Badge, BOARD, Icon, LABELS, moveHighlight } from './ReviewPage'

const RANGES = [[30, '30 days'], [90, '90 days'], [0, 'All time']] as const
// Per 40 moves. Good is about how often players rated 1100 and up do it in the games we analysed.
const FEWER_IS_BETTER: Partial<Record<Label, [good: number, alright: number]>> = {
  blunder: [1.4, 2.5], mistake: [1.2, 2.2], miss: [0.5, 1.2],
}
const FIRST_BRILLIANTS = 6
const HEIGHT = 220
const EDGE = { left: 38, right: 46, top: 12, bottom: 26 }

const day = (date: string, year = false) => new Date(`${date}T12:00`).toLocaleDateString(undefined, {
  day: 'numeric', month: 'short', ...(year && { year: 'numeric' }),
})
const percent = (part: number, whole: number) => `${Math.round((100 * part) / whole)}%`
const winTier = (g: { wins: number; games: number }) => tier(Math.round((100 * g.wins) / g.games), 55, 45)
function labelTier(label: Label, rate: number | null) {
  const limits = FEWER_IS_BETTER[label]
  return limits && rate !== null ? tier(-rate, -limits[0], -limits[1]) : undefined
}
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

function linePath(line: (number | null)[], x: (i: number) => number, y: (v: number) => number) {
  return line.flatMap((v, i) => (v === null ? [] : [`${x(i).toFixed(1)},${y(v).toFixed(1)}`])).join(' ')
}

/** With dots, each point is a dot that opens its game. Without, the line runs through the points. */
function Chart({ name, points, line, range, step, dots }: {
  name: string; points: Point[]; line: (number | null)[]; range: [number, number]; step: number; dots?: boolean
}) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(800)
  const [hovered, setHovered] = useState<number | null>(null)
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => entry && setWidth(entry.contentRect.width))
    observer.observe(box.current!)
    return () => observer.disconnect()
  }, [])

  const [low, high] = range
  const x = (i: number) => EDGE.left + (points.length < 2 ? 0.5 : i / (points.length - 1)) * (width - EDGE.left - EDGE.right)
  const y = (v: number) => EDGE.top + ((high - v) / (high - low)) * (HEIGHT - EDGE.top - EDGE.bottom)
  const ticks = Array.from({ length: Math.floor((high - low) / step) + 1 }, (_, i) => low + i * step)
  const end = line.at(-1)
  const dates = [...new Set((width < 500 ? [0, 0.5, 1] : [0, 0.25, 0.5, 0.75, 1]).map((part) => Math.round(part * (points.length - 1))))]
  const manyYears = points[0]!.date.slice(0, 4) !== points.at(-1)!.date.slice(0, 4)

  function onPointerMove(e: PointerEvent) {
    const area = box.current!.getBoundingClientRect()
    const distance = (p: Point, i: number) =>
      Math.hypot(x(i) - (e.clientX - area.left), dots ? y(p.value) - (e.clientY - area.top) : 0)
    let nearest = 0
    points.forEach((p, i) => { if (distance(p, i) < distance(points[nearest]!, nearest)) nearest = i })
    setHovered(dots && distance(points[nearest]!, nearest) > 24 ? null : nearest)
  }

  const shown = hovered === null ? undefined : points[hovered]
  return (
    <div className="chart" ref={box} onPointerMove={onPointerMove} onPointerLeave={() => setHovered(null)}
      style={{ cursor: dots && shown ? 'pointer' : undefined }}
      onClick={() => { if (dots && shown) location.hash = `/review/${shown.id}` }}>
      <svg width={width} height={HEIGHT} role="img"
        aria-label={`${name} over ${plural(points.length, 'game')}, from ${day(points[0]!.date, true)} to ${day(points.at(-1)!.date, true)}`}>
        {ticks.map((t) => (
          <g key={t}>
            <line className="grid" x1={EDGE.left} x2={width - EDGE.right} y1={y(t)} y2={y(t)} />
            <text x={EDGE.left - 8} y={y(t) + 4} textAnchor="end">{t}</text>
          </g>
        ))}
        {dates.map((i, n) => (
          <text key={i} x={x(i)} y={HEIGHT - 4}
            textAnchor={points.length < 2 ? 'middle' : n === 0 ? 'start' : n === dates.length - 1 ? 'end' : 'middle'}>
            {day(points[i]!.date, manyYears)}
          </text>
        ))}
        {dots && points.map((p, i) => <circle key={p.id} className="dot" cx={x(i)} cy={y(p.value)} r="4" />)}
        <polyline className="trend" points={linePath(line, x, y)} />
        {end != null && (
          <>
            <circle className="mark" cx={x(line.length - 1)} cy={y(end)} r="5" />
            <text className="value" x={x(line.length - 1) + 10} y={y(end) + 5}>{Math.round(end)}</text>
          </>
        )}
        {shown && <circle className="mark hovered" cx={x(hovered!)} cy={y(shown.value)} r="6" />}
      </svg>
      {shown && (
        <div className="tip" style={{
          left: Math.max(90, Math.min(width - 90, x(hovered!))), top: y(shown.value),
          transform: `translate(-50%, ${y(shown.value) > 90 ? 'calc(-100% - 12px)' : '14px'})`,
        }}>
          <b>{Math.round(shown.value)}</b> {shown.result} as {shown.color}
          <small>vs {shown.opponent}<br />{day(shown.date, true)}</small>
        </div>
      )}
    </div>
  )
}

function Spark({ line }: { line: (number | null)[] }) {
  const top = Math.max(...line.map((v) => v ?? 0)) || 1
  const points = linePath(line, (i) => 2 + (i / Math.max(1, line.length - 1)) * 136, (v) => 30 - (v / top) * 26)
  return <svg className="spark" width="140" height="34" aria-hidden="true"><polyline className="trend" points={points} /></svg>
}

const Groups = ({ rows, first }: { rows: Group[]; first: string }) => (
  <table>
    <thead><tr><th scope="col">{first}</th><th scope="col">Games</th><th scope="col">Won</th><th scope="col">Accuracy</th></tr></thead>
    <tbody>
      {rows.map((g) => (
        <tr key={g.name}>
          <th scope="row">
            {(g.name === 'white' || g.name === 'black') && <i className={`chip ${g.name}`} />}
            <span className="phase">{g.name}</span>
          </th>
          <td>{g.games}</td>
          <td><b className={winTier(g)}>{percent(g.wins, g.games)}</b></td>
          <td title={`From ${plural(g.reviewed, 'reviewed game')}`}>
            {g.accuracy === null ? '–' : <b className={accuracyTier(g.accuracy)}>{Math.round(g.accuracy)}</b>}
          </td>
        </tr>
      ))}
    </tbody>
  </table>
)

function Brilliants({ moves }: { moves: Brilliant[] }) {
  const [all, setAll] = useState(false)
  return (
    <section className="box">
      <h2>Your brilliant moves</h2>
      <p>{moves.length ? 'Newest first. Click one to open the game at that move.' : 'None in your reviewed games from this period.'}</p>
      <div className="brilliants">
        {(all ? moves : moves.slice(0, FIRST_BRILLIANTS)).map((b) => (
          <a key={`${b.id}/${b.ply}`} href={`#/review/${b.id}/${b.ply}`}>
            <div className="board brilliant" inert>
              <Chessboard options={{
                ...BOARD, id: `${b.id}-${b.ply}`, position: b.fen, boardOrientation: b.color,
                showNotation: false, squareStyles: moveHighlight(b.uci),
              }} />
              <Badge label="brilliant" uci={b.uci} flipped={b.color === 'black'} />
            </div>
            <b>{b.number}{b.color === 'white' ? '.' : '…'} {b.san}</b>
            <span>{b.result} vs {b.opponent}</span>
            <small>{day(b.date, true)}</small>
          </a>
        ))}
      </div>
      {!all && moves.length > FIRST_BRILLIANTS && <button onClick={() => setAll(true)}>Show all {moves.length}</button>}
    </section>
  )
}

function changeText(t: Trends) {
  if (t.recent === null) return 'Review some games to see this'
  if (t.change === 'unknown' || t.before === null) return 'Too few games to compare yet'
  const was = `Was ${Math.round(t.before)} in the ${t.beforeGames} before.`
  if (t.change === 'same') return `${was} No clear change`
  return `${was} ${t.change === 'up' ? 'Clearly better' : 'Clearly worse'}`
}

function Report({ t, name }: { t: Trends; name: TimeClass }) {
  const ratings = t.rating.map((p) => p.value)
  const back = Math.min(20, ratings.length - 1)
  const moved = ratings.length ? ratings.at(-1)! - ratings.at(-1 - back)! : 0
  const lowest = Math.floor(Math.min(...ratings) / 50) * 50
  const highest = Math.max(lowest + 50, Math.ceil(Math.max(...ratings) / 50) * 50)
  const lowAccuracy = Math.min(40, Math.floor(Math.min(...t.accuracy.map((p) => p.value)) / 20) * 20)
  return (
    <>
      <div className="tiles">
        <div className="box">
          <small>Accuracy{t.recent !== null && `, last ${plural(t.recentGames, 'game')}`}</small>
          {t.recent === null ? <b>–</b> : <b className={accuracyTier(t.recent)}>{Math.round(t.recent)}</b>}
          <small>{changeText(t)}</small>
        </div>
        <div className="box">
          <small><span className="phase">{name}</span> rating</small>
          <b>{ratings.at(-1) ?? '–'}</b>
          <small>
            {back > 0 && (
              <>
                {moved === 0 ? 'No change'
                  : <span className={moved > 0 ? 'high' : 'low'}>{moved > 0 ? 'Up' : 'Down'} {Math.abs(moved)}</span>}
                {' '}over the last {back === 1 ? 'game' : `${back} games`}
              </>
            )}
          </small>
        </div>
        <div className="box">
          <small>Win rate</small>
          <b className={winTier(t)}>{percent(t.wins, t.games)}</b>
          <small>{t.wins} of {plural(t.games, 'game')} won</small>
        </div>
      </div>

      <section className="box">
        <h2>Accuracy</h2>
        <p>
          Each dot is a game: click one to open it. The line averages the last 10.
          {' '}{t.reviewed} of {plural(t.games, 'game')} reviewed.
        </p>
        {t.accuracy.length
          ? <Chart name="Accuracy" points={t.accuracy} line={t.accuracyLine} range={[lowAccuracy, 100]} step={20} dots />
          : <p>No reviewed games here yet. Use “Review all” on the Games page to fill this in.</p>}
      </section>

      {ratings.length > 0 && (
        <section className="box">
          <h2>Rating</h2>
          <p>Every rated {name} game, reviewed or not.</p>
          <Chart name="Rating" points={t.rating} line={ratings} range={[lowest, highest]}
            step={highest - lowest > 300 ? 100 : 50} />
        </section>
      )}

      {t.counted > 0 && (
        <>
          <section className="box">
            <h2>Moves that matter</h2>
            <p>How often you play each one, per 40 of your moves.</p>
            <table>
              <thead>
                <tr>
                  <th scope="col">Move</th><th scope="col" className="wide">Trend</th>
                  <th scope="col">Last {t.recentGames}</th>
                  <th scope="col">{t.beforeGames ? `${t.beforeGames} before` : 'Before'}</th>
                </tr>
              </thead>
              <tbody>
                {t.labels.map((l) => (
                  <tr key={l.label}>
                    <th scope="row"><Icon label={l.label} />{LABELS[l.label][0]}</th>
                    <td className="wide"><Spark line={l.line} /></td>
                    <td><b className={labelTier(l.label, l.recent)}>{l.recent?.toFixed(1) ?? '–'}</b></td>
                    <td>{l.before?.toFixed(1) ?? '–'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="footnote">
              Brilliant and Great are our own estimates and may differ from chess.com. Brilliants are so rare that their
              trend is mostly luck.
            </p>
          </section>
        </>
      )}

      {t.reviewed > 0 && <Brilliants moves={t.brilliants} />}

      {t.counted > 0 && (
        <div className="pair">
          <section className="box">
            <h2>Accuracy by phase</h2>
            {t.phases.map((p) => (
              <div className="bar" key={p.name} title={`From ${plural(p.games, 'game')}`}>
                <span className="phase">{p.name}</span>
                <div className={accuracyTier(p.accuracy)}><i style={{ width: `${p.accuracy}%` }} /></div>
                <b className={accuracyTier(p.accuracy)}>{Math.round(p.accuracy)}</b>
              </div>
            ))}
          </section>
          <section className="box">
            <h2>By colour</h2>
            <Groups rows={t.colors.filter((g) => g.games)} first="Side" />
          </section>
        </div>
      )}

      <section className="box">
        <h2>Openings</h2>
        <Groups rows={t.openings} first="Opening" />
      </section>
      <p className="footnote">
        Accuracy figures use reviewed games where you made at least 10 moves. Wins use every game.
      </p>
    </>
  )
}

export function Stats() {
  const [days, setDays] = useState<number>(90)
  const [chosen, setChosen] = useState<TimeClass>('blitz')
  const [stats, setStats] = useState<Partial<Record<TimeClass, Trends>>>()
  const [error, setError] = useState('')

  useEffect(() => {
    let stopped = false
    setError('')
    setStats(undefined)
    api<{ stats: Partial<Record<TimeClass, Trends>> }>(`stats?days=${days}`)
      .then((d) => { if (!stopped) setStats(d.stats) })
      .catch((e) => { if (!stopped) setError(messageOf(e)) })
    return () => { stopped = true }
  }, [days])

  const shown = stats?.[chosen]
  return (
    <main className="page">
      <header className="heading">
        <h1>Your progress</h1>
        <div className="switch" role="group" aria-label="Time control">
          {(['blitz', 'rapid'] as const).map((c) => (
            <button key={c} aria-pressed={c === chosen} onClick={() => setChosen(c)}>
              <span className="phase">{c}</span>
            </button>
          ))}
        </div>
        <div className="switch" role="group" aria-label="Date range">
          {RANGES.map(([n, text]) => (
            <button key={n} aria-pressed={n === days} onClick={() => setDays(n)}>{text}</button>
          ))}
        </div>
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      {!error && !stats && <p role="status">Loading your games…</p>}
      {stats && !shown && <p>No {chosen} games in this period.</p>}
      {shown && <Report t={shown} name={chosen} />}
    </main>
  )
}
