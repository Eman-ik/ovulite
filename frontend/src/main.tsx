import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'

// The session cookie belongs to localhost (SRS FR1.7, DEC-91): at 127.0.0.1 the page is another site and a refresh signs
// out, so the app opens itself at localhost.
if (window.location.hostname === '127.0.0.1') window.location.replace(window.location.href.replace('//127.0.0.1', '//localhost'))

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
