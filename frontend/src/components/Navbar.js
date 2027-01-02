import React, { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Award, ChevronDown, Clapperboard, House, LogOut, Popcorn, Settings } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import Brand from './Brand';

// The profile has one route; the hash picks which part of it is shown.
const SECTIONS = [
  { to: '/dashboard', label: 'Home', icon: House, tone: 'red' },
  { to: '/profile', label: 'Taste', icon: Popcorn, tone: 'purple' },
  { to: '/profile#badges', label: 'Badges', icon: Award, tone: 'gold' },
  { to: '/profile#films', label: 'Films', icon: Clapperboard, tone: 'blue' },
  { to: '/profile#settings', label: 'Settings', icon: Settings, tone: 'orange' },
];

function greeting(hour) {
  if (hour < 5) return 'Still up';
  if (hour < 12) return 'Good morning';
  if (hour < 18) return 'Good afternoon';
  return 'Good evening';
}

function Sections({ className }) {
  const { pathname, hash } = useLocation();
  return SECTIONS.map(({ to, label, icon: Icon, tone }) => {
    const current = to === pathname + hash;
    return (
      <Link key={to} to={to} className={className} aria-current={current ? 'page' : undefined}>
        <Icon size={21} strokeWidth={1.9} className={current ? `tone-${tone}` : undefined} />
        <span>{label}</span>
      </Link>
    );
  });
}

function AccountMenu({ user, onSignOut }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  const toggle = useRef(null);
  const name = [user?.firstName, user?.lastName].filter(Boolean).join(' ');
  const initials = `${user?.firstName?.[0] ?? ''}${user?.lastName?.[0] ?? ''}`.toUpperCase() || '?';

  useEffect(() => {
    if (!open) return undefined;
    const onPointer = event => { if (!box.current?.contains(event.target)) setOpen(false); };
    const onKey = event => { if (event.key === 'Escape') { setOpen(false); toggle.current?.focus(); } };
    document.addEventListener('pointerdown', onPointer);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onPointer);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  return (
    <div className="account" ref={box}>
      <button type="button" ref={toggle} className="account-toggle" aria-expanded={open}
        aria-label={name ? `Account menu for ${name}` : 'Account menu'} onClick={() => setOpen(value => !value)}>
        <span className="nav-avatar" aria-hidden="true">{initials}</span>
        <span className="account-name">{user?.firstName}</span>
        <ChevronDown size={15} />
      </button>
      {open && (
        <div className="account-menu material-panel">
          <div className="account-who"><strong>{name}</strong><small>{user?.email}</small></div>
          <Link to="/profile#settings" onClick={() => setOpen(false)}><Settings size={16} /> Settings</Link>
          <button type="button" onClick={onSignOut}><LogOut size={16} /> Sign out</button>
        </div>
      )}
    </div>
  );
}

/** Side rail on wide screens, tab bar on phones, and the bar above the page on both. */
export default function Navbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const now = new Date();

  const signOut = () => {
    logout();
    navigate('/');
  };

  return (
    <>
      <nav className="rail material" aria-label="Main">
        <Link to="/dashboard" className="rail-brand" aria-label="MRE home"><Brand markOnly /></Link>
        <div className="rail-links"><Sections className="rail-link" /></div>
        <button type="button" className="rail-link" onClick={signOut}><LogOut size={21} strokeWidth={1.9} /><span>Sign out</span></button>
      </nav>

      <header className="topbar material">
        <Link to="/dashboard" className="topbar-brand" aria-label="MRE home"><Brand markOnly /></Link>
        <div className="topbar-hello">
          <p>{greeting(now.getHours())}{user?.firstName ? `, ${user.firstName}` : ''}</p>
          <small>{now.toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}</small>
        </div>
        <AccountMenu user={user} onSignOut={signOut} />
      </header>

      <nav className="tabbar material" aria-label="Main"><Sections className="tab" /></nav>
    </>
  );
}
