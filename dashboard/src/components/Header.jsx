import React from 'react';
import {
  Camera,
  ClipboardList,
  History,
  LayoutDashboard,
  MapPin,
  Radio,
  TrendingUp,
} from 'lucide-react';

const NAV_ITEMS = [
  { id: 'OVERVIEW', label: 'Overview', icon: LayoutDashboard },
  { id: 'INSPECT', label: 'Inspect Track', icon: Camera },
  { id: 'MAP', label: 'Track Locations', icon: MapPin },
  { id: 'HISTORY', label: 'Inspection History', icon: History },
  { id: 'TRENDS', label: 'Health Trends', icon: TrendingUp },
  { id: 'ACTIONS', label: 'Maintenance Actions', icon: ClipboardList },
];

export default function Header({ activeMode, onSwitchMode, backendOnline }) {
  return (
    <header className="topbar">
      <div className="brand">
        <div className="brand-titles">
          <h1 className="brand-name">Railway Track Health</h1>
          <span className="brand-sub">Track Inspection &amp; Maintenance Assistant</span>
        </div>
      </div>

      <div className="topbar-right">
        <div
          className={`system-status ${backendOnline ? 'online' : 'offline'}`}
          title={backendOnline ? 'Inspection server is connected' : 'Inspection server is offline'}
        >
          <Radio size={15} className={backendOnline ? 'text-emerald' : 'text-muted'} />
          <span className="status-dot"></span>
          <span className="status-text">{backendOnline ? 'Server Ready' : 'Server Offline'}</span>
        </div>

        <nav className="mode-switcher-container" aria-label="Primary navigation">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              className={`mode-tab-btn ${activeMode === id ? 'active' : ''}`}
              onClick={() => onSwitchMode(id)}
            >
              <Icon size={15} /> {label}
            </button>
          ))}
        </nav>
      </div>
    </header>
  );
}
