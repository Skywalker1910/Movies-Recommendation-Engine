import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { X } from 'lucide-react';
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
        <div className="badge-toast">
          <BadgeArt art={first.art} progress={first.target} target={first.target} earned size={56} />
          <div>
            <div className="badge-toast-label">Badge earned</div>
            <strong>{first.name}</strong>
            <div className="badge-toast-more">
              {badges.length > 1 && `and ${badges.length - 1} more · `}
              <Link to="/profile" onClick={() => setBadges([])}>See your badges</Link>
            </div>
          </div>
          <button type="button" className="btn-icon" aria-label="Close" onClick={() => setBadges([])}><X size={16} /></button>
        </div>
      )}
    </div>
  );
}
