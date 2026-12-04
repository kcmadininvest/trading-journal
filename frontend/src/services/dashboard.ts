import { getApiBaseUrl } from '../utils/apiConfig';
import type { PnlDisplayMode } from '../utils/pnlDisplay';
import { fetchWithAuth } from './apiClient';

export interface DailyAggregate {
  date: string;
  pnl: number;
  trade_count: number;
  winning_count: number;
  losing_count: number;
}

export interface DisciplineMilestone {
  id: string;
  name: string;
  days: number;
  progress?: number;
}

export interface ComplianceStats {
  current_streak: number;
  best_streak: number;
  best_streak_trades?: number;
  current_streak_start: string | null;
  current_streak_trades?: number;
  best_not_respect_streak?: number;
  best_not_respect_streak_trades?: number;
  current_not_respect_streak?: number;
  current_not_respect_streak_start?: string | null;
  current_not_respect_streak_trades?: number;
  next_badge: DisciplineMilestone | null;
  next_record_milestone?: DisciplineMilestone | null;
}

export type YearComparisonBasis =
  | 'same_period_prior_year'
  | 'full_prior_calendar_year';

export interface PeriodPerformanceEntry {
  pnl: number;
  previous_pnl: number;
  change_pct: number | null;
  return_on_capital_pct: number | null;
  /** Année uniquement : base de comparaison pour le libellé « vs … » */
  comparison_basis?: YearComparisonBasis;
  prior_calendar_year?: number;
}

export interface PeriodPerformance {
  day: PeriodPerformanceEntry;
  week: PeriodPerformanceEntry;
  month: PeriodPerformanceEntry;
  year: PeriodPerformanceEntry;
}

export interface DurationDistributionMetric {
  label: string;
  winning: number;
  losing: number;
  total: number;
}

export interface WeekdayMetric {
  /** Index JS : 0 dimanche … 6 samedi. */
  weekday: number;
  total_pnl: number;
  trade_count: number;
  win_rate: number;
  average_pnl: number;
}

export interface DashboardTradeMetrics {
  win_rate: number;
  avg_winning_trade: number;
  avg_losing_trade: number;
  win_rate_ring_secondary: number | null;
  win_rate_ring_secondary_mode: 'recent';
  decided_count: number;
  total_pnl: number;
  profit_factor: number;
  current_winning_streak_days: number;
  max_winning_streak_days: number;
  duration_distribution: DurationDistributionMetric[];
  weekday: WeekdayMetric[];
}

export interface DashboardBalanceContext {
  initial_capital: string;
  opening_balance: string;
  opening_balance_gross: string;
  current_balance: string;
  current_balance_gross: string;
  profit_target_absolute: string | null;
  mll_configured: boolean;
}

export interface DashboardSummary {
  daily_aggregates: DailyAggregate[];
  trades: any[];
  strategies: any[];
  compliance_stats: ComplianceStats | null;
  active_days?: number;
  count: number;
  period_performance?: PeriodPerformance;
  /** 20 derniers trades (hors filtre de période), aligné sur period_performance. */
  recent_trades?: any[];
  balance_context?: DashboardBalanceContext;
  /** Agrégats sur tous les trades filtrés. Absent si include_trade_metrics=0. */
  trade_metrics?: DashboardTradeMetrics;
}

export interface DashboardActivitySummary {
  total_positions: number;
  active_days: number;
}

export interface DashboardFilters {
  trading_account?: number;
  start_date?: string;
  end_date?: string;
  position_strategy?: number;
  pnl_display?: PnlDisplayMode;
  include_trade_metrics?: boolean;
}

class DashboardService {
  private baseUrl: string;

  constructor() {
    this.baseUrl = getApiBaseUrl();
  }


  async getSummary(filters: DashboardFilters = {}): Promise<DashboardSummary> {
    const params = new URLSearchParams();
    
    if (filters.trading_account) {
      params.append('trading_account', filters.trading_account.toString());
    }
    if (filters.start_date) {
      params.append('start_date', filters.start_date);
    }
    if (filters.end_date) {
      params.append('end_date', filters.end_date);
    }
    if (filters.position_strategy) {
      params.append('position_strategy', filters.position_strategy.toString());
    }
    if (filters.pnl_display) {
      params.append('pnl_display', filters.pnl_display);
    }
    if (filters.include_trade_metrics === false) {
      params.append('include_trade_metrics', '0');
    }

    const url = `${this.baseUrl}/api/trades/dashboard-summary/?${params.toString()}`;
    const response = await fetchWithAuth(url);
    return response.json();
  }

  async getActivitySummary(filters: DashboardFilters = {}): Promise<DashboardActivitySummary> {
    const params = new URLSearchParams();

    if (filters.trading_account) {
      params.append('trading_account', filters.trading_account.toString());
    }
    if (filters.start_date) {
      params.append('start_date', filters.start_date);
    }
    if (filters.end_date) {
      params.append('end_date', filters.end_date);
    }
    if (filters.position_strategy) {
      params.append('position_strategy', filters.position_strategy.toString());
    }
    if (filters.pnl_display) {
      params.append('pnl_display', filters.pnl_display);
    }

    const url = `${this.baseUrl}/api/trades/dashboard-activity-summary/?${params.toString()}`;

    try {
      const response = await fetchWithAuth(url);
      return response.json();
    } catch {
      // Fallback de compatibilité : si l'endpoint léger n'est pas disponible,
      // reconstruire les compteurs à partir de dashboard-summary.
      const summary = await this.getSummary(filters);
      const totalPositions = (summary.daily_aggregates || []).reduce(
        (sum, day) => sum + (day.trade_count || 0),
        0
      );
      return {
        total_positions: totalPositions,
        active_days: summary.active_days ?? 0,
      };
    }
  }
}

export const dashboardService = new DashboardService();
