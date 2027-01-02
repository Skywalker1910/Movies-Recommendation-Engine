import React from 'react';
import { Chips } from './ui';

const LANGUAGES = [
  ['en', 'English'], ['hi', 'Hindi'], ['es', 'Spanish'], ['fr', 'French'], ['de', 'German'],
  ['ja', 'Japanese'], ['ko', 'Korean'], ['zh', 'Chinese'], ['it', 'Italian'], ['pt', 'Portuguese'],
  ['ru', 'Russian'], ['mr', 'Marathi'], ['ta', 'Tamil'], ['te', 'Telugu'], ['ar', 'Arabic'],
  ['th', 'Thai'], ['tr', 'Turkish'], ['sv', 'Swedish'], ['da', 'Danish'], ['nl', 'Dutch'],
];
const ANY = 'any';

/** Original languages to recommend from. An empty list means any language. */
export default function LanguagePicker({ value, onChange }) {
  const toggle = code => {
    if (code === ANY) onChange([]);
    else onChange(value.includes(code) ? value.filter(other => other !== code) : [...value, code]);
  };
  return (
    <Chips label="Film languages" options={[[ANY, 'Any language'], ...LANGUAGES]}
      isSelected={code => (code === ANY ? value.length === 0 : value.includes(code))} onToggle={toggle} />
  );
}
