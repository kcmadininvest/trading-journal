import { invalidateTradeDerived } from '../lib/dataDomains';
import { getApiBaseUrl } from '../utils/apiConfig';
import { fetchWithAuth } from './apiClient';

export interface TradeListItem {
  id: number;
  external_trade_id: string;
  trading_account: number;
  trading_account_name: string;
  contract_name: string;
  trade_type: 'Long' | 'Short';
  entered_at: string; // ISO
  exited_at: string | null;
  entry_price: string;
  exit_price: string | null;
  size: string;
  point_value: string | null;
  fees: string;
  commissions: string;
  pnl: string | null;
  net_pnl: string | null;
  pnl_percentage: string | null;
  is_profitable: boolean | null;
  trade_duration: string | null;
  duration_str: string | null;
  trade_day: string | null; // YYYY-MM-DD
  position_strategy: number | null;
  position_strategy_title: string | null;
  planned_stop_loss: string | null;
  planned_take_profit: string | null;
  planned_risk_reward_ratio: string | null;
  actual_risk_reward_ratio: string | null;
}

export interface TradeDetail extends TradeListItem {
  user: number;
  user_username: string;
  trading_account_type: string;
  notes: string;
  strategy: string;
  position_strategy: number | null;
  position_strategy_title: string | null;
  formatted_entry_date: string;
  formatted_exit_date: string | null;
  imported_at: string;
  updated_at: string;
}

export interface TradesFilters {
  trading_account?: number;
  contract?: string | string[];
  type?: 'Long' | 'Short';
  start_date?: string; // YYYY-MM-DD
  end_date?: string;   // YYYY-MM-DD
  profitable?: 'true' | 'false';
  has_strategy?: 'true' | 'false';
  position_strategy?: number; // ID de la stratégie de position
  trade_day?: string;  // YYYY-MM-DD
  page?: number;
  page_size?: number;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

class TradesService {
  private readonly BASE_URL = getApiBaseUrl();

  private toQuery(params: Record<string, any>) {
    const search = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v === undefined || v === null || v === '') {
        return;
      }
      if (k === 'trading_account' && v === 0) {
        return;
      }
      if (Array.isArray(v)) {
        if (v.length === 0) return;
        v.forEach((item) => search.append(k, String(item)));
        return;
      }
      search.append(k, String(v));
    });
    return search.toString();
  }

  async list(filters: TradesFilters = {}): Promise<PaginatedResponse<TradeListItem>> {
    const qs = this.toQuery(filters as any);
    const url = `${this.BASE_URL}/api/trades/imported/${qs ? `?${qs}` : ''}`;
    const res = await fetchWithAuth(url);
    if (!res.ok) throw new Error('Erreur lors du chargement des trades');
    return res.json();
  }

  async monteCarloInputs(tradingAccount: number): Promise<{
    median_risk_units: number | null;
    avg_risk_units: number | null;
    trade_count: number;
    trades_with_risk_units: number;
    skipped_unknown_contract: number;
  }> {
    const url = `${this.BASE_URL}/api/trades/imported/monte_carlo_inputs/?trading_account=${tradingAccount}`;
    const res = await fetchWithAuth(url);
    if (!res.ok) throw new Error('Erreur lors du chargement des données Monte Carlo');
    return res.json();
  }

  async dailyAggregates(filters: { trading_account?: number; start_date?: string; end_date?: string }): Promise<{
    results: Array<{
      date: string;
      pnl: number;
      trade_count: number;
      winning_count: number;
      losing_count: number;
    }>;
    count: number;
  }> {
    const qs = this.toQuery(filters as any);
    const url = `${this.BASE_URL}/api/trades/imported/daily_aggregates/${qs ? `?${qs}` : ''}`;
    const res = await fetchWithAuth(url);
    if (!res.ok) throw new Error('Erreur lors du chargement des données agrégées');
    return res.json();
  }

  async instruments(tradingAccount?: number | null): Promise<string[]> {
    const qs = tradingAccount ? `?trading_account=${tradingAccount}` : '';
    const res = await fetchWithAuth(`${this.BASE_URL}/api/trades/imported/instruments/${qs}`);
    if (!res.ok) return [];
    const data = await res.json();
    return data.instruments || [];
  }

  async retrieve(id: number): Promise<TradeDetail> {
    const res = await fetchWithAuth(`${this.BASE_URL}/api/trades/imported/${id}/`);
    if (!res.ok) throw new Error('Erreur lors de la récupération du trade');
    return res.json();
  }

  async create(payload: Partial<TradeDetail>): Promise<TradeDetail> {
    const res = await fetchWithAuth(`${this.BASE_URL}/api/trades/imported/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Erreur lors de la création du trade');
    }
    const created = await res.json();
    invalidateTradeDerived();
    return created;
  }

  async update(id: number, payload: Partial<TradeDetail>): Promise<TradeDetail> {
    const res = await fetchWithAuth(`${this.BASE_URL}/api/trades/imported/${id}/`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Erreur lors de la mise à jour du trade');
    }
    const updated = await res.json();
    invalidateTradeDerived();
    return updated;
  }

  async remove(id: number): Promise<void> {
    const res = await fetchWithAuth(`${this.BASE_URL}/api/trades/imported/${id}/`, {
      method: 'DELETE',
    });
    if (!res.ok) throw new Error('Erreur lors de la suppression du trade');
    invalidateTradeDerived();
  }

  async statistics(filters: TradesFilters = {}): Promise<{
    total_trades: number;
    total_pnl: number;
    total_raw_pnl?: number;
    total_net_pnl?: number;
    total_fees: number;
  }> {
    const qs = this.toQuery(filters as any);
    const url = `${this.BASE_URL}/api/trades/imported/statistics/${qs ? `?${qs}` : ''}`;
    const res = await fetchWithAuth(url);
    if (!res.ok) throw new Error('Erreur lors du chargement des statistiques');
    const data = await res.json();
    return {
      total_trades: data.total_trades ?? 0,
      total_pnl: typeof data.total_pnl === 'number' ? data.total_pnl : parseFloat(String(data.total_pnl || 0)),
      total_raw_pnl: typeof data.total_raw_pnl === 'number' ? data.total_raw_pnl : parseFloat(String(data.total_raw_pnl || 0)),
      total_net_pnl:
        data.total_net_pnl === undefined || data.total_net_pnl === null
          ? undefined
          : typeof data.total_net_pnl === 'number'
            ? data.total_net_pnl
            : parseFloat(String(data.total_net_pnl || 0)),
      total_fees: typeof data.total_fees === 'number' ? data.total_fees : parseFloat(String(data.total_fees || 0)),
    };
  }

  /** Totaux légers pour le pied de tableau Trades (sans payload statistics complet). */
  async listTotals(filters: TradesFilters = {}): Promise<{
    total_trades: number;
    total_pnl: number;
    total_raw_pnl?: number;
    total_net_pnl?: number;
    total_fees: number;
  }> {
    const qs = this.toQuery(filters as any);
    const url = `${this.BASE_URL}/api/trades/imported/list-totals/${qs ? `?${qs}` : ''}`;
    const res = await fetchWithAuth(url);
    if (!res.ok) throw new Error('Erreur lors du chargement des totaux');
    const data = await res.json();
    return {
      total_trades: data.total_trades ?? 0,
      total_pnl: typeof data.total_pnl === 'number' ? data.total_pnl : parseFloat(String(data.total_pnl || 0)),
      total_raw_pnl: typeof data.total_raw_pnl === 'number' ? data.total_raw_pnl : parseFloat(String(data.total_raw_pnl || 0)),
      total_net_pnl:
        data.total_net_pnl === undefined || data.total_net_pnl === null
          ? undefined
          : typeof data.total_net_pnl === 'number'
            ? data.total_net_pnl
            : parseFloat(String(data.total_net_pnl || 0)),
      total_fees: typeof data.total_fees === 'number' ? data.total_fees : parseFloat(String(data.total_fees || 0)),
    };
  }

  async uploadCSV(
    file: File,
    trading_account?: number,
    dryRun = false,
    duplicateToCopyAccounts = true
  ): Promise<{
    success: boolean;
    message?: string;
    error?: string;
    total_rows?: number;
    success_count?: number;
    error_count?: number;
    skipped_count?: number;
    errors?: Array<{ row?: number; error: string }>;
    missing_columns?: string[];
    total_pnl?: number;
    total_fees?: number;
  }> {
    const form = new FormData();
    form.append('file', file);
    if (trading_account !== undefined && trading_account !== null) {
      form.append('trading_account', String(trading_account));
    }
    if (dryRun) {
      form.append('dry_run', 'true');
    }
    form.append('duplicate_to_copy_accounts', duplicateToCopyAccounts ? 'true' : 'false');
    const res = await fetchWithAuth(`${this.BASE_URL}/api/trades/imported/upload_csv/`, {
      method: 'POST',
      body: form,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data?.error || 'Erreur lors de l\'upload du fichier');
    }
    if (!dryRun && data?.success !== false) {
      invalidateTradeDerived();
    }
    return data;
  }

  async detailedStatistics(
    tradingAccountId?: number, 
    year?: number | null, 
    month?: number | null,
    startDate?: string | null,
    endDate?: string | null,
    positionStrategy?: number | null,
    convertTo?: string | null,
  ): Promise<{
    total_trades: number;
    winning_trades: number;
    losing_trades: number;
    win_rate: number;
    total_pnl: string;
    total_gains: string;
    total_losses: string;
    average_pnl: string;
    best_trade: string;
    worst_trade: string;
    total_fees: string;
    total_volume: string;
    average_duration: string;
    most_traded_contract: string | null;
    profit_factor: number;
    win_loss_ratio: number;
    consistency_ratio: number;
    max_runup?: number;
    max_runup_pct?: number;
    max_runup_global?: number;
    max_runup_global_pct?: number;
    best_worst_trade_ratio: number;
    recovery_factor: number;
    pnl_per_trade: number;
    fees_ratio: number;
    volume_pnl_ratio: number;
    frequency_ratio: number;
    duration_ratio: number;
    avg_time_between_trades: string;
    avg_daily_exposure_time: string;
    recovery_time: number;
    max_drawdown: number;
    max_drawdown_pct: number;
    current_drawdown: number;
    current_drawdown_pct: number;
    max_drawdown_global: number;
    max_drawdown_global_pct: number;
    expectancy: number;
    break_even_trades: number;
    break_even_zero_trades: number;
    break_even_positive_trades: number;
    sharpe_ratio: number;
    sharpe_ratio_annualized: number;
    sortino_ratio: number;
    calmar_ratio: number;
    trade_efficiency: number;
    current_winning_streak_days: number;
    avg_planned_rr: number;
    avg_actual_rr: number;
    trades_with_planned_rr: number;
    trades_with_actual_rr: number;
    trades_with_both_rr: number;
    plan_respect_rate: number;
  }> {
    const queryParams = new URLSearchParams();
    if (tradingAccountId) {
      queryParams.append('trading_account', String(tradingAccountId));
    }
    
    // Ajouter les filtres de date si fournis (priorité à startDate/endDate)
    if (startDate && endDate) {
      queryParams.append('start_date', startDate);
      queryParams.append('end_date', endDate);
    } else if (year) {
      const calculatedStartDate = month 
        ? `${year}-${month.toString().padStart(2, '0')}-01`
        : `${year}-01-01`;
      
      let calculatedEndDate: string;
      if (month) {
        // Calculer le dernier jour du mois sélectionné
        const lastDay = new Date(year, month, 0);
        const yearStr = lastDay.getFullYear();
        const monthStr = String(lastDay.getMonth() + 1).padStart(2, '0');
        const dayStr = String(lastDay.getDate()).padStart(2, '0');
        calculatedEndDate = `${yearStr}-${monthStr}-${dayStr}`;
      } else {
        calculatedEndDate = `${year}-12-31`;
      }
      
      queryParams.append('start_date', calculatedStartDate);
      queryParams.append('end_date', calculatedEndDate);
    }
    
    if (positionStrategy) {
      queryParams.append('position_strategy', String(positionStrategy));
    }
    if (convertTo && !tradingAccountId) {
      queryParams.append('convert_to', convertTo);
    }
    
    const qs = queryParams.toString();
    const url = `${this.BASE_URL}/api/trades/imported/statistics/${qs ? `?${qs}` : ''}`;
    const res = await fetchWithAuth(url);
    if (!res.ok) throw new Error('Erreur lors du chargement des statistiques détaillées');
    return res.json();
  }

  async analytics(
    tradingAccountId?: number, 
    year?: number | null, 
    month?: number | null,
    startDate?: string | null,
    endDate?: string | null,
    positionStrategy?: number | null,
    convertTo?: string | null,
  ): Promise<{
    daily_stats: {
      avg_gain_per_day: number;
      median_gain_per_day: number;
      avg_loss_per_day: number;
      median_loss_per_day: number;
      max_gain_per_day: number;
      max_loss_per_day: number;
      avg_trades_per_day: number;
      median_trades_per_day: number;
      days_with_profit: number;
      days_with_loss: number;
      days_break_even: number;
      best_day: string | null;
      best_day_pnl: number;
      worst_day: string | null;
      worst_day_pnl: number;
    };
    trade_stats: {
      max_gain_per_trade: number;
      max_loss_per_trade: number;
      avg_winning_trade: number;
      median_winning_trade: number;
      avg_losing_trade: number;
      median_losing_trade: number;
      avg_duration_winning_trade: string;
      avg_duration_losing_trade: string;
    };
    consecutive_stats: {
      max_consecutive_wins_per_day: number;
      max_consecutive_losses_per_day: number;
      max_consecutive_wins: number;
      max_consecutive_losses: number;
    };
    trade_type_stats: {
      long_percentage: number;
      short_percentage: number;
      long_count: number;
      short_count: number;
    };
    monthly_performance: Array<{
      month: string;
      pnl: number;
    }>;
  }> {
    const queryParams = new URLSearchParams();
    if (tradingAccountId) {
      queryParams.append('trading_account', String(tradingAccountId));
    }
    
    // Ajouter les filtres de date si fournis (priorité à startDate/endDate)
    if (startDate && endDate) {
      queryParams.append('start_date', startDate);
      queryParams.append('end_date', endDate);
    } else if (year) {
      const calculatedStartDate = month 
        ? `${year}-${month.toString().padStart(2, '0')}-01`
        : `${year}-01-01`;
      
      let calculatedEndDate: string;
      if (month) {
        // Calculer le dernier jour du mois sélectionné
        const lastDay = new Date(year, month, 0);
        const yearStr = lastDay.getFullYear();
        const monthStr = String(lastDay.getMonth() + 1).padStart(2, '0');
        const dayStr = String(lastDay.getDate()).padStart(2, '0');
        calculatedEndDate = `${yearStr}-${monthStr}-${dayStr}`;
      } else {
        calculatedEndDate = `${year}-12-31`;
      }
      
      queryParams.append('start_date', calculatedStartDate);
      queryParams.append('end_date', calculatedEndDate);
    }
    
    if (positionStrategy) {
      queryParams.append('position_strategy', String(positionStrategy));
    }
    if (convertTo && !tradingAccountId) {
      queryParams.append('convert_to', convertTo);
    }
    
    const qs = queryParams.toString();
    const url = `${this.BASE_URL}/api/trades/imported/analytics/${qs ? `?${qs}` : ''}`;
    const res = await fetchWithAuth(url);
    if (!res.ok) throw new Error('Erreur lors du chargement des analytics');
    return res.json();
  }

  async statsBundle(
    tradingAccountId?: number,
    year?: number | null,
    month?: number | null,
    startDate?: string | null,
    endDate?: string | null,
    positionStrategy?: number | null,
    convertTo?: string | null,
    pnlDisplay: 'net' | 'gross' = 'net',
  ): Promise<{
    statistics: Record<string, unknown>;
    analytics: Record<string, unknown>;
    dashboard_slice: {
      daily_aggregates: Array<Record<string, unknown>>;
      active_days: number;
      period_performance?: Record<string, unknown> | null;
      compliance_stats?: Record<string, unknown> | null;
    };
  }> {
    const queryParams = new URLSearchParams();
    if (tradingAccountId) {
      queryParams.append('trading_account', String(tradingAccountId));
    }

    if (startDate && endDate) {
      queryParams.append('start_date', startDate);
      queryParams.append('end_date', endDate);
    } else if (year) {
      const calculatedStartDate = month
        ? `${year}-${month.toString().padStart(2, '0')}-01`
        : `${year}-01-01`;

      let calculatedEndDate: string;
      if (month) {
        const lastDay = new Date(year, month, 0);
        const yearStr = lastDay.getFullYear();
        const monthStr = String(lastDay.getMonth() + 1).padStart(2, '0');
        const dayStr = String(lastDay.getDate()).padStart(2, '0');
        calculatedEndDate = `${yearStr}-${monthStr}-${dayStr}`;
      } else {
        calculatedEndDate = `${year}-12-31`;
      }

      queryParams.append('start_date', calculatedStartDate);
      queryParams.append('end_date', calculatedEndDate);
    }

    if (positionStrategy) {
      queryParams.append('position_strategy', String(positionStrategy));
    }
    if (convertTo && !tradingAccountId) {
      queryParams.append('convert_to', convertTo);
    }
    queryParams.append('pnl_display', pnlDisplay);

    const qs = queryParams.toString();
    const url = `${this.BASE_URL}/api/trades/stats-bundle/${qs ? `?${qs}` : ''}`;
    const res = await fetchWithAuth(url);
    if (!res.ok) throw new Error('Erreur lors du chargement du bundle stats');
    return res.json();
  }

  async bulkAssignStrategy(tradeIds: number[], positionStrategyId: number | null): Promise<{
    success: boolean;
    updated_count: number;
    message: string;
  }> {
    const res = await fetchWithAuth(`${this.BASE_URL}/api/trades/imported/bulk_assign_strategy/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        trade_ids: tradeIds,
        position_strategy_id: positionStrategyId,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || 'Erreur lors de l\'assignation de la stratégie');
    }
    const assigned = await res.json();
    invalidateTradeDerived();
    return assigned;
  }

  async getAllIds(filters: TradesFilters): Promise<number[]> {
    const query = this.toQuery({
      ...filters,
      page_size: 10000, // Récupérer tous les trades
    });
    const res = await fetchWithAuth(`${this.BASE_URL}/api/trades/imported/?${query}`);
    if (!res.ok) throw new Error('Erreur lors de la récupération des IDs');
    const data = await res.json();
    return data.results.map((trade: TradeListItem) => trade.id);
  }
}

export const tradesService = new TradesService();


