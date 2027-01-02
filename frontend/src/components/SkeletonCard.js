import React from 'react';

export default function SkeletonCard() {
  return (
    <div className="card" aria-hidden="true">
      <div className="card-art skeleton" />
      <div className="skeleton card-sk-line" />
      <div className="skeleton card-sk-line short" />
    </div>
  );
}

export function SkeletonRow({ count = 6 }) {
  return (
    <div className="scroll-row" role="status" aria-label="Loading films">
      {Array.from({ length: count }, (_, index) => <SkeletonCard key={index} />)}
    </div>
  );
}
