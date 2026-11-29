"""
Service pour envoyer des alertes par email concernant les objectifs de trading.
"""
from django.template import TemplateDoesNotExist
from django.utils.html import strip_tags
from decimal import Decimal
import logging

from accounts.email_branding import frontend_base_url, render_email, send_branded_html_email
from accounts.email_language import email_template_path, resolve_email_language, to_email_content_language

logger = logging.getLogger(__name__)

GOAL_ACHIEVED_SUBJECT = {
    'fr': '🎉 Objectif atteint : {label}',
    'en': '🎉 Goal Achieved: {label}',
    'es': '🎉 Objetivo Alcanzado: {label}',
    'de': '🎉 Ziel Erreicht: {label}',
    'pt': '🎉 Objetivo alcançado: {label}',
}
GOAL_DANGER_SUBJECT = {
    'fr': '⚠️ Objectif en danger : {label}',
    'en': '⚠️ Goal at risk: {label}',
    'es': '⚠️ Objetivo en peligro: {label}',
    'de': '⚠️ Ziel gefährdet: {label}',
    'pt': '⚠️ Objetivo em risco: {label}',
}


def send_goal_achieved_email(goal, language: str = None) -> bool:
    """
    Envoie un email à l'utilisateur quand un objectif est atteint.
    
    Args:
        goal: L'objectif TradingGoal qui a été atteint
        language: Langue pour l'email (optionnel, sera détectée depuis les préférences si non fournie)
    
    Returns:
        bool: True si l'email a été envoyé avec succès, False sinon
    """
    try:
        # Vérifier si l'utilisateur a activé les alertes email
        if hasattr(goal.user, 'preferences') and goal.user.preferences:
            if not goal.user.preferences.email_goal_alerts:
                logger.info(f"Alertes email désactivées pour {goal.user.email}, email non envoyé")
                return False
        
        language = to_email_content_language(
            language
            or resolve_email_language(user=goal.user, authenticated=True)
        )
        goals_url = f"{frontend_base_url()}/goals"

        goal_type_labels = {
            'pnl_total': 'PnL Total',
            'withdrawal_amount': 'Montant des Retraits',
            'max_consecutive_losses': 'Pertes Consécutives Max',
            'daily_loss_limit_breaches': 'Dépassements Limite Perte Journalière',
            'expectancy': 'Expectancy',
            'avg_rr_actual': 'R:R Réel Moyen',
            'journal_completion_rate': 'Taux Complétion Journal',
            'win_rate': 'Taux de Réussite',
            'trades_count': 'Nombre de Trades',
            'profit_factor': 'Profit Factor',
            'max_drawdown': 'Drawdown Maximum',
            'strategy_respect': 'Respect de la Stratégie',
            'winning_days': 'Jours Gagnants',
        }
        period_type_labels = {
            'monthly': 'Mensuel',
            'quarterly': 'Trimestriel',
            'yearly': 'Annuel',
            'custom': 'Personnalisé',
        }
        label = goal_type_labels.get(goal.goal_type, goal.goal_type)
        context = {
            'user': goal.user,
            'goal': goal,
            'goal_type_label': label,
            'period_type_label': period_type_labels.get(goal.period_type, goal.period_type),
            'goals_url': goals_url,
            'progress_percentage': goal.progress_percentage,
        }
        template_path = email_template_path('goal_achieved.html', language)
        subject = GOAL_ACHIEVED_SUBJECT[language].format(label=label)
        try:
            html_content = render_email(template_path, context)
        except TemplateDoesNotExist:
            logger.warning('Template email non trouvé: %s, fallback en', template_path)
            html_content = render_email(email_template_path('goal_achieved.html', 'en'), context)
            subject = GOAL_ACHIEVED_SUBJECT['en'].format(label=label)

        send_branded_html_email(
            subject=subject,
            text_content=strip_tags(html_content),
            html_content=html_content,
            to=goal.user.email,
        )
        logger.info(
            "Email d'alerte 'objectif atteint' envoyé à %s (langue: %s)",
            goal.user.email,
            language,
        )
        return True
        
    except Exception as e:
        logger.error(f"Erreur lors de l'envoi de l'email d'alerte 'objectif atteint' à {goal.user.email}: {str(e)}")
        return False


def send_goal_danger_email(goal, language: str = None) -> bool:
    """
    Envoie un email à l'utilisateur quand un objectif est en danger.
    
    Args:
        goal: L'objectif TradingGoal qui est en danger
        language: Langue pour l'email (optionnel, sera détectée depuis les préférences si non fournie)
    
    Returns:
        bool: True si l'email a été envoyé avec succès, False sinon
    """
    try:
        # Vérifier si l'utilisateur a activé les alertes email
        if hasattr(goal.user, 'preferences') and goal.user.preferences:
            if not goal.user.preferences.email_goal_alerts:
                logger.info(f"Alertes email désactivées pour {goal.user.email}, email non envoyé")
                return False
        
        language = to_email_content_language(
            language
            or resolve_email_language(user=goal.user, authenticated=True)
        )
        goals_url = f"{frontend_base_url()}/goals"
        goal_type_labels = {
            'pnl_total': 'PnL Total',
            'withdrawal_amount': 'Montant des Retraits',
            'max_consecutive_losses': 'Pertes Consécutives Max',
            'daily_loss_limit_breaches': 'Dépassements Limite Perte Journalière',
            'expectancy': 'Expectancy',
            'avg_rr_actual': 'R:R Réel Moyen',
            'journal_completion_rate': 'Taux Complétion Journal',
            'win_rate': 'Taux de Réussite',
            'trades_count': 'Nombre de Trades',
            'profit_factor': 'Profit Factor',
            'max_drawdown': 'Drawdown Maximum',
            'strategy_respect': 'Respect de la Stratégie',
            'winning_days': 'Jours Gagnants',
        }
        period_type_labels = {
            'monthly': 'Mensuel',
            'quarterly': 'Trimestriel',
            'yearly': 'Annuel',
            'custom': 'Personnalisé',
        }
        label = goal_type_labels.get(goal.goal_type, goal.goal_type)
        context = {
            'user': goal.user,
            'goal': goal,
            'goal_type_label': label,
            'period_type_label': period_type_labels.get(goal.period_type, goal.period_type),
            'goals_url': goals_url,
            'progress_percentage': goal.progress_percentage,
            'remaining_days': goal.remaining_days,
        }
        template_path = email_template_path('goal_danger.html', language)
        subject = GOAL_DANGER_SUBJECT[language].format(label=label)
        try:
            html_content = render_email(template_path, context)
        except TemplateDoesNotExist:
            logger.warning('Template email non trouvé: %s, fallback en', template_path)
            html_content = render_email(email_template_path('goal_danger.html', 'en'), context)
            subject = GOAL_DANGER_SUBJECT['en'].format(label=label)

        send_branded_html_email(
            subject=subject,
            text_content=strip_tags(html_content),
            html_content=html_content,
            to=goal.user.email,
        )
        logger.info(
            "Email d'alerte 'objectif en danger' envoyé à %s (langue: %s)",
            goal.user.email,
            language,
        )
        return True
        
    except Exception as e:
        logger.error(f"Erreur lors de l'envoi de l'email d'alerte 'objectif en danger' à {goal.user.email}: {str(e)}")
        return False

