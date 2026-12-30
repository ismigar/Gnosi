import { useId, useState, type ReactNode } from 'react';

export interface CollapsibleSectionProps {
    readonly badge?: number;
    readonly children?: ReactNode;
    readonly defaultOpen?: boolean;
    readonly title: ReactNode;
}

/**
 * A collapsible section with a header that toggles visibility of its children.
 * Starts collapsed by default but can be controlled via defaultOpen prop.
 */
export function CollapsibleSection({
    title,
    children,
    defaultOpen = false,
    badge,
}: CollapsibleSectionProps) {
    const [isOpen, setIsOpen] = useState(defaultOpen);
    const contentId = useId();

    return (
        <div className="section collapsible-section">
            <button
                type="button"
                aria-expanded={isOpen}
                aria-controls={contentId}
                className="collapsible-header"
                onClick={() => {
                    setIsOpen(!isOpen);
                }}
                style={{
                    display: 'flex',
                    width: '100%',
                    border: 0,
                    padding: 0,
                    background: 'transparent',
                    color: 'inherit',
                    textAlign: 'start',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    cursor: 'pointer',
                    userSelect: 'none'
                }}
            >
                <span className="filter-title gnosi-sidebar-section-title" style={{ margin: 0 }}>
                    {title}
                    {badge !== undefined && badge > 0 && (
                        <span style={{
                            marginLeft: '8px',
                            fontSize: '0.75rem',
                            backgroundColor: 'var(--gnosi-action-bg)',
                            color: 'white',
                            padding: '2px 6px',
                            borderRadius: '10px'
                        }}>
                            {badge}
                        </span>
                    )}
                </span>
                <span aria-hidden="true" style={{
                    fontSize: '0.9rem',
                    transition: 'transform 0.2s',
                    transform: isOpen ? 'rotate(180deg)' : 'rotate(0deg)'
                }}>
                    ▼
                </span>
            </button>
            <div id={contentId} inert={!isOpen} style={{
                maxHeight: isOpen ? '1000px' : '0',
                overflow: 'hidden',
                transition: 'max-height 0.3s ease-in-out',
                marginTop: isOpen ? '8px' : '0'
            }}>
                {children}
            </div>
        </div>
    );
}
