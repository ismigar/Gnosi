import type { TFunction } from 'i18next';

export function localizeIsbnLookupError(error: string, t: TFunction): string {
  switch (error) {
    case 'isbn_no_match':
      return t('metadata_lookup.isbn_no_match');
    case 'isbn_lookup_unavailable':
      return t('metadata_lookup.isbn_lookup_unavailable');
    default:
      return error;
  }
}
