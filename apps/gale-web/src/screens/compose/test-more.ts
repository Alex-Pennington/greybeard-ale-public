// For the tests of MSG-COMPOSE: the new profile folds the rows the standards do not set under one line (E15), opened by
// one key. A test that reads one of them opens the fold first; in a profile with no fold this does nothing.
import { fireEvent, screen } from '@testing-library/react';
import { keyWords, t } from '../../sheet';

/** Open the folded rows (the sheet's key), once the fold line is drawn and while it is closed. */
export async function openMore(): Promise<void> {
  const line = await screen.findByTestId('shown-routing').then(() => screen.queryByTestId('shown-more'));
  if (!line) return;
  const key = keyWords('compose', 'more');
  if (line.querySelector('[data-testid="shown-more-value"]')?.textContent !== t('shown-more-opens', { key: key.show ?? key.key })) return;
  fireEvent.keyDown(window, { key: key.key.split('+')[1], altKey: true });
}
