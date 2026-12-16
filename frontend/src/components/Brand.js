import React from 'react';

export default function Brand() {
  return <span className="brand"><img className="brand-mark" src={`${process.env.PUBLIC_URL}/mre-logo.png`} alt="" /> <span>MRE</span></span>;
}
