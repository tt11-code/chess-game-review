import { useEffect, useState, type FormEvent } from 'react'
import { api, messageOf, type Accuracy, type ListedGame, type SavedGame, type Summary } from './api'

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

function Row({ game, username, note, disabled, onOpen }: {
  game: Summary; username: string; note: string; disabled?: boolean; onOpen: () => void
}) {
  const result = outcome(game, username)
  return (
    <li>
      <button className="game" disabled={disabled} onClick={onOpen}>
        <span className={`outcome ${result ?? ''}`}>{result ?? game.result.replace('1/2-1/2', '½–½')}</span>
        <span className="names">
          <span><i className="chip white" />{game.white} <small>{game.whiteElo}</small></span>
          <span><i className="chip black" />{game.black} <small>{game.blackElo}</small></span>
        </span>
        <span className="when">{timeText(game.timeControl)}<small>{game.date}</small></span>
        <span className="note">{note}</span>
      </button>
    </li>
  )
}

export function Home({ hidden }: { hidden: boolean }) {
  const [name, setName] = useState('')
  const [username, setUsername] = useState('')
  const [months, setMonths] = useState<string[]>([]) // not loaded yet, newest first
  const [games, setGames] = useState<ListedGame[]>([])
  const [saved, setSaved] = useState<SavedGame[]>([])
  const [pgn, setPgn] = useState('')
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
    open(id)
  })

  useEffect(() => {
    api<{ username: string | null }>('settings').then(({ username }) => {
      if (!username) return
      setName(username)
      loadUser(username)
    }).catch((e) => setError(messageOf(e)))
  }, [])

  useEffect(() => {
    if (hidden) return
    api<{ games: SavedGame[] }>('reviews').then((d) => setSaved(d.games)).catch((e) => setError(messageOf(e)))
  }, [hidden])

  const reviewed = new Set(saved.filter((g) => g.reviewed).map((g) => g.id))
  const submit = (action: () => void) => (e: FormEvent) => { e.preventDefault(); action() }

  return (
    <main className="home" hidden={hidden}>
      <h1>Game Review</h1>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="columns">
        <section>
          <form className="user" onSubmit={submit(() => loadUser(name.trim()))}>
            <label htmlFor="user">chess.com username</label>
            <input id="user" value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" required />
            <button className="primary" disabled={busy}>Show games</button>
          </form>
          <h2>{username ? `Recent games by ${username}` : 'Recent games'}</h2>
          <ul className="games">
            {games.map((g) => (
              <Row key={g.id} game={g} username={username} disabled={busy || !g.supported}
                onOpen={() => start(g.pgn, g.accuracies)}
                note={!g.supported ? 'Variant, not supported' : reviewed.has(g.id) ? 'Reviewed' : 'Review'} />
            ))}
          </ul>
          {busy && <p role="status">Loading…</p>}
          {!busy && username && !games.length && <p>No games to show.</p>}
          {months.length > 0 && (
            <button disabled={busy} onClick={() => run(() => loadMonth(username, months, games))}>
              Load older games ({months[0]})
            </button>
          )}
        </section>
        <section>
          <form onSubmit={submit(() => start(pgn))}>
            <h2><label htmlFor="pgn">Paste a PGN</label></h2>
            <textarea id="pgn" rows={7} value={pgn} onChange={(e) => setPgn(e.target.value)} required
              placeholder="On chess.com: Share → PGN, then paste it here" />
            <button className="primary" disabled={busy}>Review this game</button>
          </form>
          <h2>Saved games</h2>
          {!saved.length && <p>Games you review are kept here.</p>}
          <ul className="games">
            {saved.map((g) => (
              <Row key={g.id} game={g} username={username} onOpen={() => open(g.id)}
                note={g.reviewed ? 'Reviewed' : 'Not finished'} />
            ))}
          </ul>
        </section>
      </div>
    </main>
  )
}
