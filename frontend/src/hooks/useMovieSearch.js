import { useEffect, useState } from 'react';
import { moviesAPI } from '../api/api';

export default function useMovieSearch(query, { delay = 300, minLength = 2, limit = 8 } = {}) {
  const [results, setResults] = useState([]);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    const term = query.trim();
    let active = true;
    setResults([]);
    setSearching(false);
    if (term.length < minLength) {
      return () => { active = false; };
    }

    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const response = await moviesAPI.search(term, limit);
        if (active) setResults(response.data);
      } catch (_) {
        if (active) setResults([]);
      } finally {
        if (active) setSearching(false);
      }
    }, delay);

    return () => { active = false; clearTimeout(timer); };
  }, [query, delay, minLength, limit]);

  return { results, searching };
}
