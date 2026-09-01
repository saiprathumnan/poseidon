import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import './styles.css'

// No StrictMode: its dev-only double-mounting leaks a WebGL context per
// mount with the three.js globe, degrading rendering after navigations.
ReactDOM.createRoot(document.getElementById('root')).render(<App />)
