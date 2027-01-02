import React, { useEffect, useRef } from 'react';
import Navbar from './Navbar';

/** The frame of every signed-in page. `theme` picks the accent, see tokens.css. */
export default function AppShell({ theme, children }) {
  const main = useRef(null);

  // The footer and the corner cards live outside the shell but have to clear its bars.
  useEffect(() => {
    document.body.classList.add('in-app');
    return () => document.body.classList.remove('in-app');
  }, []);

  // Not a plain #main link: on the profile the hash chooses the section.
  const skip = event => { event.preventDefault(); main.current?.focus(); };

  return (
    <div className="shell" data-theme={theme}>
      <a href="#main" className="skip-link" onClick={skip}>Skip to content</a>
      <Navbar />
      <main id="main" ref={main} tabIndex={-1} className="shell-main page-enter">{children}</main>
    </div>
  );
}
