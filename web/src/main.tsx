import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Home } from './Home'
import { ReviewPage } from './ReviewPage'
import { Stats } from './Stats'
import './style.css'

const readHash = () => location.hash

function App() {
  const [hash, setHash] = useState(readHash)
  const [username, setUsername] = useState('')
  useEffect(() => {
    const update = () => setHash(readHash())
    addEventListener('hashchange', update)
    return () => removeEventListener('hashchange', update)
  }, [])
  const [, id, ply] = hash.match(/^#\/review\/(\w+)(?:\/(\d+))?$/) ?? []
  const onStats = hash === '#/stats'
  // Home stays mounted so the loaded months are still there when you come back.
  return (
    <>
      <nav className="topbar">
        <strong><span aria-hidden="true">♞</span> Game Review</strong>
        <a href="#/" aria-current={!onStats && !id ? 'page' : undefined}>Games</a>
        <a href="#/stats" aria-current={onStats ? 'page' : undefined}>Stats</a>
        <span className="who">{username}</span>
      </nav>
      <Home hidden={!!id || onStats} username={username} setUsername={setUsername} />
      {onStats && <Stats />}
      {id && <ReviewPage key={hash} id={id} ply={ply === undefined ? undefined : Number(ply)} />}
    </>
  )
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
