import { useEffect, useRef } from 'react';

/**
 * Minimal modal a11y: Escape closes, Tab is trapped inside, focus is restored on close.
 * Attach the returned ref to the dialog container element.
 */
export function useModalA11y(isOpen: boolean, onClose: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  const prevFocus = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    prevFocus.current = (document.activeElement as HTMLElement) || null;
    const root = ref.current;
    // Move focus into the dialog.
    const focusFirst = () => {
      if (!root) return;
      const focusables = getFocusables(root);
      (focusables[0] || root).focus?.();
    };
    // Defer so the dialog is mounted/painted.
    const t = window.setTimeout(focusFirst, 0);

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        onClose();
        return;
      }
      if (e.key !== 'Tab' || !root) return;
      const focusables = getFocusables(root);
      if (focusables.length === 0) {
        e.preventDefault();
        (root as HTMLElement).focus?.();
        return;
      }
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      const active = document.activeElement as HTMLElement | null;
      if (e.shiftKey) {
        if (active === first || !root.contains(active)) {
          e.preventDefault();
          last.focus();
        }
      } else {
        if (active === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      window.clearTimeout(t);
      document.removeEventListener('keydown', onKeyDown);
      // Restore focus to the trigger.
      prevFocus.current?.focus?.();
    };
  }, [isOpen, onClose]);

  return ref;
}

function getFocusables(root: HTMLElement): HTMLElement[] {
  const sel = [
    'button:not([disabled])',
    '[href]',
    'input:not([disabled])',
    'select:not([disabled])',
    'textarea:not([disabled])',
    '[tabindex]:not([tabindex="-1"])',
  ].join(',');
  return Array.from(root.querySelectorAll<HTMLElement>(sel)).filter(
    (el) => !el.hasAttribute('disabled') && el.getAttribute('aria-hidden') !== 'true'
  );
}
