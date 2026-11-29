import React, { useState, useEffect, useMemo, useCallback } from 'react';
import userService, { UserPreferences, ActiveSession, LoginHistoryEntry, PasswordChangeData } from '../services/userService';
import { TRADING_CURRENCY_CODES } from '../constants/tradingCurrencies';
import authService from '../services/auth';
import { changeLanguage } from '../i18n/config';
import { useTranslation as useI18nTranslation } from 'react-i18next';
import { usePreferences } from '../hooks/usePreferences';
import { CustomSelect } from '../components/common/CustomSelect';
import { GroupedSelect } from '../components/common/GroupedSelect';
import PaginationControls from '../components/ui/PaginationControls';
import DeleteConfirmModal from '../components/ui/DeleteConfirmModal';

import { SettingsLayout } from '../components/settings/SettingsLayout';
import { SettingsSidebar } from '../components/settings/SettingsSidebar';
import { SettingsSection } from '../components/settings/SettingsSection';
import { SettingsInput } from '../components/settings/SettingsInput';
import { PasswordStrengthMeter } from '../components/settings/PasswordStrengthMeter';
import { SessionCard } from '../components/settings/SessionCard';
import { DangerZoneCard } from '../components/settings/DangerZoneCard';
import { SettingsToast } from '../components/settings/SettingsToast';
import { IntegrationsSection } from '../components/settings/IntegrationsSection';
import { JournalQuestionsSettings } from '../components/settings/JournalQuestionsSettings';
import { AccountSecuritySection } from '../components/settings/AccountSecuritySection';
import {
  AppFontFamily,
  applyAppFontFamily,
  getAppFontOptions,
  storeAppFontFamily,
  syncChartFontFamily,
} from '../utils/chartConfig';
import { Chart } from 'chart.js';

const TIMEZONE_GROUPS = [
  {
    label: 'Europe',
    options: [
      { value: 'Europe/Paris', label: 'Paris' },
      { value: 'Europe/London', label: 'London' },
      { value: 'Europe/Berlin', label: 'Berlin' },
      { value: 'Europe/Madrid', label: 'Madrid' },
      { value: 'Europe/Rome', label: 'Rome' },
      { value: 'Europe/Amsterdam', label: 'Amsterdam' },
      { value: 'Europe/Brussels', label: 'Brussels' },
      { value: 'Europe/Zurich', label: 'Zurich' },
      { value: 'Europe/Vienna', label: 'Vienna' },
      { value: 'Europe/Stockholm', label: 'Stockholm' },
      { value: 'Europe/Oslo', label: 'Oslo' },
      { value: 'Europe/Copenhagen', label: 'Copenhagen' },
      { value: 'Europe/Helsinki', label: 'Helsinki' },
      { value: 'Europe/Warsaw', label: 'Warsaw' },
      { value: 'Europe/Prague', label: 'Prague' },
      { value: 'Europe/Budapest', label: 'Budapest' },
      { value: 'Europe/Athens', label: 'Athens' },
      { value: 'Europe/Bucharest', label: 'Bucharest' },
      { value: 'Europe/Sofia', label: 'Sofia' },
      { value: 'Europe/Istanbul', label: 'Istanbul' },
      { value: 'Europe/Moscow', label: 'Moscow' },
    ],
  },
  {
    label: 'Americas',
    options: [
      { value: 'America/New_York', label: 'New York (EST)' },
      { value: 'America/Chicago', label: 'Chicago (CST)' },
      { value: 'America/Denver', label: 'Denver (MST)' },
      { value: 'America/Los_Angeles', label: 'Los Angeles (PST)' },
      { value: 'America/Anchorage', label: 'Anchorage' },
      { value: 'America/Toronto', label: 'Toronto' },
      { value: 'America/Vancouver', label: 'Vancouver' },
      { value: 'America/Montreal', label: 'Montreal' },
      { value: 'America/Mexico_City', label: 'Mexico City' },
      { value: 'America/Bogota', label: 'Bogota' },
      { value: 'America/Lima', label: 'Lima' },
      { value: 'America/Santiago', label: 'Santiago' },
      { value: 'America/Buenos_Aires', label: 'Buenos Aires' },
      { value: 'America/Sao_Paulo', label: 'São Paulo' },
      { value: 'America/Caracas', label: 'Caracas' },
      { value: 'America/Havana', label: 'Havana' },
      { value: 'America/Panama', label: 'Panama' },
    ],
  },
  {
    label: 'Asia',
    options: [
      { value: 'Asia/Tokyo', label: 'Tokyo' },
      { value: 'Asia/Shanghai', label: 'Shanghai' },
      { value: 'Asia/Hong_Kong', label: 'Hong Kong' },
      { value: 'Asia/Singapore', label: 'Singapore' },
      { value: 'Asia/Seoul', label: 'Seoul' },
      { value: 'Asia/Taipei', label: 'Taipei' },
      { value: 'Asia/Bangkok', label: 'Bangkok' },
      { value: 'Asia/Jakarta', label: 'Jakarta' },
      { value: 'Asia/Manila', label: 'Manila' },
      { value: 'Asia/Kuala_Lumpur', label: 'Kuala Lumpur' },
      { value: 'Asia/Ho_Chi_Minh', label: 'Ho Chi Minh' },
      { value: 'Asia/Kolkata', label: 'Kolkata' },
      { value: 'Asia/Dubai', label: 'Dubai' },
      { value: 'Asia/Riyadh', label: 'Riyadh' },
      { value: 'Asia/Tel_Aviv', label: 'Tel Aviv' },
      { value: 'Asia/Karachi', label: 'Karachi' },
      { value: 'Asia/Dhaka', label: 'Dhaka' },
      { value: 'Asia/Kathmandu', label: 'Kathmandu' },
      { value: 'Asia/Colombo', label: 'Colombo' },
    ],
  },
  {
    label: 'Pacific',
    options: [
      { value: 'Australia/Sydney', label: 'Sydney' },
      { value: 'Australia/Melbourne', label: 'Melbourne' },
      { value: 'Australia/Brisbane', label: 'Brisbane' },
      { value: 'Australia/Perth', label: 'Perth' },
      { value: 'Australia/Adelaide', label: 'Adelaide' },
      { value: 'Pacific/Auckland', label: 'Auckland' },
      { value: 'Pacific/Fiji', label: 'Fiji' },
      { value: 'Pacific/Honolulu', label: 'Honolulu' },
      { value: 'Pacific/Guam', label: 'Guam' },
    ],
  },
  {
    label: 'Africa',
    options: [
      { value: 'Africa/Cairo', label: 'Cairo' },
      { value: 'Africa/Johannesburg', label: 'Johannesburg' },
      { value: 'Africa/Lagos', label: 'Lagos' },
      { value: 'Africa/Nairobi', label: 'Nairobi' },
      { value: 'Africa/Casablanca', label: 'Casablanca' },
      { value: 'Africa/Algiers', label: 'Algiers' },
      { value: 'Africa/Tunis', label: 'Tunis' },
    ],
  },
  {
    label: 'Atlantic',
    options: [
      { value: 'Atlantic/Reykjavik', label: 'Reykjavik' },
      { value: 'Atlantic/Azores', label: 'Azores' },
      { value: 'Atlantic/Cape_Verde', label: 'Cape Verde' },
    ],
  },
];

type SettingsInitialSnapshot = {
  profile: {
    first_name: string;
    last_name: string;
    email: string;
    username: string;
  };
  preferences: UserPreferences;
};

type SettingsTabId = 'profile' | 'security' | 'trading' | 'display' | 'questions' | 'data';
type QuestionsSectionId = 'templates' | 'day' | 'position';

const SETTINGS_TABS: readonly SettingsTabId[] = [
  'profile',
  'security',
  'trading',
  'display',
  'questions',
  'data',
];
const QUESTIONS_SECTIONS: readonly QuestionsSectionId[] = ['templates', 'day', 'position'];

function readSettingsHash(): { tab: SettingsTabId; section: QuestionsSectionId } {
  const raw = window.location.hash.replace(/^#/, '');
  const qIndex = raw.indexOf('?');
  const params = new URLSearchParams(qIndex >= 0 ? raw.slice(qIndex + 1) : '');
  const tab = params.get('tab');
  const section = params.get('section');
  return {
    tab: (SETTINGS_TABS as readonly string[]).includes(tab || '') ? (tab as SettingsTabId) : 'profile',
    section: (QUESTIONS_SECTIONS as readonly string[]).includes(section || '')
      ? (section as QuestionsSectionId)
      : 'templates',
  };
}

type SettingsPageProps = {
  premiumRestrictionsEnabled: boolean;
  onPremiumRestrictionsChange: (enabled: boolean) => Promise<void>;
};

const SettingsPage: React.FC<SettingsPageProps> = ({
  premiumRestrictionsEnabled,
  onPremiumRestrictionsChange,
}) => {
  const { t } = useI18nTranslation();
  const { mergePreferences, preferences: contextPreferences } = usePreferences();
  const [activeTab, setActiveTab] = useState<SettingsTabId>(() => readSettingsHash().tab);
  const [questionsSection, setQuestionsSection] = useState<QuestionsSectionId>(
    () => readSettingsHash().section
  );
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [initialData, setInitialData] = useState<SettingsInitialSnapshot | null>(null);

  // Profil
  const [profile, setProfile] = useState({
    first_name: '',
    last_name: '',
    email: '',
    username: '',
  });
  const [emailChangePassword, setEmailChangePassword] = useState('');
  const [pendingEmailChange, setPendingEmailChange] = useState<string | null>(null);
  const emailChanged =
    initialData !== null &&
    profile.email.trim().toLowerCase() !== (initialData.profile.email || '').trim().toLowerCase();

  // Préférences
  const [preferences, setPreferences] = useState<UserPreferences>({
    language: 'fr',
    timezone: 'Europe/Paris',
    date_format: 'EU',
    number_format: 'comma',
    default_currency: 'USD',
    theme: 'light',
    font_size: 'medium',
    font_family: 'inter',
    email_goal_alerts: true,
    show_pre_market: false,
    pnl_display: 'net',
    market_replay_logarithmic: false,
    market_replay_autofit: false,
    daily_journal_table_editor: true,
    daily_journal_view_mode: 'grid',
  });

  // Sécurité
  const [passwordForm, setPasswordForm] = useState({
    old_password: '',
    new_password: '',
    new_password_confirm: '',
  });
  const [sessions, setSessions] = useState<ActiveSession[]>([]);
  const [loginHistory, setLoginHistory] = useState<LoginHistoryEntry[]>([]);
  const [historyPage, setHistoryPage] = useState(1);
  const [historyPageSize, setHistoryPageSize] = useState(5);
  const [showAllSessions, setShowAllSessions] = useState(false);
  const [showAllHistory, setShowAllHistory] = useState(false);
  const [showRevokeSessionModal, setShowRevokeSessionModal] = useState(false);
  const [revokeSessionJti, setRevokeSessionJti] = useState<string | null>(null);
  const [showRevokeAllSessionsModal, setShowRevokeAllSessionsModal] = useState(false);
  const [revokeLoading, setRevokeLoading] = useState(false);
  const [isAdmin, setIsAdmin] = useState(false);
  const [premiumToggleLoading, setPremiumToggleLoading] = useState(false);

  const loadData = async () => {
    setLoading(true);
    try {
      const userProfile = await userService.getCurrentUserProfile();
      const profileData = {
        first_name: userProfile.first_name || '',
        last_name: userProfile.last_name || '',
        email: userProfile.email || '',
        username: userProfile.username || '',
      };
      setProfile(profileData);
      setPendingEmailChange(userProfile.email_change_pending || null);
      setIsAdmin(Boolean(userProfile.is_admin));

      try {
        const prefs = await userService.getPreferences();
        setPreferences(prefs);
        setInitialData({ profile: profileData, preferences: prefs });
      } catch {
        setInitialData({ profile: profileData, preferences });
      }

      loadSecurityData();
    } catch (error: any) {
      showMessage('error', error.message || t('common:error'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const { profileDirty, prefsDirty, hasUnsavedChanges } = useMemo(() => {
    if (!initialData) {
      return { profileDirty: false, prefsDirty: false, hasUnsavedChanges: false };
    }
    const profileDirty =
      JSON.stringify(profile) !== JSON.stringify(initialData.profile);
    const prefsDirty =
      JSON.stringify(preferences) !== JSON.stringify(initialData.preferences);
    return {
      profileDirty,
      prefsDirty,
      hasUnsavedChanges: profileDirty || prefsDirty,
    };
  }, [profile, preferences, initialData]);

  useEffect(() => {
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      if (!hasUnsavedChanges) return;
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, [hasUnsavedChanges]);

  const loadSecurityData = async () => {
    try {
      const [sessionsData, historyData] = await Promise.all([
        userService.getActiveSessions(),
        userService.getLoginHistory(50),
      ]);
      setSessions(sessionsData);
      setLoginHistory(historyData);
    } catch (error: any) {
      console.error('Erreur lors du chargement des données de sécurité:', error);
    }
  };

  const showMessage = useCallback((type: 'success' | 'error', text: string) => {
    setMessage({ type, text });
  }, []);

  const handlePremiumRestrictionsToggle = async () => {
    if (!isAdmin || premiumToggleLoading) return;
    setPremiumToggleLoading(true);
    try {
      await onPremiumRestrictionsChange(!premiumRestrictionsEnabled);
      showMessage('success', t('settings:premiumRestrictionsUpdated'));
    } catch (error: unknown) {
      const messageText =
        error instanceof Error ? error.message : t('settings:premiumRestrictionsUpdateError');
      showMessage('error', messageText);
    } finally {
      setPremiumToggleLoading(false);
    }
  };

  const applyPreferencesServerResponse = (updatedPreferences: UserPreferences) => {
    mergePreferences(updatedPreferences);
    if (updatedPreferences.font_size) {
      const root = document.documentElement;
      root.classList.remove('font-size-small', 'font-size-medium', 'font-size-large');
      root.classList.add(`font-size-${updatedPreferences.font_size}`);
      try {
        localStorage.setItem('font_size', updatedPreferences.font_size);
      } catch {
        /* ignore */
      }
    }
    if (updatedPreferences.font_family) {
      const fontStack = applyAppFontFamily(updatedPreferences.font_family);
      syncChartFontFamily(fontStack);
      Chart.defaults.font.family = fontStack;
      storeAppFontFamily(updatedPreferences.font_family);
    }
    if (updatedPreferences.theme) {
      try {
        localStorage.setItem('theme', updatedPreferences.theme);
      } catch {
        /* ignore */
      }
    }
    if (updatedPreferences.language) {
      changeLanguage(updatedPreferences.language);
    }
    window.dispatchEvent(new CustomEvent('preferences:updated'));
  };

  const persistProfile = async (options?: { quietSuccess?: boolean }): Promise<boolean> => {
    if (emailChanged && !emailChangePassword.trim()) {
      showMessage('error', t('settings:emailChangePasswordRequired'));
      return false;
    }
    try {
      const result = await userService.updateCurrentUserProfile(
        emailChanged ? { ...profile, current_password: emailChangePassword } : profile,
      );
      setEmailChangePassword('');
      const pending =
        result.email_change_pending || result.user?.email_change_pending || null;
      setPendingEmailChange(pending);
      if (pending) {
        showMessage('success', t('settings:emailChangePending', { email: pending }));
      } else if (!options?.quietSuccess) {
        showMessage('success', t('settings:profileUpdated'));
      }
      if (result.user) {
        authService.updateUser(result.user);
        window.dispatchEvent(
          new CustomEvent('user:profile-updated', {
            detail: { user: result.user },
          })
        );
      }
      // L'email affiché reste l'adresse actuelle tant que le lien n'est pas confirmé.
      const savedProfile = { ...profile, email: result.user?.email ?? profile.email };
      setProfile(savedProfile);
      setInitialData((prev: SettingsInitialSnapshot | null) =>
        prev ? { ...prev, profile: savedProfile } : null
      );
      return true;
    } catch (error: any) {
      showMessage('error', error.message || t('settings:errorProfileUpdate'));
      return false;
    }
  };

  const persistPreferences = async (options?: { quietSuccess?: boolean }): Promise<boolean> => {
    try {
      // Ne pas écraser un dismiss auto-prompt déjà true en contexte
      // avec un state local Settings chargé avant « Ne plus proposer ».
      const payload: UserPreferences = {
        ...preferences,
        tutorials_auto_prompt_dismissed:
          Boolean(contextPreferences.tutorials_auto_prompt_dismissed) ||
          Boolean(preferences.tutorials_auto_prompt_dismissed),
      };
      const updatedPreferences = await userService.updatePreferences(payload);
      if (!options?.quietSuccess) {
        showMessage('success', t('settings:preferencesUpdated'));
      }
      applyPreferencesServerResponse(updatedPreferences);
      setPreferences(updatedPreferences);
      setInitialData((prev: SettingsInitialSnapshot | null) =>
        prev ? { ...prev, preferences: updatedPreferences } : null
      );
      return true;
    } catch (error: any) {
      showMessage('error', error.message || t('settings:errorPreferencesUpdate'));
      return false;
    }
  };

  const handleProfileUpdate = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setLoading(true);
    try {
      await persistProfile();
    } finally {
      setLoading(false);
    }
  };

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    if (passwordForm.new_password !== passwordForm.new_password_confirm) {
      showMessage('error', t('settings:passwordMismatch'));
      return;
    }
    setLoading(true);
    try {
      await userService.changePassword(passwordForm as PasswordChangeData);
      showMessage('success', t('settings:passwordUpdated'));
      setPasswordForm({ old_password: '', new_password: '', new_password_confirm: '' });
    } catch (error: any) {
      showMessage('error', error.message || t('settings:errorPasswordChange'));
    } finally {
      setLoading(false);
    }
  };

  const handleSaveChanges = async () => {
    if (!initialData) return;
    if (!profileDirty && !prefsDirty) return;

    const bothDirtyAtStart = profileDirty && prefsDirty;
    setLoading(true);
    try {
      let snapshot = initialData;
      if (profileDirty) {
        const ok = await persistProfile({ quietSuccess: bothDirtyAtStart });
        if (!ok) return;
        snapshot = { ...snapshot, profile: { ...profile } };
      }
      const prefsStillDirty =
        JSON.stringify(preferences) !== JSON.stringify(snapshot.preferences);
      if (prefsStillDirty) {
        const ok = await persistPreferences({ quietSuccess: bothDirtyAtStart });
        if (!ok) return;
      }
      if (bothDirtyAtStart) {
        showMessage('success', t('settings:allChangesSaved'));
      }
    } finally {
      setLoading(false);
    }
  };

  const handleDiscardChanges = () => {
    if (initialData) {
      setProfile(initialData.profile);
      setEmailChangePassword('');
      setPreferences(initialData.preferences);
      mergePreferences({ ...initialData.preferences });
    }
  };

  const handleRevokeSession = (jti: string) => {
    setRevokeSessionJti(jti);
    setShowRevokeSessionModal(true);
  };

  const confirmRevokeSession = async () => {
    if (!revokeSessionJti) return;
    setRevokeLoading(true);
    try {
      await userService.revokeSession(revokeSessionJti);
      showMessage('success', t('settings:sessionRevoked'));
      await loadSecurityData();
    } catch (error: any) {
      showMessage('error', error.message || t('settings:errorSessionDisconnect'));
    } finally {
      setRevokeLoading(false);
      setShowRevokeSessionModal(false);
      setRevokeSessionJti(null);
    }
  };

  const handleRevokeAllSessions = () => {
    setShowRevokeAllSessionsModal(true);
  };

  const confirmRevokeAllSessions = async () => {
    setRevokeLoading(true);
    try {
      await userService.revokeAllOtherSessions();
      showMessage('success', t('settings:allSessionsRevoked'));
      await loadSecurityData();
    } catch (error: any) {
      showMessage('error', error.message || t('settings:errorSessionsDisconnect'));
    } finally {
      setRevokeLoading(false);
      setShowRevokeAllSessionsModal(false);
    }
  };

  const handleExportData = async () => {
    setLoading(true);
    try {
      const blob = await userService.exportData();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `trading_journal_export_${new Date().toISOString().split('T')[0]}.json`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
      showMessage('success', t('settings:dataExported'));
    } catch (error: any) {
      showMessage('error', error.message || t('settings:errorDataExport'));
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteAccount = async () => {
    try {
      await userService.deleteCurrentUserAccount();
      showMessage('success', t('settings:accountDeleted'));
      setTimeout(() => {
        authService.logout();
        window.location.href = '/login';
      }, 2000);
    } catch (error: any) {
      showMessage('error', error.message || t('settings:errorAccountDelete'));
      throw error;
    }
  };

  const formatDate = (dateString: string) => {
    const date = new Date(dateString);
    return date.toLocaleString('fr-FR', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      timeZone: preferences.timezone,
    });
  };

  const paginatedHistory = useMemo(() => {
    const startIndex = (historyPage - 1) * historyPageSize;
    const endIndex = startIndex + historyPageSize;
    return loginHistory.slice(startIndex, endIndex);
  }, [loginHistory, historyPage, historyPageSize]);

  const visibleSessions = showAllSessions ? sessions : sessions.slice(0, 3);
  const visibleHistory = showAllHistory ? paginatedHistory : paginatedHistory.slice(0, 3);

  const saveActionLabel = useMemo(
    () =>
      profileDirty && prefsDirty
        ? t('settings:saveAllChanges')
        : t('settings:saveChanges'),
    [profileDirty, prefsDirty, t]
  );

  const tabs = [
    {
      id: 'profile' as const,
      label: t('settings:profile'),
      icon: (
        <svg fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
        </svg>
      ),
    },
    {
      id: 'security' as const,
      label: t('settings:security'),
      icon: (
        <svg fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
        </svg>
      ),
      badge: sessions.length,
    },
    {
      id: 'trading' as const,
      label: t('settings:trading'),
      icon: (
        <svg fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
        </svg>
      ),
    },
    {
      id: 'display' as const,
      label: t('settings:display'),
      icon: (
        <svg fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
        </svg>
      ),
    },
    {
      id: 'questions' as const,
      label: t('settings:questionnaire'),
      icon: (
        <svg fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8.228 9c.549-1.165 2.03-2 3.772-2 2.21 0 4 1.343 4 3 0 1.4-1.278 2.575-3.006 2.907-.542.104-.994.54-.994 1.093m0 3h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
      ),
    },
    {
      id: 'data' as const,
      label: t('settings:data'),
      icon: (
        <svg fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
        </svg>
      ),
    },
  ];

  return (
    <SettingsLayout
      sidebar={
        <SettingsSidebar
          activeTab={activeTab}
          onTabChange={(tabId) => setActiveTab(tabId as any)}
          tabs={tabs}
        />
      }
      header={
        (message || hasUnsavedChanges) && (
          <>
            {message && (
              <SettingsToast
                type={message.type}
                message={message.text}
                onClose={() => setMessage(null)}
              />
            )}
            {hasUnsavedChanges && (
              <div className="flex-shrink-0 border-b border-amber-200/80 bg-amber-50 px-3 py-2.5 dark:border-amber-900/50 dark:bg-amber-950/40 sm:px-4">
                <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-medium text-amber-900 dark:text-amber-100">
                    {t('settings:unsavedChanges')}
                  </p>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={handleDiscardChanges}
                      disabled={loading}
                      className="rounded-md px-3 py-1.5 text-sm font-medium text-amber-900/90 hover:bg-amber-100 disabled:opacity-50 dark:text-amber-100 dark:hover:bg-amber-900/40"
                    >
                      {t('common:cancel', { defaultValue: 'Annuler' })}
                    </button>
                    <button
                      type="button"
                      onClick={handleSaveChanges}
                      disabled={loading}
                      className="rounded-md bg-amber-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-amber-800 disabled:opacity-50 dark:bg-amber-600 dark:hover:bg-amber-500"
                    >
                      {saveActionLabel}
                    </button>
                  </div>
                </div>
              </div>
            )}
          </>
        )
      }
    >
      <div className="space-y-6">
        <div className="rounded-xl border border-blue-200 dark:border-blue-800 bg-blue-50/80 dark:bg-blue-950/30 px-4 py-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <p className="text-sm font-medium text-blue-900 dark:text-blue-100">
              {t('help:hub.settingsLink')}
            </p>
            <p className="text-xs text-blue-800/80 dark:text-blue-200/80 mt-0.5">
              {t('help:hub.settingsLinkHint')}
            </p>
          </div>
          <a
            href="#help"
            className="inline-flex items-center justify-center rounded-lg bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500"
            data-testid="settings-help-link"
          >
            {t('help:hub.settingsLink')}
          </a>
        </div>

        {/* Section Profil */}
        {activeTab === 'profile' && (
          <SettingsSection
            title={t('settings:profileInfo')}
            description={t('settings:profileInfoDesc', { defaultValue: 'Gérez vos informations personnelles' })}
            icon={
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
              </svg>
            }
          >
            <form onSubmit={handleProfileUpdate} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <SettingsInput
                  label={t('settings:firstName')}
                  value={profile.first_name}
                  onChange={(value) => setProfile({ ...profile, first_name: value })}
                  required
                  icon={
                    <svg fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
                    </svg>
                  }
                />
                <SettingsInput
                  label={t('settings:lastName')}
                  value={profile.last_name}
                  onChange={(value) => setProfile({ ...profile, last_name: value })}
                  required
                  icon={
                    <svg fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
                    </svg>
                  }
                />
                <div className="sm:col-start-1">
                  <SettingsInput
                    label={t('settings:email')}
                    type="email"
                    value={profile.email}
                    onChange={(value) => setProfile({ ...profile, email: value })}
                    required
                    icon={
                      <svg fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                      </svg>
                    }
                  />
                </div>
                {emailChanged && (
                  <SettingsInput
                    label={t('settings:currentPassword')}
                    type="password"
                    value={emailChangePassword}
                    onChange={setEmailChangePassword}
                    required
                  />
                )}
                <div className="sm:col-start-1">
                  <SettingsInput
                    label={t('settings:username')}
                    value={profile.username}
                    onChange={(value) => setProfile({ ...profile, username: value })}
                    required
                    icon={
                      <svg fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 7a2 2 0 012 2m4 0a6 6 0 01-7.743 5.743L11 17H9v2H7v2H4a1 1 0 01-1-1v-2.586a1 1 0 01.293-.707l5.964-5.964A6 6 0 1121 9z" />
                      </svg>
                    }
                  />
                </div>
              </div>
              {pendingEmailChange && (
                <div className="flex flex-col sm:flex-row sm:items-center gap-3 text-sm text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded-lg px-3 py-2">
                  <p className="flex-1 min-w-0">
                    {t('settings:emailChangePending', { email: pendingEmailChange })}
                  </p>
                  <button
                    type="button"
                    disabled={loading}
                    onClick={async () => {
                      setLoading(true);
                      try {
                        const result = await userService.resendEmailChangeConfirmation();
                        setPendingEmailChange(result.email_change_pending);
                        showMessage('success', t('settings:emailChangeResent', { email: result.email_change_pending }));
                      } catch (error: any) {
                        showMessage('error', error.message || t('settings:emailChangeResendError'));
                      } finally {
                        setLoading(false);
                      }
                    }}
                    className="shrink-0 px-3 py-1.5 bg-amber-700 hover:bg-amber-800 text-white text-xs font-medium rounded-lg disabled:opacity-50"
                  >
                    {t('settings:emailChangeResend')}
                  </button>
                </div>
              )}
            </form>
          </SettingsSection>
        )}

        {/* Section Sécurité */}
        {activeTab === 'security' && (
          <>
            <AccountSecuritySection showMessage={showMessage} />

            <SettingsSection
              title={t('settings:changePassword')}
              description={t('settings:changePasswordDesc', { defaultValue: 'Modifiez votre mot de passe pour sécuriser votre compte' })}
              icon={
                <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 7a2 2 0 012 2m4 0a6 6 0 01-7.743 5.743L11 17H9v2H7v2H4a1 1 0 01-1-1v-2.586a1 1 0 01.293-.707l5.964-5.964A6 6 0 1121 9z" />
                </svg>
              }
            >
              <form onSubmit={handlePasswordChange} className="space-y-4">
                <SettingsInput
                  label={t('settings:oldPassword')}
                  type="password"
                  value={passwordForm.old_password}
                  onChange={(value) => setPasswordForm({ ...passwordForm, old_password: value })}
                  required
                  icon={
                    <svg fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                    </svg>
                  }
                />
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div>
                    <SettingsInput
                      label={t('settings:newPassword')}
                      type="password"
                      value={passwordForm.new_password}
                      onChange={(value) => setPasswordForm({ ...passwordForm, new_password: value })}
                      required
                      icon={
                        <svg fill="none" viewBox="0 0 24 24" stroke="currentColor">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                        </svg>
                      }
                    />
                    <PasswordStrengthMeter password={passwordForm.new_password} />
                  </div>
                  <SettingsInput
                    label={t('settings:confirmNewPassword')}
                    type="password"
                    value={passwordForm.new_password_confirm}
                    onChange={(value) => setPasswordForm({ ...passwordForm, new_password_confirm: value })}
                    required
                    icon={
                      <svg fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                      </svg>
                    }
                  />
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-700 dark:bg-blue-500 dark:hover:bg-blue-600 text-white text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
                >
                  {t('settings:updatePassword')}
                </button>
              </form>
            </SettingsSection>

            <SettingsSection
              title={t('settings:activeSessions')}
              description={t('settings:activeSessionsDesc', { defaultValue: 'Gérez les appareils connectés à votre compte' })}
              icon={
                <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                </svg>
              }
            >
              <div className="space-y-4">
                {sessions.length === 0 ? (
                  <p className="text-sm text-gray-500 dark:text-gray-400 py-4">
                    {t('settings:noActiveSessions')}
                  </p>
                ) : (
                  <>
                    <div className="space-y-3">
                      {visibleSessions.map((session) => (
                        <SessionCard
                          key={session.jti}
                          session={session}
                          onRevoke={handleRevokeSession}
                          formatDate={formatDate}
                        />
                      ))}
                    </div>
                    <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 mt-4">
                      {sessions.length > 3 && (
                        <button
                          onClick={() => setShowAllSessions(!showAllSessions)}
                          className="text-sm text-blue-600 dark:text-blue-400 hover:underline"
                        >
                          {showAllSessions
                            ? t('settings:showLess', { defaultValue: 'Voir moins' })
                            : t('settings:showAll', { defaultValue: `Voir tout (${sessions.length})` })}
                        </button>
                      )}
                      {sessions.length > 1 && (
                        <button
                          onClick={handleRevokeAllSessions}
                          className="px-4 py-2 bg-red-600 hover:bg-red-700 dark:bg-red-500 dark:hover:bg-red-600 text-white text-sm font-medium rounded-lg transition-colors"
                        >
                          {t('settings:disconnectAllOther')}
                        </button>
                      )}
                    </div>
                  </>
                )}
              </div>
            </SettingsSection>

            <SettingsSection
              title={t('settings:loginHistory')}
              description={t('settings:loginHistoryDesc', { defaultValue: 'Consultez l\'historique de vos connexions' })}
              icon={
                <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                </svg>
              }
            >
              {loginHistory.length === 0 ? (
                <div className="text-center py-8 bg-gray-50 dark:bg-gray-900 rounded-lg">
                  <p className="text-sm text-gray-500 dark:text-gray-400">
                    {t('settings:noLoginHistory')}
                  </p>
                  <p className="text-xs text-gray-400 dark:text-gray-500 mt-2">
                    {t('settings:loginHistoryInfo')}
                  </p>
                </div>
              ) : (
                <>
                  <div className="space-y-2">
                    {visibleHistory.map((entry, index) => (
                      <div
                        key={index}
                        className="flex items-center justify-between p-3 bg-gray-50 dark:bg-gray-900 rounded-lg border border-gray-200 dark:border-gray-700"
                      >
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 mb-1">
                            <span className="text-sm font-medium text-gray-900 dark:text-gray-100">
                              {formatDate(entry.date)}
                            </span>
                            <span className={`px-2 py-0.5 text-xs font-semibold rounded-full ${
                              entry.success
                                ? 'bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300'
                                : 'bg-red-100 dark:bg-red-900/30 text-red-700 dark:text-red-300'
                            }`}>
                              {entry.success ? t('settings:success') : t('settings:failed')}
                            </span>
                            {(entry.method_label || entry.method) ? (
                              <span className="px-2 py-0.5 text-xs rounded-full bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-300">
                                {entry.method_label
                                  || t(`settings:loginMethod_${entry.method}`, {
                                    defaultValue: entry.method,
                                  })}
                              </span>
                            ) : null}
                          </div>
                          <p className="text-xs text-gray-600 dark:text-gray-400 truncate">
                            {entry.ip_address || t('common:na')} • {entry.user_agent || t('common:na')}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                  {loginHistory.length > 3 && (
                    <button
                      onClick={() => setShowAllHistory(!showAllHistory)}
                      className="mt-3 text-sm text-blue-600 dark:text-blue-400 hover:underline"
                    >
                      {showAllHistory
                        ? t('settings:showLess', { defaultValue: 'Voir moins' })
                        : t('settings:showAll', { defaultValue: `Voir tout (${loginHistory.length})` })}
                    </button>
                  )}
                  {showAllHistory && loginHistory.length > historyPageSize && (
                    <div className="mt-4">
                      <PaginationControls
                        currentPage={historyPage}
                        totalPages={Math.max(1, Math.ceil(loginHistory.length / historyPageSize))}
                        totalItems={loginHistory.length}
                        itemsPerPage={historyPageSize}
                        startIndex={(historyPage - 1) * historyPageSize + 1}
                        endIndex={Math.min(historyPage * historyPageSize, loginHistory.length)}
                        onPageChange={(page) => setHistoryPage(page)}
                        onPageSizeChange={(size) => {
                          setHistoryPageSize(size);
                          setHistoryPage(1);
                        }}
                        pageSizeOptions={[5, 10, 25, 50]}
                      />
                    </div>
                  )}
                </>
              )}
            </SettingsSection>
          </>
        )}

        {/* Section Trading */}
        {activeTab === 'trading' && (
          <SettingsSection
            title={t('settings:tradingPreferences')}
            description={t('settings:tradingPreferencesDesc', { defaultValue: 'Configurez vos préférences de trading' })}
            icon={
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
              </svg>
            }
          >
            <div className="space-y-6">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-6">
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                    {t('settings:dateFormat')}
                  </label>
                  <CustomSelect
                    value={preferences.date_format}
                    onChange={(value) => setPreferences({ ...preferences, date_format: value as 'US' | 'EU' })}
                    options={[
                      { value: 'EU', label: t('settings:dateFormatEU') },
                      { value: 'US', label: t('settings:dateFormatUS') },
                    ]}
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                    {t('settings:numberFormat')}
                  </label>
                  <CustomSelect
                    value={preferences.number_format}
                    onChange={(value) => setPreferences({ ...preferences, number_format: value as 'point' | 'comma' })}
                    options={[
                      { value: 'comma', label: t('settings:numberFormatComma') },
                      { value: 'point', label: t('settings:numberFormatPoint') },
                    ]}
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                    {t('settings:defaultCurrency')}
                  </label>
                  <CustomSelect
                    value={preferences.default_currency || 'USD'}
                    onChange={(value) =>
                      setPreferences({ ...preferences, default_currency: value as string })
                    }
                    options={TRADING_CURRENCY_CODES.map((code) => ({ value: code, label: code }))}
                  />
                  <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                    {t('settings:defaultCurrencyHelp')}
                  </p>
                </div>
              </div>
              <p className="text-xs text-gray-500 dark:text-gray-400">{t('settings:pnlDisplayLocationHint')}</p>
              <div className="pt-4 border-t border-gray-200 dark:border-gray-700">
                <h4 className="text-sm font-medium text-gray-900 dark:text-gray-100 mb-3">
                  {t('settings:notifications', { defaultValue: 'Notifications' })}
                </h4>
                <div className="flex items-center justify-between gap-3 rounded-lg bg-gray-50 p-3 dark:bg-gray-900">
                  <div className="flex min-w-0 items-center gap-3">
                    <svg className="h-5 w-5 flex-shrink-0 text-gray-600 dark:text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9" />
                    </svg>
                    <div className="min-w-0">
                      <span className="block text-sm text-gray-700 dark:text-gray-300">
                        {t('settings:emailGoalAlerts', { defaultValue: 'Alertes email pour les objectifs' })}
                      </span>
                      <span className="mt-0.5 block text-xs text-gray-500 dark:text-gray-400">
                        {t('settings:emailGoalAlertsDescription', { defaultValue: 'Recevoir des emails quand un objectif est atteint ou en danger' })}
                      </span>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      setPreferences({
                        ...preferences,
                        email_goal_alerts: !(preferences.email_goal_alerts !== false),
                      })
                    }
                    className={`relative inline-flex h-6 w-11 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 ${
                      preferences.email_goal_alerts !== false ? 'bg-blue-600' : 'bg-gray-200 dark:bg-gray-700'
                    }`}
                  >
                    <span
                      className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow ring-0 transition duration-200 ease-in-out ${
                        preferences.email_goal_alerts !== false ? 'translate-x-5' : 'translate-x-0'
                      }`}
                    />
                  </button>
                </div>
              </div>

              <IntegrationsSection onMessage={showMessage} />
            </div>
          </SettingsSection>
        )}

        {/* Section Affichage */}
        {activeTab === 'display' && (
          <SettingsSection
            title={t('settings:displayPreferences')}
            description={t('settings:displayPreferencesDesc', { defaultValue: 'Personnalisez l\'apparence de l\'application' })}
            icon={
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
              </svg>
            }
          >
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3">
              <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium text-gray-700 dark:text-gray-300">
                  {t('settings:language')}
                </label>
                <CustomSelect
                  value={preferences.language}
                  onChange={(value) => setPreferences({ ...preferences, language: value as 'de' | 'en' | 'fr' | 'es' | 'pt' })}
                  options={[
                    { value: 'de', label: 'Deutsch' },
                    { value: 'en', label: 'English' },
                    { value: 'es', label: 'Español' },
                    { value: 'fr', label: 'Français' },
                    { value: 'pt', label: 'Português' },
                  ]}
                />
              </div>
              <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium text-gray-700 dark:text-gray-300">
                  {t('settings:timezone')}
                </label>
                <GroupedSelect
                  value={preferences.timezone}
                  onChange={(value) => setPreferences({ ...preferences, timezone: value as string })}
                  groups={TIMEZONE_GROUPS}
                />
              </div>
              <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium text-gray-700 dark:text-gray-300">
                  {t('settings:theme')}
                </label>
                <CustomSelect
                  value={preferences.theme}
                  onChange={(value) => {
                    const newTheme = value as 'light' | 'dark' | 'system';
                    setPreferences({ ...preferences, theme: newTheme });
                    mergePreferences({ theme: newTheme });
                  }}
                  options={[
                    { value: 'light', label: t('settings:themeLight') },
                    { value: 'dark', label: t('settings:themeDark') },
                    { value: 'system', label: t('settings:themeSystem') },
                  ]}
                />
              </div>
              <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium text-gray-700 dark:text-gray-300">
                  {t('settings:fontSize')}
                </label>
                <CustomSelect
                  value={preferences.font_size}
                  onChange={(value) => setPreferences({ ...preferences, font_size: value as 'small' | 'medium' | 'large' })}
                  options={[
                    { value: 'small', label: t('settings:fontSizeSmall') },
                    { value: 'medium', label: t('settings:fontSizeMedium') },
                    { value: 'large', label: t('settings:fontSizeLarge') },
                  ]}
                />
              </div>
              <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium text-gray-700 dark:text-gray-300">
                  {t('settings:fontFamily', { defaultValue: 'Police' })}
                </label>
                <CustomSelect
                  value={preferences.font_family}
                  onChange={(value) => setPreferences({ ...preferences, font_family: value as AppFontFamily })}
                  options={getAppFontOptions().map((font) => ({
                    value: font.value,
                    label: t(`settings:fontFamilyOption_${font.value}`, { defaultValue: font.value }),
                  }))}
                />
              </div>
              <div className="col-span-full border-t border-gray-200 pt-5 dark:border-gray-700">
                <label className="mb-2 block text-sm font-medium text-gray-700 dark:text-gray-300">
                  {t('settings:showPreMarket')}
                </label>
                <div className="flex items-center justify-between gap-3 rounded-lg bg-gray-50 p-3 dark:bg-gray-900">
                  <div className="flex min-w-0 items-center gap-3">
                    <svg className="h-5 w-5 flex-shrink-0 text-gray-600 dark:text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                    <div className="min-w-0">
                      <span className="block text-sm text-gray-700 dark:text-gray-300">
                        {t('settings:showPreMarket')}
                      </span>
                      <span className="mt-0.5 block text-xs text-gray-500 dark:text-gray-400">
                        {t('settings:showPreMarketDesc')}
                      </span>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setPreferences({ ...preferences, show_pre_market: !preferences.show_pre_market })}
                    className={`relative inline-flex h-6 w-11 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 ${
                      preferences.show_pre_market ? 'bg-blue-600' : 'bg-gray-200 dark:bg-gray-700'
                    }`}
                  >
                    <span
                      className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow ring-0 transition duration-200 ease-in-out ${
                        preferences.show_pre_market ? 'translate-x-5' : 'translate-x-0'
                      }`}
                    />
                  </button>
                </div>
              </div>
              <div className="col-span-full border-t border-gray-200 pt-5 dark:border-gray-700">
                <label className="mb-2 block text-sm font-medium text-gray-700 dark:text-gray-300">
                  {t('settings:marketReplaySection')}
                </label>
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-3 rounded-lg bg-gray-50 p-3 dark:bg-gray-900">
                    <div className="min-w-0">
                      <span className="block text-sm text-gray-700 dark:text-gray-300">
                        {t('settings:marketReplayLogarithmic')}
                      </span>
                      <span className="mt-0.5 block text-xs text-gray-500 dark:text-gray-400">
                        {t('settings:marketReplayLogarithmicDesc')}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        setPreferences({
                          ...preferences,
                          market_replay_logarithmic: !preferences.market_replay_logarithmic,
                        })
                      }
                      className={`relative inline-flex h-6 w-11 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 ${
                        preferences.market_replay_logarithmic
                          ? 'bg-blue-600'
                          : 'bg-gray-200 dark:bg-gray-700'
                      }`}
                    >
                      <span
                        className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow ring-0 transition duration-200 ease-in-out ${
                          preferences.market_replay_logarithmic ? 'translate-x-5' : 'translate-x-0'
                        }`}
                      />
                    </button>
                  </div>
                  <div className="flex items-center justify-between gap-3 rounded-lg bg-gray-50 p-3 dark:bg-gray-900">
                    <div className="min-w-0">
                      <span className="block text-sm text-gray-700 dark:text-gray-300">
                        {t('settings:marketReplayAutofit')}
                      </span>
                      <span className="mt-0.5 block text-xs text-gray-500 dark:text-gray-400">
                        {t('settings:marketReplayAutofitDesc')}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        setPreferences({
                          ...preferences,
                          market_replay_autofit: !preferences.market_replay_autofit,
                        })
                      }
                      className={`relative inline-flex h-6 w-11 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 ${
                        preferences.market_replay_autofit
                          ? 'bg-blue-600'
                          : 'bg-gray-200 dark:bg-gray-700'
                      }`}
                    >
                      <span
                        className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow ring-0 transition duration-200 ease-in-out ${
                          preferences.market_replay_autofit ? 'translate-x-5' : 'translate-x-0'
                        }`}
                      />
                    </button>
                  </div>
                </div>
              </div>
              {isAdmin && (
                <div className="col-span-full border-t border-gray-200 pt-5 dark:border-gray-700">
                  <label className="mb-2 block text-sm font-medium text-gray-700 dark:text-gray-300">
                    {t('settings:premiumRestrictionsEnabled')}
                  </label>
                  <div className="flex items-center justify-between gap-3 rounded-lg bg-gray-50 p-3 dark:bg-gray-900">
                    <div className="flex min-w-0 items-center gap-3">
                      <svg className="h-5 w-5 flex-shrink-0 text-amber-600 dark:text-amber-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.519 4.674a1 1 0 00.95.69h4.915c.969 0 1.371 1.24.588 1.81l-3.976 2.888a1 1 0 00-.363 1.118l1.518 4.674c.3.922-.755 1.688-1.538 1.118l-3.976-2.888a1 1 0 00-1.176 0l-3.976 2.888c-.783.57-1.838-.197-1.538-1.118l1.518-4.674a1 1 0 00-.363-1.118l-3.976-2.888c-.784-.57-.38-1.81.588-1.81h4.914a1 1 0 00.951-.69l1.519-4.674z" />
                      </svg>
                      <div className="min-w-0">
                        <span className="block text-sm text-gray-700 dark:text-gray-300">
                          {t('settings:premiumRestrictionsEnabled')}
                        </span>
                        <span className="mt-0.5 block text-xs text-gray-500 dark:text-gray-400">
                          {t('settings:premiumRestrictionsEnabledDesc')}
                        </span>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={handlePremiumRestrictionsToggle}
                      disabled={premiumToggleLoading}
                      aria-pressed={premiumRestrictionsEnabled}
                      className={`relative inline-flex h-6 w-11 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:opacity-50 ${
                        premiumRestrictionsEnabled ? 'bg-blue-600' : 'bg-gray-200 dark:bg-gray-700'
                      }`}
                    >
                      <span
                        className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow ring-0 transition duration-200 ease-in-out ${
                          premiumRestrictionsEnabled ? 'translate-x-5' : 'translate-x-0'
                        }`}
                      />
                    </button>
                  </div>
                </div>
              )}
            </div>
          </SettingsSection>
        )}

        {activeTab === 'questions' && (
          <JournalQuestionsSettings
            section={questionsSection}
            onSectionChange={setQuestionsSection}
            onMessage={showMessage}
          />
        )}

        {/* Section Données */}
        {activeTab === 'data' && (
          <>
            <SettingsSection
              title={t('settings:dataExport')}
              description={t('settings:dataExportDescription')}
              icon={
                <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
                </svg>
              }
            >
              <button
                onClick={handleExportData}
                disabled={loading}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 dark:bg-blue-500 dark:hover:bg-blue-600 text-white text-sm font-medium rounded-lg transition-colors disabled:opacity-50 flex items-center gap-2"
              >
                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
                </svg>
                {t('settings:exportMyData')}
              </button>
            </SettingsSection>

            <DangerZoneCard onDeleteAccount={handleDeleteAccount} />
          </>
        )}
      </div>

      {/* Modal de confirmation - Déconnecter une session */}
      <DeleteConfirmModal
        isOpen={showRevokeSessionModal}
        onClose={() => {
          setShowRevokeSessionModal(false);
          setRevokeSessionJti(null);
        }}
        onConfirm={confirmRevokeSession}
        title={t('settings:disconnect', { defaultValue: 'Disconnect session' })}
        message={t('settings:confirmDisconnectSession', { defaultValue: 'Are you sure you want to disconnect this session? The device will need to log in again.' })}
        isLoading={revokeLoading}
        confirmButtonText={t('settings:disconnect', { defaultValue: 'Disconnect' })}
      />

      {/* Modal de confirmation - Déconnecter toutes les autres sessions */}
      <DeleteConfirmModal
        isOpen={showRevokeAllSessionsModal}
        onClose={() => setShowRevokeAllSessionsModal(false)}
        onConfirm={confirmRevokeAllSessions}
        title={t('settings:disconnectAllOther', { defaultValue: 'Disconnect all other sessions' })}
        message={t('settings:confirmDisconnectAllSessions', { defaultValue: 'Are you sure you want to disconnect all other sessions? All other devices will need to log in again.' })}
        isLoading={revokeLoading}
        confirmButtonText={t('settings:disconnectAllOther', { defaultValue: 'Disconnect all' })}
      />
    </SettingsLayout>
  );
};

export default SettingsPage;
