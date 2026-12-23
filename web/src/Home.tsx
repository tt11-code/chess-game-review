import { useEffect, useState, type FormEvent } from 'react'
import { api, messageOf, type Accuracy, type Bulk, type ListedGame, type SavedGame, type Summary } from './api'

const open = (id: string) => { location.hash = `/review/${id}` }

function outcome(game: Summary, username: string) {
  const me = username.toLowerCase()
  const side = game.white.toLowerCase() === me ? 'white' : game.black.toLowerCase() === me ? 'black' : null
  if (!side || game.result === '*') return null
  if (game.result === '1/2-1/2') return 'Draw'
  return (game.result === '1-0') === (side === 'white') ? 'Win' : 'Loss'
}

function timeText(control: string | null) {
  if (!control || !/^\d+(\+\d+)?$/.test(control)) return control?.includes('/') ? 'Daily' : ''
  const [base = 0, increment = 0] = control.split('+').map(Number)
  return `${base < 60 ? `${base} sec` : `${base / 60} min`}${increment ? ` + ${increment}` : ''}`
}

const sideOf = (game: Summary, username: string) =>
  (['white', 'black'] as const).find((c) => game[c].toLowerCase() === username.toLowerCase())

function Row({ game, username, note, disabled, onOpen }: {
  game: SavedGame; username: string; note?: string; disabled?: boolean; onOpen: () => void
}) {
  const result = outcome(game, username)
  const side = sideOf(game, username)
  const accuracy = side && game.accuracy?.[side]
  return (
    <li>
      <button className={`game ${result ?? ''}`} disabled={disabled} onClick={onOpen}>
        <span className="outcome">{result ?? game.result.replace('1/2-1/2', '½–½')}</span>
        <span className="names">
          <span><i className="chip white" />{game.white} <small>{game.whiteElo}</small></span>
          <span><i className="chip black" />{game.black} <small>{game.blackElo}</small></span>
        </span>
        <span className="when">{timeText(game.timeControl)}<small>{game.date}</small></span>
        <span className="note">
          {accuracy != null ? (
            <span className={`score ${accuracy >= 75 ? 'high' : accuracy >= 55 ? 'middle' : 'low'}`}>
              {Math.round(accuracy)}<small>accuracy</small>
            </span>
          ) : note ?? (game.reviewed ? 'Reviewed' : <span className="review-it">Review</span>)}
        </span>
      </button>
    </li>
  )
}

function BulkReview({ bulk, busy, onStart, onStop }: {
  bulk: Bulk; busy: boolean; onStart: (months: number) => void; onStop: () => void
}) {
  const [months, setMonths] = useState(1)
  const done = bulk.total - bulk.left
  const failed = bulk.failed > 0 && ` ${bulk.failed} couldn’t be analysed.`
  return (
    <section className="box bulk">
      <div>
        <h2>{bulk.left ? 'Reviewing your games' : 'Review several games'}</h2>
        {bulk.left ? (
          <>
            <progress aria-label="Games reviewed" value={done} max={bulk.total} />
            <p role="status">{done} of {bulk.total} done, about a minute each. Keep the black window open.{failed}</p>
          </>
        ) : bulk.total ? <p role="status">Finished: {done - bulk.failed} reviewed.{failed}</p>
          : <p>Works through your unreviewed games in the background and fills in your stats.</p>}
      </div>
      {bulk.left ? <button onClick={onStop}>Stop</button> : (
        <form onSubmit={(e) => { e.preventDefault(); onStart(months) }}>
          <select aria-label="Games to review" value={months} onChange={(e) => setMonths(Number(e.target.value))}>
            <option value={1}>This month</option>
            <option value={3}>Last 3 months</option>
            <option value={0}>All games</option>
          </select>
          <button className="primary" disabled={busy}>Review all</button>
        </form>
      )}
    </section>
  )
}

export function Home({ hidden, username, setUsername }: {
  hidden: boolean; username: string; setUsername: (name: string) => void
}) {
  const [name, setName] = useState('')
  const [months, setMonths] = useState<string[]>([]) // not loaded yet, newest first
  const [games, setGames] = useState<ListedGame[]>([])
  const [saved, setSaved] = useState<SavedGame[]>([])
  const [pgn, setPgn] = useState('')
  const [pasting, setPasting] = useState(false)
  const [bulk, setBulk] = useState<Bulk>({ total: 0, left: 0, failed: 0 })
  const [nothingLeft, setNothingLeft] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function run(task: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await task() } catch (e) { setError(messageOf(e)) } finally { setBusy(false) }
  }

  async function loadMonth(user: string, remaining: string[], existing: ListedGame[]) {
    const [month, ...rest] = remaining
    if (!month) return
    const data = await api<{ games: ListedGame[] }>(`games?username=${user}&month=${month}`)
    setGames([...existing, ...data.games])
    setMonths(rest)
  }

  const loadUser = (user: string) => run(async () => {
    const data = await api<{ months: string[] }>(`months?username=${encodeURIComponent(user)}`)
    setUsername(user)
    setGames([])
    setMonths(data.months)
    await loadMonth(user, data.months, [])
  })

  const start = (pgn: string, accuracies?: Accuracy | null) => run(async () => {
    const { id } = await api<{ id: string }>('reviews', { pgn, accuracies })
    setPgn('')
    setPasting(false)
    open(id)
  })

  useEffect(() => {
    api<{ username: string | null }>('settings').then(({ username }) => {
      if (!username) return
      setName(username)
      loadUser(username)
    }).catch((e) => setError(messageOf(e)))
  }, [])

  const startBulk = (months: number) => run(async () => {
    const started = await api<Bulk>('bulk', { months })
    setBulk(started)
    setNothingLeft(!started.total)
  })
  const stopBulk = () => run(async () => setBulk(await api<Bulk>('bulk/stop', {})))

  useEffect(() => { api<Bulk>('bulk').then(setBulk).catch(() => {}) }, []) // the page may have been reloaded
  useEffect(() => {
    if (!bulk.left) return
    // A failed check keeps the old state in a new object, so that it tries again.
    const timer = setTimeout(() => api<Bulk>('bulk').catch(() => ({ ...bulk })).then(setBulk), 3000)
    return () => clearTimeout(timer)
  }, [bulk])

  useEffect(() => {
    if (hidden) return
    api<{ games: SavedGame[] }>('reviews').then((d) => setSaved(d.games)).catch((e) => setError(messageOf(e)))
  }, [hidden, bulk.left])

  const savedById = new Map(saved.map((g) => [g.id, g]))
  const listed = new Set(games.map((g) => g.id))
  // Saved games that will appear once their month is loaded don't belong under "Other".
  const other = saved.filter((g) => !listed.has(g.id)
    && !(sideOf(g, username) && months.includes(g.date.slice(0, 7).replace('-', '/'))))
  const submit = (action: () => void) => (e: FormEvent) => { e.preventDefault(); action() }

  return (
    <main className="page" hidden={hidden}>
      <header className="heading">
        <h1>Games</h1>
        <form className="user" onSubmit={submit(() => loadUser(name.trim()))}>
          <label htmlFor="user">chess.com username</label>
          <input id="user" value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" required />
          <button disabled={busy}>Show games</button>
        </form>
        <button aria-expanded={pasting} onClick={() => setPasting(!pasting)}>Paste a PGN</button>
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      {pasting && (
        <form className="box paste" onSubmit={submit(() => start(pgn))}>
          <h2><label htmlFor="pgn">Paste a PGN</label></h2>
          <textarea id="pgn" rows={7} value={pgn} onChange={(e) => setPgn(e.target.value)} required autoFocus
            placeholder="On chess.com: Share → PGN, then paste it here" />
          <button className="primary" disabled={busy}>Review this game</button>
        </form>
      )}
      {username && <BulkReview bulk={bulk} busy={busy} onStart={startBulk} onStop={stopBulk} />}
      {nothingLeft && <p role="status">Every game in that period is already reviewed.</p>}
      <ul className="games">
        {games.map((g) => (
          <Row key={g.id} game={{ ...g, ...savedById.get(g.id) }} username={username} disabled={busy || !g.supported}
            onOpen={() => start(g.pgn, g.accuracies)} note={g.supported ? undefined : 'Variant, not supported'} />
        ))}
      </ul>
      {busy && <p role="status">Loading…</p>}
      {!busy && username && !games.length && <p>No games to show.</p>}
      {!busy && !username && !error && <p>Enter your chess.com username to see your games.</p>}
      {months.length > 0 && (
        <button disabled={busy} onClick={() => run(() => loadMonth(username, months, games))}>
          Load older games ({months[0]})
        </button>
      )}
      {other.length > 0 && (
        <section className="other">
          <h2>Other saved games</h2>
          <ul className="games">
            {other.map((g) => <Row key={g.id} game={g} username={username} onOpen={() => open(g.id)} />)}
          </ul>
        </section>
      )}
    </main>
  )
}
