/** Optional public contact for access requests and legal enquiries. Set VITE_CONTACT_EMAIL at build time;
 *  when absent, mailto links are not rendered (no address is hard-coded in the bundle). */
export const CONTACT_EMAIL: string = (import.meta.env.VITE_CONTACT_EMAIL as string | undefined)?.trim() ?? '';

export const mailto = (subject: string): string =>
  CONTACT_EMAIL ? `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(subject)}` : '';

export const REQUEST_HREF = mailto('CoreText access request');
export const CONTACT_HREF = mailto('CoreText enquiry');
