import { expect, it } from 'vitest';
import { firstCalendarRange } from './startupCalendar';

it('matches the variable-length FullCalendar month with exclusive local boundaries', () => {
  const now = new Date(2026, 11, 30, 18);
  const catalan = firstCalendarRange(now, 'ca', false);
  expect(new Date(catalan.timeMin)).toEqual(new Date(2026, 10, 30));
  expect(new Date(catalan.timeMax)).toEqual(new Date(2027, 0, 4));
  const english = firstCalendarRange(now, 'en', false);
  expect(new Date(english.timeMin)).toEqual(new Date(2026, 10, 29));
  expect(new Date(english.timeMax)).toEqual(new Date(2027, 0, 3));
});

it('uses a single local day on compact screens, including daylight saving changes', () => {
  const range = firstCalendarRange(new Date(2026, 2, 29, 15), 'es', true);
  expect(new Date(range.timeMin)).toEqual(new Date(2026, 2, 29));
  expect(new Date(range.timeMax)).toEqual(new Date(2026, 2, 30));
});
