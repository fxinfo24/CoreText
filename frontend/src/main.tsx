import React from 'react';
import ReactDOM from 'react-dom/client';
import { App } from './App';
import { LegalPage } from './components/LegalPage';
import './index.css';

// Public legal pages are plain path-based views; everything else is the app (landing, login, dashboard).
const path = window.location.pathname.replace(/\/+$/, '');
const root = ReactDOM.createRoot(document.getElementById('root')!);

root.render(
  <React.StrictMode>
    {path === '/privacy' ? <LegalPage kind="privacy" /> : path === '/terms' ? <LegalPage kind="terms" /> : <App />}
  </React.StrictMode>,
);
