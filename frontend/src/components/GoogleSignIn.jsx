import React, { useState } from 'react';

const authHost = new URL(import.meta.env.VITE_SUPABASE_URL || 'https://supabase.com').hostname;

export default function GoogleSignIn({ loading, onContinue }) {
  const [showNotice, setShowNotice] = useState(false);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
      {showNotice && (
        <p id="google-sign-in-notice" role="status" style={{ fontSize: '0.875rem', overflowWrap: 'anywhere' }}>
          You’ll sign in at <strong>accounts.google.com</strong>. Google may show{' '}
          <strong>{authHost}</strong>, the Supabase address that handles sign-in for Macros.
          Enter your Google password only on <strong>accounts.google.com</strong>.
        </p>
      )}
      <button
        type="button"
        className="btn-primary"
        disabled={loading}
        aria-describedby={showNotice ? 'google-sign-in-notice' : undefined}
        onClick={showNotice ? onContinue : () => setShowNotice(true)}
        style={{
          display: 'flex', justifyContent: 'center', alignItems: 'center', gap: '0.5rem',
          padding: '1rem', background: 'rgba(255,255,255,0.8)', color: '#18181b',
          border: '1px solid rgba(183,16,42,0.15)', opacity: loading ? 0.7 : 1,
        }}
      >
        <img src="https://www.svgrepo.com/show/475656/google-color.svg" alt="" width="20" height="20" />
        {loading && showNotice ? 'Opening Google…' : showNotice ? 'Open Google sign-in' : 'Continue with Google'}
      </button>
      {showNotice && (
        <button type="button" disabled={loading} onClick={() => setShowNotice(false)}
          style={{ background: 'none', border: 'none', color: 'var(--primary)', padding: '0.375rem' }}>
          Cancel
        </button>
      )}
    </div>
  );
}
