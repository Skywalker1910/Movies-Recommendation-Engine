import React, { useRef } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import MovieCard from './MovieCard';
import { SkeletonRow } from './SkeletonCard';

/** A titled row of films that scrolls sideways. `surface` names the list for the film page. */
export default function FilmRow({ title, icon: Icon, tone, films, loading, surface, empty }) {
  const row = useRef(null);
  // The jump is smooth through CSS, which respects reduced motion.
  const move = direction => { row.current.scrollLeft += direction * row.current.clientWidth * 0.8; };
  const ready = !loading && films.length > 0;

  return (
    <section className="film-row">
      <div className="film-row-head">
        <h2 className="section-title"><Icon size={19} className={`tone-${tone}`} /> {title}</h2>
        {ready && (
          <div className="film-row-arrows">
            <button type="button" className="icon-btn" aria-label={`${title}: scroll back`} onClick={() => move(-1)}><ChevronLeft size={18} /></button>
            <button type="button" className="icon-btn" aria-label={`${title}: scroll on`} onClick={() => move(1)}><ChevronRight size={18} /></button>
          </div>
        )}
      </div>
      {loading && <SkeletonRow count={8} />}
      {!loading && !ready && empty}
      {ready && (
        <div className="scroll-row" ref={row}>
          {films.map((film, index) => <MovieCard key={film.id} movie={film} surface={surface} position={index} />)}
        </div>
      )}
    </section>
  );
}
