import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import LanguageDetector from 'i18next-browser-languagedetector';
// Import des traductions
import frCommon from './locales/fr/common.json';
import enCommon from './locales/en/common.json';
import esCommon from './locales/es/common.json';
import deCommon from './locales/de/common.json';
import itCommon from './locales/it/common.json';
import ptCommon from './locales/pt/common.json';
import jaCommon from './locales/ja/common.json';
import koCommon from './locales/ko/common.json';
import zhCommon from './locales/zh/common.json';

import frTrades from './locales/fr/trades.json';
import enTrades from './locales/en/trades.json';
import esTrades from './locales/es/trades.json';
import deTrades from './locales/de/trades.json';
import itTrades from './locales/it/trades.json';
import ptTrades from './locales/pt/trades.json';
import jaTrades from './locales/ja/trades.json';
import koTrades from './locales/ko/trades.json';
import zhTrades from './locales/zh/trades.json';

import frSettings from './locales/fr/settings.json';
import enSettings from './locales/en/settings.json';
import esSettings from './locales/es/settings.json';
import deSettings from './locales/de/settings.json';
import itSettings from './locales/it/settings.json';
import ptSettings from './locales/pt/settings.json';
import jaSettings from './locales/ja/settings.json';
import koSettings from './locales/ko/settings.json';
import zhSettings from './locales/zh/settings.json';

import frNavigation from './locales/fr/navigation.json';
import enNavigation from './locales/en/navigation.json';
import esNavigation from './locales/es/navigation.json';
import deNavigation from './locales/de/navigation.json';
import itNavigation from './locales/it/navigation.json';
import ptNavigation from './locales/pt/navigation.json';
import jaNavigation from './locales/ja/navigation.json';
import koNavigation from './locales/ko/navigation.json';
import zhNavigation from './locales/zh/navigation.json';

import frDashboard from './locales/fr/dashboard.json';
import enDashboard from './locales/en/dashboard.json';
import esDashboard from './locales/es/dashboard.json';
import deDashboard from './locales/de/dashboard.json';
import itDashboard from './locales/it/dashboard.json';
import ptDashboard from './locales/pt/dashboard.json';
import jaDashboard from './locales/ja/dashboard.json';
import koDashboard from './locales/ko/dashboard.json';
import zhDashboard from './locales/zh/dashboard.json';

import frCalendar from './locales/fr/calendar.json';
import enCalendar from './locales/en/calendar.json';
import esCalendar from './locales/es/calendar.json';
import deCalendar from './locales/de/calendar.json';
import itCalendar from './locales/it/calendar.json';
import ptCalendar from './locales/pt/calendar.json';
import jaCalendar from './locales/ja/calendar.json';
import koCalendar from './locales/ko/calendar.json';
import zhCalendar from './locales/zh/calendar.json';

import frStrategies from './locales/fr/strategies.json';
import enStrategies from './locales/en/strategies.json';
import esStrategies from './locales/es/strategies.json';
import deStrategies from './locales/de/strategies.json';
import itStrategies from './locales/it/strategies.json';
import ptStrategies from './locales/pt/strategies.json';
import jaStrategies from './locales/ja/strategies.json';
import koStrategies from './locales/ko/strategies.json';
import zhStrategies from './locales/zh/strategies.json';

import frStatistics from './locales/fr/statistics.json';
import enStatistics from './locales/en/statistics.json';
import esStatistics from './locales/es/statistics.json';
import deStatistics from './locales/de/statistics.json';
import itStatistics from './locales/it/statistics.json';
import ptStatistics from './locales/pt/statistics.json';
import jaStatistics from './locales/ja/statistics.json';
import koStatistics from './locales/ko/statistics.json';
import zhStatistics from './locales/zh/statistics.json';

import frAnalytics from './locales/fr/analytics.json';
import enAnalytics from './locales/en/analytics.json';
import esAnalytics from './locales/es/analytics.json';
import deAnalytics from './locales/de/analytics.json';
import itAnalytics from './locales/it/analytics.json';
import ptAnalytics from './locales/pt/analytics.json';
import jaAnalytics from './locales/ja/analytics.json';
import koAnalytics from './locales/ko/analytics.json';
import zhAnalytics from './locales/zh/analytics.json';

import frUsers from './locales/fr/users.json';
import enUsers from './locales/en/users.json';
import esUsers from './locales/es/users.json';
import deUsers from './locales/de/users.json';
import itUsers from './locales/it/users.json';
import ptUsers from './locales/pt/users.json';
import jaUsers from './locales/ja/users.json';
import koUsers from './locales/ko/users.json';
import zhUsers from './locales/zh/users.json';

import frAccounts from './locales/fr/accounts.json';
import enAccounts from './locales/en/accounts.json';
import esAccounts from './locales/es/accounts.json';
import deAccounts from './locales/de/accounts.json';
import itAccounts from './locales/it/accounts.json';
import ptAccounts from './locales/pt/accounts.json';
import jaAccounts from './locales/ja/accounts.json';
import koAccounts from './locales/ko/accounts.json';
import zhAccounts from './locales/zh/accounts.json';

import frAuth from './locales/fr/auth.json';
import enAuth from './locales/en/auth.json';
import esAuth from './locales/es/auth.json';
import deAuth from './locales/de/auth.json';
import itAuth from './locales/it/auth.json';
import ptAuth from './locales/pt/auth.json';
import jaAuth from './locales/ja/auth.json';
import koAuth from './locales/ko/auth.json';
import zhAuth from './locales/zh/auth.json';

import frHome from './locales/fr/home.json';
import enHome from './locales/en/home.json';
import esHome from './locales/es/home.json';
import deHome from './locales/de/home.json';
import ptHome from './locales/pt/home.json';

import frStrategy from './locales/fr/strategy.json';
import enStrategy from './locales/en/strategy.json';
import esStrategy from './locales/es/strategy.json';
import deStrategy from './locales/de/strategy.json';
import ptStrategy from './locales/pt/strategy.json';

import frPositionStrategies from './locales/fr/positionStrategies.json';
import enPositionStrategies from './locales/en/positionStrategies.json';
import dePositionStrategies from './locales/de/positionStrategies.json';
import esPositionStrategies from './locales/es/positionStrategies.json';
import ptPositionStrategies from './locales/pt/positionStrategies.json';

import frGoals from './locales/fr/goals.json';
import enGoals from './locales/en/goals.json';
import esGoals from './locales/es/goals.json';
import deGoals from './locales/de/goals.json';
import ptGoals from './locales/pt/goals.json';

import frTransactions from './locales/fr/transactions.json';
import enTransactions from './locales/en/transactions.json';
import esTransactions from './locales/es/transactions.json';
import deTransactions from './locales/de/transactions.json';
import ptTransactions from './locales/pt/transactions.json';

import frLegal from './locales/fr/legal.json';
import enLegal from './locales/en/legal.json';
import esLegal from './locales/es/legal.json';
import deLegal from './locales/de/legal.json';
import ptLegal from './locales/pt/legal.json';

import frAbout from './locales/fr/about.json';
import enAbout from './locales/en/about.json';
import esAbout from './locales/es/about.json';
import deAbout from './locales/de/about.json';
import ptAbout from './locales/pt/about.json';

import frFeatures from './locales/fr/features.json';
import enFeatures from './locales/en/features.json';
import esFeatures from './locales/es/features.json';
import deFeatures from './locales/de/features.json';
import ptFeatures from './locales/pt/features.json';

import frContact from './locales/fr/contact.json';
import enContact from './locales/en/contact.json';
import esContact from './locales/es/contact.json';
import deContact from './locales/de/contact.json';
import ptContact from './locales/pt/contact.json';

import frCalculator from './locales/fr/calculator.json';
import enCalculator from './locales/en/calculator.json';
import esCalculator from './locales/es/calculator.json';
import deCalculator from './locales/de/calculator.json';
import ptCalculator from './locales/pt/calculator.json';
import frBilling from './locales/fr/billing.json';
import frReplay from './locales/fr/replay.json';
import enReplay from './locales/en/replay.json';
import esReplay from './locales/es/replay.json';
import deReplay from './locales/de/replay.json';
import ptReplay from './locales/pt/replay.json';
import frJournalQuestions from './locales/fr/journalQuestions.json';
import enJournalQuestions from './locales/en/journalQuestions.json';
import esJournalQuestions from './locales/es/journalQuestions.json';
import deJournalQuestions from './locales/de/journalQuestions.json';
import itJournalQuestions from './locales/it/journalQuestions.json';
import ptJournalQuestions from './locales/pt/journalQuestions.json';
import jaJournalQuestions from './locales/ja/journalQuestions.json';
import koJournalQuestions from './locales/ko/journalQuestions.json';
import zhJournalQuestions from './locales/zh/journalQuestions.json';
import enBilling from './locales/en/billing.json';
import esBilling from './locales/es/billing.json';
import deBilling from './locales/de/billing.json';
import itBilling from './locales/it/billing.json';
import ptBilling from './locales/pt/billing.json';
import jaBilling from './locales/ja/billing.json';
import koBilling from './locales/ko/billing.json';
import zhBilling from './locales/zh/billing.json';

import frTradingActivity from './locales/fr/trading_activity.json';
import enTradingActivity from './locales/en/trading_activity.json';
import esTradingActivity from './locales/es/trading_activity.json';
import deTradingActivity from './locales/de/trading_activity.json';
import ptTradingActivity from './locales/pt/trading_activity.json';
import frHistoricalData from './locales/fr/historicalData.json';
import enHistoricalData from './locales/en/historicalData.json';
import esHistoricalData from './locales/es/historicalData.json';
import deHistoricalData from './locales/de/historicalData.json';
import ptHistoricalData from './locales/pt/historicalData.json';
import frMarketReplay from './locales/fr/marketReplay.json';
import enMarketReplay from './locales/en/marketReplay.json';
import esMarketReplay from './locales/es/marketReplay.json';
import deMarketReplay from './locales/de/marketReplay.json';
import ptMarketReplay from './locales/pt/marketReplay.json';
import frBacktestJournal from './locales/fr/backtestJournal.json';
import enBacktestJournal from './locales/en/backtestJournal.json';
import esBacktestJournal from './locales/es/backtestJournal.json';
import deBacktestJournal from './locales/de/backtestJournal.json';
import itBacktestJournal from './locales/it/backtestJournal.json';
import ptBacktestJournal from './locales/pt/backtestJournal.json';
import jaBacktestJournal from './locales/ja/backtestJournal.json';
import koBacktestJournal from './locales/ko/backtestJournal.json';
import zhBacktestJournal from './locales/zh/backtestJournal.json';
import frHelp from './locales/fr/help.json';
import enHelp from './locales/en/help.json';
import esHelp from './locales/es/help.json';
import deHelp from './locales/de/help.json';
import itHelp from './locales/it/help.json';
import ptHelp from './locales/pt/help.json';
import jaHelp from './locales/ja/help.json';
import koHelp from './locales/ko/help.json';
import zhHelp from './locales/zh/help.json';

// Custom detector qui utilise navigator.languages pour respecter l'ordre de préférence (comme YouTube)
const customNavigatorLanguagesDetector = {
  name: 'customNavigatorLanguages',
  
  lookup(): string | undefined {
    if (typeof navigator === 'undefined') {
      return undefined;
    }
    
    // navigator.languages contient toutes les langues préférées dans l'ordre
    // Par exemple: ['en-US', 'fr-FR', 'en', 'fr']
    const languages = navigator.languages || [navigator.language || (navigator as any).userLanguage];
    
    // Parcourir les langues dans l'ordre de préférence
    for (const browserLang of languages) {
      if (!browserLang) continue;
      
      const lang = browserLang.split('-')[0].toLowerCase();
      
      // Prendre la première langue supportée dans l'ordre de préférence
      if (lang === 'en') {
        return 'en';
      }
      if (lang === 'fr') {
        return 'fr';
      }
      if (lang === 'es') {
        return 'es';
      }
      if (lang === 'de') {
        return 'de';
      }
      if (lang === 'pt') {
        return 'pt';
      }
    }
    
    return undefined;
  },
  
  cacheUserLanguage(lng: string): void {
    // Ne pas sauvegarder automatiquement - seulement via changeLanguage()
  },
};

const resources = {
  fr: {
    common: frCommon,
    trades: frTrades,
    settings: frSettings,
    navigation: frNavigation,
    dashboard: frDashboard,
    calendar: frCalendar,
    strategies: frStrategies,
    statistics: frStatistics,
    analytics: frAnalytics,
    users: frUsers,
    accounts: frAccounts,
    auth: frAuth,
    home: frHome,
    strategy: frStrategy,
    positionStrategies: frPositionStrategies,
    goals: frGoals,
    transactions: frTransactions,
    legal: frLegal,
    about: frAbout,
    features: frFeatures,
    contact: frContact,
    calculator: frCalculator,
    billing: frBilling,
    replay: frReplay,
    journalQuestions: frJournalQuestions,
    trading_activity: frTradingActivity,
    historicalData: frHistoricalData,
    marketReplay: frMarketReplay,
    backtestJournal: frBacktestJournal,
    help: frHelp,
  },
  en: {
    common: enCommon,
    trades: enTrades,
    settings: enSettings,
    navigation: enNavigation,
    dashboard: enDashboard,
    calendar: enCalendar,
    strategies: enStrategies,
    statistics: enStatistics,
    analytics: enAnalytics,
    users: enUsers,
    accounts: enAccounts,
    auth: enAuth,
    home: enHome,
    strategy: enStrategy,
    positionStrategies: enPositionStrategies,
    goals: enGoals,
    transactions: enTransactions,
    legal: enLegal,
    about: enAbout,
    features: enFeatures,
    contact: enContact,
    calculator: enCalculator,
    billing: enBilling,
    replay: enReplay,
    journalQuestions: enJournalQuestions,
    trading_activity: enTradingActivity,
    historicalData: enHistoricalData,
    marketReplay: enMarketReplay,
    backtestJournal: enBacktestJournal,
    help: enHelp,
  },
  es: {
    common: esCommon,
    trades: esTrades,
    settings: esSettings,
    navigation: esNavigation,
    dashboard: esDashboard,
    calendar: esCalendar,
    strategies: esStrategies,
    statistics: esStatistics,
    analytics: esAnalytics,
    users: esUsers,
    accounts: esAccounts,
    auth: esAuth,
    home: esHome,
    strategy: esStrategy,
    positionStrategies: esPositionStrategies,
    goals: esGoals,
    transactions: esTransactions,
    legal: esLegal,
    about: esAbout,
    features: esFeatures,
    contact: esContact,
    calculator: esCalculator,
    billing: esBilling,
    replay: esReplay,
    journalQuestions: esJournalQuestions,
    trading_activity: esTradingActivity,
    historicalData: esHistoricalData,
    marketReplay: esMarketReplay,
    backtestJournal: esBacktestJournal,
    help: esHelp,
  },
  de: {
    common: deCommon,
    trades: deTrades,
    settings: deSettings,
    navigation: deNavigation,
    dashboard: deDashboard,
    calendar: deCalendar,
    strategies: deStrategies,
    statistics: deStatistics,
    analytics: deAnalytics,
    users: deUsers,
    accounts: deAccounts,
    auth: deAuth,
    home: deHome,
    strategy: deStrategy,
    positionStrategies: dePositionStrategies,
    goals: deGoals,
    transactions: deTransactions,
    legal: deLegal,
    about: deAbout,
    features: deFeatures,
    contact: deContact,
    calculator: deCalculator,
    billing: deBilling,
    replay: deReplay,
    journalQuestions: deJournalQuestions,
    trading_activity: deTradingActivity,
    historicalData: deHistoricalData,
    marketReplay: deMarketReplay,
    backtestJournal: deBacktestJournal,
    help: deHelp,
  },
  it: {
    common: itCommon,
    trades: itTrades,
    settings: itSettings,
    navigation: itNavigation,
    dashboard: itDashboard,
    calendar: itCalendar,
    strategies: itStrategies,
    statistics: itStatistics,
    analytics: itAnalytics,
    users: itUsers,
    accounts: itAccounts,
    auth: itAuth,
    billing: itBilling,
    replay: enReplay,
    journalQuestions: itJournalQuestions,
    trading_activity: enTradingActivity,
    marketReplay: enMarketReplay,
    backtestJournal: itBacktestJournal,
    help: itHelp,
  },
  pt: {
    common: ptCommon,
    trades: ptTrades,
    settings: ptSettings,
    navigation: ptNavigation,
    dashboard: ptDashboard,
    calendar: ptCalendar,
    strategies: ptStrategies,
    statistics: ptStatistics,
    analytics: ptAnalytics,
    users: ptUsers,
    accounts: ptAccounts,
    auth: ptAuth,
    home: ptHome,
    strategy: ptStrategy,
    positionStrategies: ptPositionStrategies,
    goals: ptGoals,
    transactions: ptTransactions,
    legal: ptLegal,
    about: ptAbout,
    features: ptFeatures,
    contact: ptContact,
    calculator: ptCalculator,
    billing: ptBilling,
    replay: ptReplay,
    journalQuestions: ptJournalQuestions,
    trading_activity: ptTradingActivity,
    historicalData: ptHistoricalData,
    marketReplay: ptMarketReplay,
    backtestJournal: ptBacktestJournal,
    help: ptHelp,
  },
  ja: {
    common: jaCommon,
    trades: jaTrades,
    settings: jaSettings,
    navigation: jaNavigation,
    dashboard: jaDashboard,
    calendar: jaCalendar,
    strategies: jaStrategies,
    statistics: jaStatistics,
    analytics: jaAnalytics,
    users: jaUsers,
    accounts: jaAccounts,
    auth: jaAuth,
    billing: jaBilling,
    replay: enReplay,
    journalQuestions: jaJournalQuestions,
    trading_activity: enTradingActivity,
    marketReplay: enMarketReplay,
    backtestJournal: jaBacktestJournal,
    help: jaHelp,
  },
  ko: {
    common: koCommon,
    trades: koTrades,
    settings: koSettings,
    navigation: koNavigation,
    dashboard: koDashboard,
    calendar: koCalendar,
    strategies: koStrategies,
    statistics: koStatistics,
    analytics: koAnalytics,
    users: koUsers,
    accounts: koAccounts,
    auth: koAuth,
    billing: koBilling,
    replay: enReplay,
    journalQuestions: koJournalQuestions,
    trading_activity: enTradingActivity,
    marketReplay: enMarketReplay,
    backtestJournal: koBacktestJournal,
    help: koHelp,
  },
  zh: {
    common: zhCommon,
    trades: zhTrades,
    settings: zhSettings,
    navigation: zhNavigation,
    dashboard: zhDashboard,
    calendar: zhCalendar,
    strategies: zhStrategies,
    statistics: zhStatistics,
    analytics: zhAnalytics,
    users: zhUsers,
    accounts: zhAccounts,
    auth: zhAuth,
    billing: zhBilling,
    replay: enReplay,
    journalQuestions: zhJournalQuestions,
    trading_activity: enTradingActivity,
    marketReplay: enMarketReplay,
    backtestJournal: zhBacktestJournal,
    help: zhHelp,
  },
};

// Fonction pour obtenir la langue par défaut depuis le navigateur
// Utilise navigator.languages pour respecter l'ordre de préférence (comme YouTube)
// Format retourné : 'fr-FR', 'en-US', 'es-ES', etc.
// On extrait le code langue principal (ex: 'fr' de 'fr-FR')
// Les langues complètement traduites sont : 'fr', 'en', 'es', et 'de'
// Les autres langues utiliseront 'en' par défaut
const getDefaultLanguage = (): string => {
  if (typeof navigator !== 'undefined') {
    // navigator.languages contient toutes les langues préférées dans l'ordre
    // Par exemple: ['en-US', 'fr-FR', 'en', 'fr']
    // navigator.language est la première langue (fallback si navigator.languages n'existe pas)
    const languages = navigator.languages || [navigator.language || (navigator as any).userLanguage];
    
    // Parcourir les langues dans l'ordre de préférence
    for (const browserLang of languages) {
      if (!browserLang) continue;
      
      const lang = browserLang.split('-')[0].toLowerCase();
      // Prendre la première langue supportée dans l'ordre de préférence
      if (lang === 'en') return 'en';
      if (lang === 'fr') return 'fr';
      if (lang === 'es') return 'es';
      if (lang === 'de') return 'de';
      if (lang === 'pt') return 'pt';
    }
  }
  // Par défaut, retourner 'en'
  return 'en';
};

// Créer une instance de LanguageDetector et ajouter le custom detector
const languageDetector = new LanguageDetector();
languageDetector.addDetector(customNavigatorLanguagesDetector);

const SUPPORTED_UI_LANGS = ['fr', 'en', 'es', 'de', 'pt'] as const;

const MARKETING_LOCALE_PATHS: Record<string, 'fr' | 'es' | 'de' | 'pt'> = {
  '/fr': 'fr',
  '/es': 'es',
  '/de': 'de',
  '/pt': 'pt',
};

export function normalizePathname(pathname: string): string {
  if (!pathname || pathname === '/') return '/';
  return pathname.length > 1 && pathname.endsWith('/') ? pathname.slice(0, -1) : pathname;
}

/** `/fr`, `/es`, `/de`, `/pt`. `/` est l'accueil anglais et l'application connectée. */
export function marketingLocaleFromPath(pathname: string): 'fr' | 'es' | 'de' | 'pt' | null {
  return MARKETING_LOCALE_PATHS[normalizePathname(pathname)] ?? null;
}

export function isMarketingLocalePath(pathname: string): boolean {
  return marketingLocaleFromPath(pathname) !== null;
}

/** Langue de la vitrine. `/` et tout autre chemin renvoient l'anglais. */
export function languageForHomePath(pathname: string): 'fr' | 'en' | 'es' | 'de' | 'pt' {
  return marketingLocaleFromPath(pathname) ?? 'en';
}

export function marketingHomePath(lang: string): string {
  if (lang === 'fr' || lang === 'es' || lang === 'de' || lang === 'pt') return `/${lang}`;
  return '/';
}

// Obtenir la langue initiale :
// 1) chemin de vitrine `/fr` `/es` `/de` `/pt`
// 2) `?lang=` si supporté
// 3) choix explicite localStorage (visiteurs non authentifiés)
// 4) navigateur
// `/` n'impose pas l'anglais : l'application connectée y vit.
// Après connexion, usePreferences écrase avec la préférence backend,
// sauf sur une vitrine localisée.
const getInitialLanguage = (): string => {
  if (typeof window !== 'undefined') {
    const pathLang = marketingLocaleFromPath(window.location.pathname);
    if (pathLang) return pathLang;

    const urlLang = new URLSearchParams(window.location.search).get('lang');
    if (urlLang && (SUPPORTED_UI_LANGS as readonly string[]).includes(urlLang)) {
      return urlLang;
    }

    try {
      const stored = window.localStorage.getItem('i18nextLng')?.split('-')[0];
      if (stored && (SUPPORTED_UI_LANGS as readonly string[]).includes(stored)) {
        return stored;
      }
    } catch {
      // localStorage indisponible (mode privé strict, etc.)
    }
  }

  return getDefaultLanguage();
};

i18n
  .use(languageDetector)
  .use(initReactI18next)
  .init({
    resources,
    lng: getInitialLanguage(),
    fallbackLng: getDefaultLanguage(),
    supportedLngs: ['fr', 'en', 'es', 'de', 'it', 'pt', 'ja', 'ko', 'zh'],
    defaultNS: 'common',
    ns: ['common', 'trades', 'settings', 'navigation', 'dashboard', 'calendar', 'strategies', 'statistics', 'analytics', 'users', 'accounts', 'auth', 'home', 'strategy', 'positionStrategies', 'goals', 'transactions', 'legal', 'about', 'features', 'contact', 'calculator', 'billing', 'replay', 'trading_activity', 'journalQuestions', 'historicalData', 'marketReplay', 'backtestJournal', 'help'],
    
    interpolation: {
      escapeValue: false, // React échappe déjà les valeurs
    },
    
    detection: {
      // 1. querystring `?lang=`
      // 2. localStorage (choix explicite UI)
      // 3. navigateur
      // Authentifié : backend via usePreferences
      order: ['querystring', 'localStorage', 'customNavigatorLanguages', 'navigator'],
      lookupQuerystring: 'lang',
      caches: ['localStorage'],
      lookupLocalStorage: 'i18nextLng',
    },
  });

// Persiste le choix explicite (sélecteur) dans localStorage via caches i18next.
export const changeLanguage = (lang: string) => {
  return i18n.changeLanguage(lang);
};

/** Affiche `lang` sans écrire `i18nextLng`. Le sélecteur de la vitrine l'écrit lui-même. */
export function applyLanguageWithoutPersisting(lang: string): void {
  if (typeof window === 'undefined') return;
  const key = 'i18nextLng';
  let previous: string | null = null;
  let readable = true;
  try {
    previous = window.localStorage.getItem(key);
  } catch {
    readable = false;
  }
  const restore = () => {
    if (!readable) return;
    try {
      if (previous === null) window.localStorage.removeItem(key);
      else window.localStorage.setItem(key, previous);
    } catch {
      /* ignore */
    }
  };
  const pending = i18n.changeLanguage(lang);
  restore();
  void Promise.resolve(pending).then(restore, restore);
}

export default i18n;
