import { getApiBaseUrl } from '../utils/apiConfig';
import { AppFontFamily } from '../utils/chartConfig';
import type { TradingAccount } from './tradingAccounts';
import { parseCreationOptions, serializeCredential, splitChallengeResponse } from '../utils/webauthn';
import { fetchWithAuth } from './apiClient';

export interface User {
  id: number;
  email: string;
  username: string;
  first_name: string;
  last_name: string;
  role: 'user' | 'admin';
  is_verified: boolean;
  is_active: boolean;
  is_admin: boolean;
  is_regular_user: boolean;
  email_change_pending?: string | null;
  created_at: string;
  updated_at: string;
  last_login?: string;
  trades_count?: number;
}

export interface PaginatedUsersResponse {
  count: number;
  next: string | null;
  previous: string | null;
  results: User[];
}

export interface UserUpdateData {
  first_name?: string;
  last_name?: string;
  username?: string;
  role?: 'user' | 'admin';
  is_verified?: boolean;
  is_active?: boolean;
}

export interface PasswordChangeData {
  old_password: string;
  new_password: string;
  new_password_confirm: string;
}

export interface PrivacyOverrides {
  [pageContext: string]: {
    [field: string]: boolean | null;
  };
}

/** Aligné sur `StoredPeriodV1` (frontend/src/utils/periodPresetRanges.ts) */
export interface JournalPeriodStored {
  preset: string;
  start?: string;
  end?: string;
}

/** Clés = id de compte en chaîne ou `"all"` ; valeurs = id stratégie ou `null` (toutes) */
export type JournalPositionStrategiesMap = Record<string, number | null>;

export interface AppSettings {
  premium_restrictions_enabled: boolean;
  updated_at?: string;
}

export interface BootstrapPayload {
  preferences: UserPreferences | null;
  app_settings: AppSettings;
  default_account: TradingAccount | null;
  has_accounts: boolean;
  _errors?: Record<string, string>;
}

export interface UserPreferences {
  language: 'fr' | 'en' | 'es' | 'de' | 'it' | 'pt' | 'ja' | 'ko' | 'zh';
  timezone: string;
  date_format: 'US' | 'EU';
  number_format: 'point' | 'comma';
  /** ISO 4217 — défaut pour rentabilité activité trading */
  default_currency?: string;
  theme: 'light' | 'dark' | 'system';
  font_size: 'small' | 'medium' | 'large';
  font_family: AppFontFamily;
  sidebar_collapsed?: boolean;
  email_goal_alerts?: boolean;
  items_per_page?: number;
  privacy_overrides?: PrivacyOverrides;
  import_guide_collapsed?: boolean;
  show_pre_market?: boolean;
  journal_period?: JournalPeriodStored | null;
  journal_position_strategies?: JournalPositionStrategiesMap | null;
  /** Agrégats / graphiques : net (défaut API) ou gross (PnL brut). */
  pnl_display?: 'net' | 'gross';
  /** Market Replay : échelle de prix logarithmique. */
  market_replay_logarithmic?: boolean;
  /** Market Replay : autofit continu pendant la lecture. */
  market_replay_autofit?: boolean;
  /** Journal quotidien : afficher le mini-éditeur de tableau. */
  daily_journal_table_editor?: boolean;
  /** Journal quotidien : vue grille ou liste. */
  daily_journal_view_mode?: 'grid' | 'list';
  /** Questions du jour : section des positions repliée. */
  journal_questions_positions_collapsed?: boolean;
  /** Progression des tutoriels (slug → status / stepIndex). */
  tutorials_progress?: Record<
    string,
    { status: string; stepIndex?: number; updatedAt?: string }
  >;
  /** Coupe uniquement le prompt auto first-login / bannière. */
  tutorials_auto_prompt_dismissed?: boolean;
  /** Tri ledger activité trading par onglet (debit/credit/tax). */
  trading_activity_ledger_sort?: {
    debit?: { field: string; direction: 'asc' | 'desc' };
    credit?: { field: string; direction: 'asc' | 'desc' };
    tax?: { field: string; direction: 'asc' | 'desc' };
  };
  created_at?: string;
  updated_at?: string;
}

export interface ActiveSession {
  jti: string;
  created_at: string;
  expires_at: string;
  is_current: boolean;
  device_info?: string;
}

export interface LoginHistoryEntry {
  date: string;
  ip_address?: string;
  user_agent?: string;
  success: boolean;
  method?: string;
  method_label?: string;
}

export interface PasskeyInfo {
  id: number | string;
  label: string;
  created_at: string;
  last_used_at: string | null;
  transports: string[];
}

export interface AccountSecurityStatus {
  passkey_enabled: boolean;
  passkeys: PasskeyInfo[];
  totp_enabled: boolean;
  totp_pending: boolean;
  backup_codes_remaining: number;
  recovery_pending: boolean;
  recovery_usable_from: string | null;
  recovery_expires_at: string | null;
}

class UserService {
  private readonly BASE_URL = getApiBaseUrl();

  // Récupérer la liste des utilisateurs avec pagination (admin seulement)
  async getUsers(page: number = 1, pageSize: number = 10): Promise<PaginatedUsersResponse> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/admin/users/?page=${page}&page_size=${pageSize}`);

    if (!response.ok) {
      throw new Error('Erreur lors de la récupération des utilisateurs');
    }

    return response.json();
  }

  // Récupérer tous les utilisateurs (admin seulement) - pour compatibilité
  async getAllUsers(): Promise<User[]> {
    let allUsers: User[] = [];
    let page = 1;
    let hasNextPage = true;

    while (hasNextPage) {
      const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/admin/users/?page=${page}&page_size=100`);

      if (!response.ok) {
        throw new Error('Erreur lors de la récupération des utilisateurs');
      }

      const data = await response.json();
      
      // Ajouter les utilisateurs de cette page
      if (data.results && Array.isArray(data.results)) {
        allUsers = [...allUsers, ...data.results];
      }
      
      // Vérifier s'il y a une page suivante
      hasNextPage = !!data.next;
      page++;
      
      // Sécurité : éviter les boucles infinies
      if (page > 100) {
        console.warn('Limite de pages atteinte (100)');
        break;
      }
    }

    return allUsers;
  }

  // Récupérer un utilisateur spécifique (admin seulement)
  async getUser(id: number): Promise<User> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/admin/users/${id}/`);

    if (!response.ok) {
      throw new Error('Erreur lors de la récupération de l\'utilisateur');
    }

    return response.json();
  }

  // Mettre à jour un utilisateur (admin seulement)
  async updateUser(id: number, data: UserUpdateData): Promise<User> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/admin/users/${id}/`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Erreur lors de la mise à jour de l\'utilisateur');
    }

    return response.json();
  }

  // Supprimer un utilisateur (admin seulement)
  async deleteUser(id: number): Promise<void> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/admin/users/${id}/`, { method: 'DELETE' });

    if (!response.ok) {
      throw new Error('Erreur lors de la suppression de l\'utilisateur');
    }
  }

  // Suppression en masse d'utilisateurs (admin seulement)
  async bulkDeleteUsers(userIds: number[]): Promise<{ 
    message: string;
    results: Array<{
      user_id: number;
      user_email: string;
      status: string;
      deleted_data: any;
    }>;
    errors: any[];
  }> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/admin/users/bulk-delete/`, {
      method: 'POST',
      body: JSON.stringify({ user_ids: userIds }),
    });

    if (!response.ok) {
      throw new Error('Erreur lors de la suppression en masse');
    }

    return response.json();
  }

  // Aperçu avant suppression d'un utilisateur
  async getUserDeletionPreview(id: number): Promise<any> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/admin/users/${id}/deletion-preview/`);

    if (!response.ok) {
      throw new Error('Erreur lors de l\'aperçu de suppression');
    }

    return response.json();
  }

  // Récupérer le profil de l'utilisateur connecté
  async getCurrentUserProfile(): Promise<User> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/profile/`);

    if (!response.ok) {
      throw new Error('Erreur lors de la récupération du profil');
    }

    return response.json();
  }

  // Mettre à jour le profil de l'utilisateur connecté
  async resendEmailChangeConfirmation(): Promise<{ message: string; email_change_pending: string }> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/auth/email-change/resend/`, {
      method: 'POST',
      body: JSON.stringify({}),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || 'Impossible de renvoyer le lien de confirmation');
    }
    return data;
  }

  async updateCurrentUserProfile(
    data: Partial<UserUpdateData & { email?: string; current_password?: string }>,
  ): Promise<{ message: string; user: User; email_change_pending?: string }> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/profile/`, {
      method: 'PUT',
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(
        errorData.detail ||
          errorData.current_password?.[0] ||
          errorData.email?.[0] ||
          'Erreur lors de la mise à jour du profil',
      );
    }

    return response.json();
  }

  // Changer le mot de passe de l'utilisateur connecté
  async changePassword(data: PasswordChangeData): Promise<void> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/profile/change-password/`, {
      method: 'POST',
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Erreur lors du changement de mot de passe');
    }
  }

  // Supprimer le compte de l'utilisateur connecté
  async deleteCurrentUserAccount(): Promise<void> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/profile/`, { method: 'DELETE' });

    if (!response.ok) {
      throw new Error('Erreur lors de la suppression du compte');
    }
  }

  // Récupérer les permissions de l'utilisateur connecté
  async getUserPermissions(): Promise<{
    user_id: number;
    role: string;
    permissions: string[];
    is_admin: boolean;
  }> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/permissions/`);

    if (!response.ok) {
      throw new Error('Erreur lors de la récupération des permissions');
    }

    return response.json();
  }

  // Récupérer les préférences de l'utilisateur
  async getPreferences(): Promise<UserPreferences> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/preferences/`);

    if (!response.ok) {
      const error = new Error('Erreur lors de la récupération des préférences') as any;
      error.response = { status: response.status };
      throw error;
    }

    return response.json();
  }

  async getAppSettings(): Promise<AppSettings> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/app-settings/`);

    if (!response.ok) {
      throw new Error('Erreur lors de la récupération des paramètres application');
    }

    return response.json();
  }

  async getBootstrap(): Promise<BootstrapPayload> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/bootstrap/`);

    if (!response.ok) {
      throw new Error('Erreur lors du chargement bootstrap');
    }

    return response.json();
  }

  async updateAppSettings(data: Partial<AppSettings>): Promise<AppSettings> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/app-settings/`, {
      method: 'PUT',
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.detail || 'Erreur lors de la mise à jour des paramètres application');
    }

    const result = await response.json();
    return result.app_settings || result;
  }

  // Mettre à jour les préférences de l'utilisateur
  async updatePreferences(data: Partial<UserPreferences>): Promise<UserPreferences> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/preferences/`, {
      method: 'PUT',
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Erreur lors de la mise à jour des préférences');
    }

    const result = await response.json();
    return result.preferences || result;
  }

  // Récupérer les sessions actives
  async getActiveSessions(): Promise<ActiveSession[]> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/sessions/`);

    if (!response.ok) {
      throw new Error('Erreur lors de la récupération des sessions');
    }

    return response.json();
  }

  // Déconnecter une session spécifique
  async revokeSession(jti: string): Promise<void> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/sessions/`, {
      method: 'POST',
      body: JSON.stringify({ jti }),
    });

    if (!response.ok) {
      throw new Error('Erreur lors de la déconnexion de la session');
    }
  }

  // Déconnecter toutes les autres sessions
  async revokeAllOtherSessions(): Promise<void> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/sessions/`, {
      method: 'POST',
      body: JSON.stringify({}),
    });

    if (!response.ok) {
      throw new Error('Erreur lors de la déconnexion des sessions');
    }
  }

  // Récupérer l'historique des connexions
  async getLoginHistory(limit: number = 50): Promise<LoginHistoryEntry[]> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/login-history/?limit=${limit}`);

    if (!response.ok) {
      throw new Error('Erreur lors de la récupération de l\'historique');
    }

    return response.json();
  }

  async getSecurityStatus(): Promise<AccountSecurityStatus> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/security/`);
    if (!response.ok) {
      throw new Error('Erreur lors du chargement de la sécurité');
    }
    return response.json();
  }

  async beginPasskeyRegistration(password: string, code?: string): Promise<{ challengeId: string; options: any }> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/security/passkey/register/begin/`, {
      method: 'POST',
      body: JSON.stringify({ password, ...(code ? { code } : {}) }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || "Impossible de démarrer l'enregistrement de la passkey");
    }
    return splitChallengeResponse(data);
  }

  async finishPasskeyRegistration(
    password: string,
    challengeId: string,
    credential: Record<string, unknown>,
    label?: string,
  ): Promise<AccountSecurityStatus | undefined> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/security/passkey/register/finish/`, {
      method: 'POST',
      body: JSON.stringify({
        password,
        challenge_id: challengeId,
        credential,
        ...(label ? { label } : {}),
      }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || "Impossible d'enregistrer la passkey");
    }
    return data.status;
  }

  /** Enregistre une passkey : begin -> navigator.credentials.create -> finish. */
  async registerPasskey(password: string, label?: string, code?: string): Promise<AccountSecurityStatus | undefined> {
    const { challengeId, options } = await this.beginPasskeyRegistration(password, code);
    const credential = await navigator.credentials.create({
      publicKey: parseCreationOptions(options),
    });
    if (!credential) {
      throw new Error('Enregistrement de la passkey annulé');
    }
    return this.finishPasskeyRegistration(password, challengeId, serializeCredential(credential), label);
  }

  async deletePasskey(
    password: string,
    passkeyId: number | string,
    code?: string,
  ): Promise<AccountSecurityStatus | undefined> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/security/passkey/delete/`, {
      method: 'POST',
      body: JSON.stringify({ password, passkey_id: passkeyId, ...(code ? { code } : {}) }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || 'Impossible de supprimer la passkey');
    }
    return data.status;
  }

  async beginTotp(password: string): Promise<{ secret: string; otpauth_uri: string; qr_data_url: string }> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/security/totp/begin/`, {
      method: 'POST',
      body: JSON.stringify({ password }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || 'Impossible de démarrer le 2FA');
    }
    return data;
  }

  async confirmTotp(
    password: string,
    code: string,
  ): Promise<{ backup_codes: string[]; status: AccountSecurityStatus }> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/security/totp/confirm/`, {
      method: 'POST',
      body: JSON.stringify({ password, code }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || 'Code invalide');
    }
    return data;
  }

  async disableTotp(password: string, code: string): Promise<AccountSecurityStatus> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/security/totp/disable/`, {
      method: 'POST',
      body: JSON.stringify({ password, code }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || 'Impossible de désactiver le 2FA');
    }
    return data.status;
  }

  async cancelPendingTotp(password: string): Promise<AccountSecurityStatus> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/security/totp/cancel-pending/`, {
      method: 'POST',
      body: JSON.stringify({ password }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || 'Impossible d\'annuler la configuration 2FA');
    }
    return data.status;
  }

  async regenerateBackupCodes(
    password: string,
    code: string,
  ): Promise<{ backup_codes: string[]; status: AccountSecurityStatus }> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/security/backup-codes/regenerate/`, {
      method: 'POST',
      body: JSON.stringify({ password, code }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || 'Impossible de régénérer les codes');
    }
    return data;
  }

  // Exporter toutes les données de l'utilisateur
  async exportData(): Promise<Blob> {
    const response = await fetchWithAuth(`${this.BASE_URL}/api/accounts/export-data/`);

    if (!response.ok) {
      throw new Error('Erreur lors de l\'export des données');
    }

    return response.blob();
  }
}

export const userService = new UserService();
export default userService;
