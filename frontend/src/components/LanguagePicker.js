import React from 'react';

const LANGUAGES = [
  ['en', 'English'], ['hi', 'Hindi'], ['es', 'Spanish'], ['fr', 'French'], ['de', 'German'],
  ['ja', 'Japanese'], ['ko', 'Korean'], ['zh', 'Chinese'], ['it', 'Italian'], ['pt', 'Portuguese'],
  ['ru', 'Russian'], ['mr', 'Marathi'], ['ta', 'Tamil'], ['te', 'Telugu'], ['ar', 'Arabic'],
  ['th', 'Thai'], ['tr', 'Turkish'], ['sv', 'Swedish'], ['da', 'Danish'], ['nl', 'Dutch'],
];

/** Original languages to recommend from. An empty list means any language. */
export default function LanguagePicker({ value, onChange }) {
  const chip = (key, label, selected, onClick) => (
    <button key={key} type="button" aria-pressed={selected}
      className={`genre-chip ${selected ? 'selected' : ''}`} onClick={onClick}>{label}</button>
  );
  const toggle = code => onChange(
    value.includes(code) ? value.filter(other => other !== code) : [...value, code]
  );
  return (
    <div className="genre-grid" role="group" aria-label="Film languages">
      {chip('any', 'Any language', value.length === 0, () => onChange([]))}
      {LANGUAGES.map(([code, label]) => chip(code, label, value.includes(code), () => toggle(code)))}
    </div>
  );
}
