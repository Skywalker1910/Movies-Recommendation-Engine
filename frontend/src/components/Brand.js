import React from 'react';
import mark from '../assets/mre-mark.svg';

export default function Brand() {
  return <span className="brand"><img className="brand-mark" src={mark} alt="" /> <span>MRE</span></span>;
}
