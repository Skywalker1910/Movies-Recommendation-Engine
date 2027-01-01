import React from 'react';

export default function TmdbAttribution() {
  return (
    <footer className="tmdb-attribution">
      <a href="https://www.themoviedb.org" target="_blank" rel="noreferrer">
        <img src="/tmdb-logo.svg" alt="The Movie Database" />
      </a>
      {/* The wording required by the TMDB API terms of use. */}
      <p>This application uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB.</p>
    </footer>
  );
}
