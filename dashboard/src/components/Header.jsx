import React from 'react';
import { Play, History, MapPin, TrendingDown, Radio } from 'lucide-react';

export default function Header({ activeMode, onSwitchMode, backendOnline }) {
  return (
    <header className="topbar">
      <div className="brand">
        <div className="brand-titles">
          <h1 className="brand-name">RAILWAY TRACK HEALTH</h1>
          <span className="brand-sub">INSPECTION &amp; MAINTENANCE INTELLIGENCE</span>
        </div>
      </div>

      <div className="topbar-right">
        <div className={`system-status ${backendOnline ? 'online' : 'offline'}`}>
          <Radio size={14} className={backendOnline ? 'text-emerald' : 'text-muted'} />
          <span className="status-dot"></span>
          <span className="status-text">{backendOnline ? 'ONLINE' : 'OFFLINE'}</span>
        </div>

        <div className="mode-switcher-container">
          <button 
            className={`mode-tab-btn ${activeMode === 'LIVE' ? 'active' : ''}`}
            onClick={() => onSwitchMode('LIVE')}
          >
            <Play size={13} /> LIVE INSPECTION
          </button>
          <button 
            className={`mode-tab-btn ${activeMode === 'MAP' ? 'active' : ''}`}
            onClick={() => onSwitchMode('MAP')}
          >
            <MapPin size={13} /> RAILWAY MAP
          </button>
          <button 
            className={`mode-tab-btn ${activeMode === 'DETERIORATION' ? 'active' : ''}`}
            onClick={() => onSwitchMode('DETERIORATION')}
          >
            <TrendingDown size={13} /> DETERIORATION
          </button>
          <button 
            className={`mode-tab-btn ${activeMode === 'HISTORY' ? 'active' : ''}`}
            onClick={() => onSwitchMode('HISTORY')}
          >
            <History size={13} /> HISTORY
          </button>
        </div>
      </div>
    </header>
  );
}
