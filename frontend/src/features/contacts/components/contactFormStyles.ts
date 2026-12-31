import type { CSSProperties } from 'react';

export const inputStyle: CSSProperties = {
    width: '100%',
    minWidth: 0,
    padding: '7px 10px',
    borderRadius: 'var(--radius-sm)',
    background: 'var(--bg-secondary)',
    border: '1px solid var(--border-primary)',
    color: 'var(--text-primary)',
    fontSize: '13px',
    transition: 'all 0.2s',
    marginTop: '6px',
};

export const selectStyle: CSSProperties = {
    ...inputStyle,
    width: 'auto',
    minWidth: '100px',
    cursor: 'pointer',
};

export const labelStyle: CSSProperties = {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    fontSize: '12px',
    fontWeight: '600',
    color: 'var(--text-secondary)',
};

export const sectionTitleStyle: CSSProperties = {
    fontSize: '11px',
    fontWeight: '700',
    color: 'var(--text-secondary)',
    textTransform: 'uppercase',
    letterSpacing: '0.05em',
    marginBottom: '8px',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
};
