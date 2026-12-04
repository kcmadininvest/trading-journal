import { useMemo } from 'react';
import type { WeekdayMetric } from '../services/dashboard';

export interface WeekdayPerformanceDay {
  day: string;
  total_pnl: number;
  trade_count: number;
  win_rate: number;
  average_pnl: number;
}

export const WEEKDAY_WIN_RATE_MIN_TRADES = 5;

const WEEKDAY_LABEL_KEYS = [
  'dashboard:sunday',
  'dashboard:monday',
  'dashboard:tuesday',
  'dashboard:wednesday',
  'dashboard:thursday',
  'dashboard:friday',
  'dashboard:saturday',
] as const;

/** Lundi à vendredi, dans l’ordre d’affichage du graphique. */
const DISPLAY_WEEKDAYS = [1, 2, 3, 4, 5];

export function useWeekdayPerformance(
  rows: WeekdayMetric[] | undefined,
  t: (key: string) => string,
): WeekdayPerformanceDay[] {
  return useMemo(() => {
    if (!rows) return [];

    const byWeekday = new Map(rows.map((row) => [row.weekday, row]));
    return DISPLAY_WEEKDAYS.map((weekday) => {
      const row = byWeekday.get(weekday);
      return {
        day: t(WEEKDAY_LABEL_KEYS[weekday]),
        total_pnl: row?.total_pnl ?? 0,
        trade_count: row?.trade_count ?? 0,
        win_rate: row?.win_rate ?? 0,
        average_pnl: row?.average_pnl ?? 0,
      };
    });
  }, [rows, t]);
}
