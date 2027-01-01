import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Award, X } from 'lucide-react';
import BadgeArt from './BadgeArt';

const SHOWN_MS = 8000;

/** Call with `newBadges` from any response. */
export function announceBadges(badges) {
  if (badges?.length) window.dispatchEvent(new CustomEvent('badges-earned', { detail: badges }));
}

export default function BadgeToast() {
  const [badges, setBadges] = useState([]);

  useEffect(() => {
    const onEarned = event => setBadges(event.detail);
    window.addEventListener('badges-earned', onEarned);
    return () => window.removeEventListener('badges-earned', onEarned);
  }, []);

  useEffect(() => {
    if (!badges.length) return undefined;
    const timer = setTimeout(() => setBadges([]), SHOWN_MS);
    return () => clearTimeout(timer);
  }, [badges]);

  const [first] = badges;
  return (
    <div className="badge-toast-area" role="status">
      {first && (
        <div className="badge-toast material-panel" data-theme="badges">
          <BadgeArt art={first.art} progress={first.target} target={first.target} earned size={56} />
          <div>
            <p className="eyebrow"><Award size={13} /> Badge earned</p>
            <strong>{first.name}</strong>
            <p className="note-sm">
              {badges.length > 1 && `and ${badges.length - 1} more · `}
              <Link to="/profile#badges" onClick={() => setBadges([])}>See your badges</Link>
            </p>
          </div>
          <button type="button" className="icon-btn" aria-label="Close" onClick={() => setBadges([])}><X size={16} /></button>
        </div>
      )}
    </div>
  );
}
