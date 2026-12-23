import React from 'react';

export default function GoogleSignIn({ loading, onContinue }) {
  return (
      <button
        type="button"
        className="btn-primary"
        disabled={loading}
        onClick={onContinue}
        style={{
          width: '100%', display: 'flex', justifyContent: 'center', alignItems: 'center', gap: '0.5rem',
          padding: '1rem', background: 'rgba(255,255,255,0.8)', color: '#18181b',
          border: '1px solid rgba(183,16,42,0.15)', opacity: loading ? 0.7 : 1,
        }}
      >
        <img src="https://www.svgrepo.com/show/475656/google-color.svg" alt="" width="20" height="20" />
        {loading && showNotice ? 'Opening Google…' : showNotice ? 'Open Google sign-in' : 'Continue with Google'}
      </button>
  );
}
