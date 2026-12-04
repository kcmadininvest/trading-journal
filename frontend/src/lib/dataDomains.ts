import { queryClient } from './queryClient';

/** Préfixes React Query dérivés des trades, transactions, compliance et sync. */
export const TRADE_DERIVED_QUERY_PREFIXES = [
  'dashboard',
  'statistics',
  'analytics',
  'statsBundle',
  'strategiesPage',
  'strategyEdgeOverview',
] as const;

/** Marque périmées toutes les lectures de chiffres dérivés des trades. */
export function invalidateTradeDerived(): void {
  for (const prefix of TRADE_DERIVED_QUERY_PREFIXES) {
    void queryClient.invalidateQueries({ queryKey: [prefix] });
  }
}

/**
 * Liste des comptes (bootstrap + tradingAccounts) et chiffres qui en dépendent.
 * À appeler après une mutation de compte, pas après une mutation de trade seule.
 */
export function invalidateTradingAccountList(): void {
  void queryClient.invalidateQueries({ queryKey: ['bootstrap'] });
  void queryClient.invalidateQueries({ queryKey: ['tradingAccounts'] });
  invalidateTradeDerived();
}
