import { beforeEach, describe, expect, it } from 'vitest';
import { queryClient } from './queryClient';
import {
  TRADE_DERIVED_QUERY_PREFIXES,
  invalidateTradeDerived,
  invalidateTradingAccountList,
} from './dataDomains';

function seed(key: readonly unknown[]) {
  queryClient.setQueryData(key, { ok: true });
}

function isInvalidated(key: readonly unknown[]): boolean {
  return queryClient.getQueryState(key)?.isInvalidated === true;
}

describe('invalidateTradeDerived', () => {
  beforeEach(() => {
    queryClient.clear();
  });

  it('invalide les préfixes dérivés des trades et laisse bootstrap intact', () => {
    for (const prefix of TRADE_DERIVED_QUERY_PREFIXES) {
      seed([prefix, 'probe']);
    }
    seed(['bootstrap']);
    seed(['tradingAccounts', { includeArchived: false }]);

    invalidateTradeDerived();

    for (const prefix of TRADE_DERIVED_QUERY_PREFIXES) {
      expect(isInvalidated([prefix, 'probe'])).toBe(true);
    }
    expect(isInvalidated(['bootstrap'])).toBe(false);
    expect(isInvalidated(['tradingAccounts', { includeArchived: false }])).toBe(false);
  });

  it('une mutation de compte invalide aussi bootstrap et tradingAccounts', () => {
    seed(['bootstrap']);
    seed(['tradingAccounts', { includeArchived: false }]);
    seed(['dashboard', 'summary']);

    invalidateTradingAccountList();

    expect(isInvalidated(['bootstrap'])).toBe(true);
    expect(isInvalidated(['tradingAccounts', { includeArchived: false }])).toBe(true);
    expect(isInvalidated(['dashboard', 'summary'])).toBe(true);
  });
});
