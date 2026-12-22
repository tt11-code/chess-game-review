import type { PieceRenderObject } from 'react-chessboard'

const files = import.meta.glob<string>('./pieces/*.svg', { eager: true, query: '?url', import: 'default' })

export const pieces: PieceRenderObject = Object.fromEntries(Object.entries(files).map(([path, url]) => [
  path.slice(-6, -4), // "./pieces/wK.svg" is the white king
  () => <img src={url} alt="" draggable={false} style={{ display: 'block', width: '100%', height: '100%' }} />,
]))
