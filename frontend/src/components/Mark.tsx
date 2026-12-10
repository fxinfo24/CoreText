import React from 'react';

export const Mark: React.FC<{ size?: number }> = ({ size = 30 }) => (
  <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
    <rect width="32" height="32" rx="8" fill="currentColor" />
    <path d="M7 22 L13 17 L18 19.5 L25 9" fill="none" stroke="oklch(96.5% 0.012 88)" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    <circle cx="25" cy="9" r="3" fill="oklch(73% 0.17 40)" />
  </svg>
);
