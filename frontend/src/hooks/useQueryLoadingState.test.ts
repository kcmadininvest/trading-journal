import { describe, expect, it } from 'vitest';
import { combineQueryLoadingStates } from './useQueryLoadingState';

describe('combineQueryLoadingStates', () => {
  it('compte un chargement initial quand isLoading est vrai et data est null', () => {
    expect(
      combineQueryLoadingStates([
        { isLoading: true, isFetching: true, data: null },
      ]),
    ).toEqual({ isInitialLoading: true, isRefreshing: false });
  });

  it('ignore un booléen false : ce n’est pas une donnée absente', () => {
    expect(
      combineQueryLoadingStates([
        { isLoading: true, isFetching: false, data: false },
      ]),
    ).toEqual({ isInitialLoading: false, isRefreshing: false });
  });

  it('ignore un tableau vide : une réponse réussie sans ligne n’est pas un chargement', () => {
    expect(
      combineQueryLoadingStates([
        { isLoading: true, isFetching: false, data: [] },
      ]),
    ).toEqual({ isInitialLoading: false, isRefreshing: false });
  });

  it('ne compte pas un chargement initial si la requête n’est pas en chargement', () => {
    expect(
      combineQueryLoadingStates([
        { isLoading: false, isFetching: false, data: null },
      ]),
    ).toEqual({ isInitialLoading: false, isRefreshing: false });
  });

  it('compte un refresh quand des données sont déjà présentes', () => {
    expect(
      combineQueryLoadingStates([
        { isLoading: false, isFetching: true, data: { id: 1 } },
      ]),
    ).toEqual({ isInitialLoading: false, isRefreshing: true });
  });
});
