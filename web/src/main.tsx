import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Home } from './Home'
import { ReviewPage } from './ReviewPage'
import './style.css'

const reviewId = () => location.hash.match(/^#\/review\/(\w+)$/)?.[1]

function App() {
  const [id, setId] = useState(reviewId)
  useEffect(() => {
    const update = () => setId(reviewId())
    addEventListener('hashchange', update)
    return () => removeEventListener('hashchange', update)
  }, [])
  // Home stays mounted so the loaded months are still there when you come back.
  return (
    <>
      <Home hidden={!!id} />
      {id && <ReviewPage key={id} id={id} />}
    </>
  )
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
