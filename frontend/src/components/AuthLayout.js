import React from 'react';

/** Mark, title and one card, in the middle of the page. Every sign-in kind of page uses it. */
export default function AuthLayout({ title, intro, above, size = '', theme = 'public', children, below }) {
  return (
    <main className="auth" data-theme={theme}>
      <div className={`auth-frame page-enter ${size}`}>
        <img className="auth-mark" src={`${process.env.PUBLIC_URL}/mre-logo.png`} alt="Movie Recommendation Engine" />
        {above}
        <h1>{title}</h1>
        {intro && <p className="auth-intro">{intro}</p>}
        <div className="panel panel-body">{children}</div>
        {below && <p className="auth-below">{below}</p>}
      </div>
    </main>
  );
}
