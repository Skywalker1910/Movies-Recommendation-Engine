import React from 'react';

export default function Brand({ markOnly = false }) {
  return (
    <span className="brand">
      <img className="brand-mark" src={`${process.env.PUBLIC_URL}/mre-logo.png`} alt="" />
      {!markOnly && <span>MRE</span>}
    </span>
  );
}
