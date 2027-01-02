import React from 'react';
import { Link } from 'react-router-dom';
import Brand from './Brand';

/** The bar above the pages that need no account. `children` go between the brand and the buttons. */
export default function PublicHeader({ children }) {
  return (
    <header className="public-bar material">
      <Link to="/" aria-label="Movie Recommendation Engine home"><Brand /></Link>
      {children}
      <div className="public-bar-actions">
        <Link to="/login" className="btn btn-ghost btn-sm">Sign in</Link>
        <Link to="/register" className="btn btn-primary btn-sm">Sign up</Link>
      </div>
    </header>
  );
}
