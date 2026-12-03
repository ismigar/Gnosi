import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { subscribeDocumentEvent, subscribeWindowEvent } from '../../platform/browser-events';

interface ActiveTooltip {
    readonly content: string;
    readonly trigger: Element;
}

interface TooltipPosition {
    readonly left: number;
    readonly placement: 'bottom' | 'top' | 'left' | 'right';
    readonly top: number;
}

type TooltipInput = 'pointer' | 'focus';

const TOOLTIP_ID = 'gnosi-global-tooltip';
const TOOLTIP_ATTRIBUTE = 'data-gnosi-tooltip';
const SHORTCUT_ATTRIBUTE = 'data-gnosi-tooltip-shortcut';
const TITLE_SOURCE_ATTRIBUTE = 'data-gnosi-tooltip-source';
const ARIA_LABEL_SOURCE_ATTRIBUTE = 'data-gnosi-tooltip-aria-label-source';
const ARIA_LABEL_VALUE_ATTRIBUTE = 'data-gnosi-tooltip-aria-label-value';
const TOOLTIP_SELECTOR = `[${TOOLTIP_ATTRIBUTE}]`;
const INLINE_END_SELECTOR = '[data-gnosi-tooltip-placement="inline-end"]';
const RICH_TOOLTIP_SELECTOR = '.row-action-tooltip, [role="tooltip"]';
const RICH_TOOLTIP_OWNER_SELECTOR = '.graph-legend-control, .vault-page-compact-header__preview-anchor';
const VIEWPORT_PADDING = 8;
const TRIGGER_GAP = 8;

function removeTooltipDescription(trigger: Element | null): void {
    if (!trigger) return;
    const descriptions = (trigger.getAttribute('aria-describedby') || '')
        .split(/\s+/)
        .filter(Boolean)
        .filter((id) => id !== TOOLTIP_ID);

    if (descriptions.length > 0) {
        trigger.setAttribute('aria-describedby', descriptions.join(' '));
    } else {
        trigger.removeAttribute('aria-describedby');
    }
}

function hasRichTooltip(trigger: Element): boolean {
    if (trigger.querySelector(RICH_TOOLTIP_SELECTOR)) return true;

    const owner = trigger.closest(RICH_TOOLTIP_OWNER_SELECTOR);
    if (owner) return true;

    const controlledIds = [
        ...(trigger.getAttribute('aria-controls') || '').split(/\s+/),
        ...(trigger.getAttribute('aria-describedby') || '').split(/\s+/),
    ].filter(Boolean);

    return controlledIds.some((id) => {
        if (id === TOOLTIP_ID) return false;
        const controlled = document.getElementById(id);
        return controlled?.getAttribute('role') === 'tooltip';
    });
}

function findTooltipTrigger(target: EventTarget | null): Element | null {
    return target instanceof Element ? target.closest(TOOLTIP_SELECTOR) : null;
}

function hasMeaningfulVisibleName(element: Element): boolean {
    const text = (element.textContent || '').replace(/\s+/g, ' ').trim();
    if (/\p{L}|\p{N}/u.test(text)) return true;
    if (element.querySelector('img[alt]:not([alt=""])')) return true;
    return element.matches('input[type="button"], input[type="submit"], input[type="reset"]')
        && Boolean(element.getAttribute('value')?.trim());
}

function preserveTitleAsAccessibleName(element: Element, title: string): void {
    const generatedLabel = element.getAttribute(ARIA_LABEL_SOURCE_ATTRIBUTE) === 'title';
    const generatedValue = element.getAttribute(ARIA_LABEL_VALUE_ATTRIBUTE);

    if (generatedLabel) {
        if (element.getAttribute('aria-label') !== generatedValue) {
            element.removeAttribute(ARIA_LABEL_SOURCE_ATTRIBUTE);
            element.removeAttribute(ARIA_LABEL_VALUE_ATTRIBUTE);
            return;
        }
        if (title.trim()) {
            element.setAttribute('aria-label', title);
            element.setAttribute(ARIA_LABEL_VALUE_ATTRIBUTE, title);
        } else {
            element.removeAttribute('aria-label');
            element.removeAttribute(ARIA_LABEL_SOURCE_ATTRIBUTE);
            element.removeAttribute(ARIA_LABEL_VALUE_ATTRIBUTE);
        }
        return;
    }

    const isInteractive = element.matches('button, a[href], input, select, textarea, summary, [role], [tabindex]:not([tabindex="-1"])');
    const hasExplicitName = element.hasAttribute('aria-label') || element.hasAttribute('aria-labelledby');
    if (!title.trim() || !isInteractive || hasExplicitName || hasMeaningfulVisibleName(element)) return;

    element.setAttribute('aria-label', title);
    element.setAttribute(ARIA_LABEL_SOURCE_ATTRIBUTE, 'title');
    element.setAttribute(ARIA_LABEL_VALUE_ATTRIBUTE, title);
}

/**
 * Renders every HTML title through a single application-owned tooltip surface.
 * Native title bubbles cannot inherit the explicit Gnosi appearance, so titles
 * are adopted into a data attribute as components and portals enter the DOM.
 */
export function GlobalTooltip() {
    const tooltipRef = useRef<HTMLDivElement | null>(null);
    const [activeTooltip, setActiveTooltip] = useState<ActiveTooltip | null>(null);
    const [position, setPosition] = useState<TooltipPosition | null>(null);

    useEffect(() => {
        let activeTrigger: Element | null = null;
        let activeInput: TooltipInput = 'pointer';
        let escapeKeyDown: KeyboardEvent | null = null;
        let pointerX: number | null = null;
        let pointerY: number | null = null;

        const syncActiveTooltip = (): void => {
            const content = activeTrigger?.getAttribute(TOOLTIP_ATTRIBUTE);
            setActiveTooltip(activeTrigger && content && !hasRichTooltip(activeTrigger)
                ? { trigger: activeTrigger, content }
                : null);
        };

        const activateTrigger = (trigger: Element | null, input: TooltipInput): void => {
            if (trigger === activeTrigger && input === activeInput) return;
            activeTrigger = trigger;
            activeInput = input;
            syncActiveTooltip();
        };

        const adoptTitle = (element: Node) => {
            if (!(element instanceof Element) || !element.hasAttribute('title')) return;

            const title = element.getAttribute('title') || '';
            preserveTitleAsAccessibleName(element, title);
            if (title.trim()) {
                element.setAttribute(TOOLTIP_ATTRIBUTE, title);
                element.setAttribute(TITLE_SOURCE_ATTRIBUTE, 'title');
            } else {
                element.removeAttribute(TOOLTIP_ATTRIBUTE);
                element.removeAttribute(TITLE_SOURCE_ATTRIBUTE);
            }
            element.removeAttribute('title');

            if (activeTrigger === element) syncActiveTooltip();
        };

        const adoptTitlesWithin = (root: Node) => {
            if (!(root instanceof Element)) return;
            adoptTitle(root);
            root.querySelectorAll('[title]').forEach(adoptTitle);
        };

        document.querySelectorAll('[title]').forEach(adoptTitle);

        const observer = new MutationObserver((mutations) => {
            mutations.forEach((mutation) => {
                if (mutation.type === 'attributes') {
                    adoptTitle(mutation.target);
                    return;
                }
                mutation.addedNodes.forEach(adoptTitlesWithin);
            });
        });
        observer.observe(document.body, {
            subtree: true,
            childList: true,
            attributes: true,
            attributeFilter: ['title'],
        });

        const handleMouseOver = (event: MouseEvent): void => {
            // Scrolling can generate browser mouseovers while the pointer stays still.
            if (activeInput === 'focus' && event.isTrusted) return;
            activateTrigger(findTooltipTrigger(event.target), 'pointer');
        };

        const handleMouseMove = (event: MouseEvent): void => {
            if (event.clientX === pointerX && event.clientY === pointerY) return;
            pointerX = event.clientX;
            pointerY = event.clientY;
            if (activeInput === 'focus') activateTrigger(findTooltipTrigger(event.target), 'pointer');
        };

        const handleMouseOut = (event: MouseEvent): void => {
            if (activeInput !== 'pointer' || !activeTrigger
                || (event.relatedTarget instanceof Node && activeTrigger.contains(event.relatedTarget))) return;
            activateTrigger(null, 'pointer');
        };

        const handleFocusIn = (event: FocusEvent): void => {
            // Menus can restore focus while the same Escape event is still being dispatched.
            if (escapeKeyDown && escapeKeyDown.eventPhase !== Event.NONE) return;
            escapeKeyDown = null;
            activateTrigger(findTooltipTrigger(event.target), 'focus');
        };

        const handleFocusOut = (event: FocusEvent): void => {
            if (activeInput !== 'focus' || !activeTrigger
                || (event.relatedTarget instanceof Node && activeTrigger.contains(event.relatedTarget))) return;
            activateTrigger(null, 'focus');
        };

        const dismissTooltip = (): void => {
            activateTrigger(null, 'pointer');
        };

        const handleKeyDown = (event: KeyboardEvent): void => {
            if (event.key !== 'Escape') return;
            escapeKeyDown = event;
            dismissTooltip();
        };

        const handleScroll = (event: Event): void => {
            const scroller = event.target;
            if (activeInput === 'focus' && activeTrigger && scroller instanceof Element
                && scroller.contains(activeTrigger) && activeTrigger.closest(INLINE_END_SELECTOR)?.contains(scroller)) {
                // Tabbing to an offscreen sidebar item scrolls the rail after focusin.
                const triggerBounds = activeTrigger.getBoundingClientRect();
                const scrollBounds = scroller.getBoundingClientRect();
                if (triggerBounds.bottom > scrollBounds.top && triggerBounds.top < scrollBounds.bottom) {
                    syncActiveTooltip();
                    return;
                }
            }
            dismissTooltip();
        };

        const unsubscribeEvents = [
            subscribeDocumentEvent('mouseover', handleMouseOver),
            subscribeDocumentEvent('mousemove', handleMouseMove, true),
            subscribeDocumentEvent('mouseout', handleMouseOut),
            subscribeDocumentEvent('focusin', handleFocusIn),
            subscribeDocumentEvent('focusout', handleFocusOut),
            subscribeWindowEvent('keydown', handleKeyDown, true),
            subscribeDocumentEvent('pointerdown', dismissTooltip, true),
            subscribeDocumentEvent('click', dismissTooltip, true),
            subscribeDocumentEvent('contextmenu', dismissTooltip, true),
            subscribeWindowEvent('scroll', handleScroll, true),
            subscribeWindowEvent('resize', dismissTooltip),
        ];

        return () => {
            observer.disconnect();
            unsubscribeEvents.forEach((unsubscribe) => { unsubscribe(); });
            removeTooltipDescription(activeTrigger);

            document.querySelectorAll(`[${TITLE_SOURCE_ATTRIBUTE}="title"]`).forEach((element) => {
                if (!element.hasAttribute('title')) {
                    element.setAttribute('title', element.getAttribute(TOOLTIP_ATTRIBUTE) || '');
                }
                element.removeAttribute(TOOLTIP_ATTRIBUTE);
                element.removeAttribute(TITLE_SOURCE_ATTRIBUTE);

                const generatedValue = element.getAttribute(ARIA_LABEL_VALUE_ATTRIBUTE);
                if (element.getAttribute(ARIA_LABEL_SOURCE_ATTRIBUTE) === 'title'
                    && element.getAttribute('aria-label') === generatedValue) {
                    element.removeAttribute('aria-label');
                }
                element.removeAttribute(ARIA_LABEL_SOURCE_ATTRIBUTE);
                element.removeAttribute(ARIA_LABEL_VALUE_ATTRIBUTE);
            });
        };
    }, []);

    useEffect(() => {
        const trigger = activeTooltip?.trigger;
        if (!trigger) return undefined;

        const describedBy = new Set((trigger.getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean));
        describedBy.add(TOOLTIP_ID);
        trigger.setAttribute('aria-describedby', [...describedBy].join(' '));

        return () => {
            removeTooltipDescription(trigger);
        };
    }, [activeTooltip]);

    useLayoutEffect(() => {
        const trigger = activeTooltip?.trigger;
        const tooltip = tooltipRef.current;
        if (!trigger || !tooltip || !trigger.isConnected) {
            return;
        }

        const triggerRect = trigger.getBoundingClientRect();
        const tooltipRect = tooltip.getBoundingClientRect();
        const availableBelow = window.innerHeight - triggerRect.bottom;
        const placeAbove = availableBelow < tooltipRect.height + TRIGGER_GAP + VIEWPORT_PADDING
            && triggerRect.top > availableBelow;
        let top = placeAbove
            ? triggerRect.top - tooltipRect.height - TRIGGER_GAP
            : triggerRect.bottom + TRIGGER_GAP;
        let left = triggerRect.left + (triggerRect.width - tooltipRect.width) / 2;
        let placement: TooltipPosition['placement'] = placeAbove ? 'top' : 'bottom';
        const maxLeft = Math.max(VIEWPORT_PADDING, window.innerWidth - tooltipRect.width - VIEWPORT_PADDING);

        const boundary = trigger.closest(INLINE_END_SELECTOR);
        if (boundary) {
            const bounds = boundary.getBoundingClientRect();
            const rightOfBoundary = bounds.right + TRIGGER_GAP;
            const leftOfBoundary = bounds.left - tooltipRect.width - TRIGGER_GAP;
            const fitsRight = rightOfBoundary <= maxLeft;
            const fitsLeft = leftOfBoundary >= VIEWPORT_PADDING;
            if (fitsRight || fitsLeft) {
                const rtl = getComputedStyle(trigger).direction === 'rtl';
                const placeRight = fitsRight && (!rtl || !fitsLeft);
                left = placeRight ? rightOfBoundary : leftOfBoundary;
                top = triggerRect.top + (triggerRect.height - tooltipRect.height) / 2;
                placement = placeRight ? 'right' : 'left';
            }
        }

        setPosition({
            left: Math.min(Math.max(left, VIEWPORT_PADDING), maxLeft),
            top: Math.max(VIEWPORT_PADDING, Math.min(top, window.innerHeight - tooltipRect.height - VIEWPORT_PADDING)),
            placement,
        });
    }, [activeTooltip]);

    if (!activeTooltip || typeof document === 'undefined') return null;
    const shortcut = activeTooltip.trigger.getAttribute(SHORTCUT_ATTRIBUTE);

    return createPortal(
        <div
            ref={tooltipRef}
            id={TOOLTIP_ID}
            role="tooltip"
            className="gnosi-tooltip"
            data-placement={position?.placement || 'bottom'}
            style={position ? { left: position.left, top: position.top } : undefined}
        >
            {activeTooltip.content}
            {shortcut && <> <kbd>{shortcut}</kbd></>}
        </div>,
        document.body,
    );
}
