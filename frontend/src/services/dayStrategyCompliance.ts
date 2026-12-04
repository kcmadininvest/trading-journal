import { invalidateTradeDerived } from '../lib/dataDomains';
import { getApiBaseUrl } from '../utils/apiConfig';
import { fetchWithAuth } from './apiClient';

export interface DayStrategyCompliance {
  id: number;
  user: number;
  user_username: string;
  date: string;
  trading_account: number | null;
  trading_account_name: string | null;
  strategy_respected: boolean | null;
  dominant_emotions: string[];
  session_rating: number | null;
  emotion_details: string;
  possible_improvements: string;
  screenshot_url: string;
  screenshot_thumbnail_url: string;
  video_url: string;
  emotions_display: string;
  created_at: string;
  updated_at: string;
}

class DayStrategyComplianceService {
  private readonly BASE_URL = getApiBaseUrl();
  private baseUrl = `${this.BASE_URL}/api/trades/day-strategy-compliances`;

  /**
   * Récupère toutes les compliances de l'utilisateur connecté
   */
  async list(params?: {
    date?: string;
    strategy_respected?: boolean;
    trading_account?: number;
  }): Promise<DayStrategyCompliance[]> {
    const queryParams = new URLSearchParams();
    if (params?.date) queryParams.append('date', params.date);
    if (params?.strategy_respected !== undefined) {
      queryParams.append('strategy_respected', params.strategy_respected.toString());
    }
    if (params?.trading_account) {
      queryParams.append('trading_account', params.trading_account.toString());
    }

    const url = queryParams.toString() 
      ? `${this.baseUrl}/?${queryParams.toString()}`
      : `${this.baseUrl}/`;

    const response = await fetchWithAuth(url, {
      method: 'GET',
    });

    if (!response.ok) {
      throw new Error(`Erreur lors de la récupération des compliances: ${response.statusText}`);
    }

    return response.json();
  }

  /**
   * Récupère une compliance pour une date spécifique
   */
  async byDate(date: string, tradingAccount?: number): Promise<DayStrategyCompliance | null> {
    const queryParams = new URLSearchParams();
    queryParams.append('date', date);
    if (tradingAccount) {
      queryParams.append('trading_account', tradingAccount.toString());
    }

    const url = `${this.baseUrl}/by_date/?${queryParams.toString()}`;

    const response = await fetchWithAuth(url, {
      method: 'GET',
    });

    // Gérer les cas où il n'y a pas de compliance (404 ou 200 avec null)
    if (response.status === 404) {
      return null;
    }

    if (!response.ok) {
      throw new Error(`Erreur lors de la récupération de la compliance: ${response.statusText}`);
    }

    const data = await response.json();
    // Si la réponse est null ou vide, retourner null
    return data || null;
  }

  /**
   * Crée une nouvelle compliance
   */
  async create(data: Omit<DayStrategyCompliance, 'id' | 'user' | 'user_username' | 'trading_account_name' | 'emotions_display' | 'created_at' | 'updated_at'>): Promise<DayStrategyCompliance> {
    const response = await fetchWithAuth(this.baseUrl + '/', {
      method: 'POST',
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: response.statusText }));
      throw new Error(error.detail || `Erreur lors de la création de la compliance: ${response.statusText}`);
    }

    const created = await response.json();
    invalidateTradeDerived();
    return created;
  }

  /**
   * Met à jour une compliance existante
   */
  async update(id: number, data: Partial<Omit<DayStrategyCompliance, 'id' | 'user' | 'user_username' | 'trading_account_name' | 'emotions_display' | 'created_at' | 'updated_at'>>): Promise<DayStrategyCompliance> {
    const response = await fetchWithAuth(`${this.baseUrl}/${id}/`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: response.statusText }));
      throw new Error(error.detail || `Erreur lors de la mise à jour de la compliance: ${response.statusText}`);
    }

    const updated = await response.json();
    invalidateTradeDerived();
    return updated;
  }

  /**
   * Supprime une compliance
   */
  async delete(id: number): Promise<void> {
    const response = await fetchWithAuth(`${this.baseUrl}/${id}/`, {
      method: 'DELETE',
    });

    if (!response.ok) {
      throw new Error(`Erreur lors de la suppression de la compliance: ${response.statusText}`);
    }
    invalidateTradeDerived();
  }
}

export const dayStrategyComplianceService = new DayStrategyComplianceService();

