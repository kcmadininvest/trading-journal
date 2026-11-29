from rest_framework import status, generics, permissions
from rest_framework.decorators import api_view, permission_classes, action
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import AnonRateThrottle
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.tokens import RefreshToken, AccessToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from rest_framework_simplejwt.exceptions import TokenError, InvalidToken
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.conf import settings
from django.utils import timezone
from rolepermissions.decorators import has_permission_decorator
from rolepermissions.checkers import has_permission
from django.core.mail import send_mail
from typing import cast
import logging

from trades.protected_screenshot_urls import transform_screenshot_url_for_response

logger = logging.getLogger(__name__)
security_logger = logging.getLogger('security')

from .models import (
    AppSettings,
    User,
    UserPreferences,
    LoginHistory,
    EmailActivationToken,
    PasswordResetToken,
)
from .utils import (
    send_activation_email,
    create_activation_token,
    create_password_reset_token,
    send_password_reset_email,
    get_password_reset_generic_message,
)
from .jwt_cookies import (
    ACCESS_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    set_jwt_cookies,
    clear_jwt_cookies,
    strip_tokens_from_response_data,
)
from .jwt_blacklist_cache import safe_blacklist_user_refresh_tokens
from .throttling import (
    LoginThrottle,
    EmailBasedRegisterThrottle,
    ActivationThrottle,
    PasswordResetThrottle,
    PasswordResetConfirmThrottle,
    ContactThrottle,
)
from .serializers import (
    UserRegistrationSerializer,
    UserLoginSerializer,
    UserProfileSerializer,
    UserUpdateSerializer,
    UserFullUpdateSerializer,
    PasswordChangeSerializer,
    PasswordResetRequestSerializer,
    PasswordResetConfirmSerializer,
    AdminUserListSerializer,
    AdminUserUpdateSerializer,
    CustomTokenObtainPairSerializer,
    UserPreferencesSerializer,
    AppSettingsSerializer,
    ActiveSessionSerializer,
    LoginHistorySerializer
)

# Imports des modèles trades pour éviter les erreurs de linting
try:
    from trades.models import ImportedTrade, TopStepImportLog, TradeStrategy, PositionStrategy, TradingAccount
except ImportError:
    # Les modèles trades n'existent pas encore
    ImportedTrade = TopStepImportLog = TradeStrategy = PositionStrategy = TradingAccount = None

def safe_count(model, user):
    """Compte les objets d'un modèle pour un utilisateur de manière sécurisée"""
    if model is None:
        return 0
    try:
        return model.objects.filter(user=user).count()
    except AttributeError:
        return 0

def safe_first(model, user, order_by):
    """Récupère le premier objet d'un modèle pour un utilisateur de manière sécurisée"""
    if model is None:
        return None
    try:
        return model.objects.filter(user=user).order_by(order_by).first()
    except AttributeError:
        return None


class CustomTokenObtainPairView(TokenObtainPairView):
    """
    Vue personnalisée pour l'obtention des tokens JWT avec gestion de session
    Protection contre les attaques par force brute avec rate limiting
    """
    serializer_class = CustomTokenObtainPairSerializer
    throttle_classes = [LoginThrottle]
    
    def post(self, request, *args, **kwargs):
        """Connexion e-mail/mot de passe ; défi 2FA si TOTP actif."""
        from .account_security import (
            AccountSecurityError,
            create_2fa_challenge,
            record_login,
            totp_enabled,
        )

        serializer = self.get_serializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except Exception:
            try:
                email = getattr(request, 'data', {}).get('email') if hasattr(request, 'data') else None
                ip_address = self._get_client_ip(request)
                user_agent = request.META.get('HTTP_USER_AGENT', '')
                security_logger.warning(
                    f"Tentative de connexion échouée - Email: {email}, IP: {ip_address}, "
                    f"User-Agent: {user_agent}"
                )
                if email:
                    try:
                        user = User.objects.get(email__iexact=email)
                        record_login(
                            user,
                            success=False,
                            method=LoginHistory.METHOD_PASSWORD,
                            ip_address=ip_address,
                            user_agent=user_agent,
                        )
                    except User.DoesNotExist:
                        security_logger.warning(
                            f"Tentative de connexion avec email inexistant - Email: {email}, IP: {ip_address}"
                        )
            except Exception as e:
                security_logger.error(
                    f"Erreur lors de l'enregistrement de la tentative de connexion échouée: {str(e)}"
                )
            raise

        user = serializer.user
        if totp_enabled(user):
            try:
                challenge = create_2fa_challenge(
                    user,
                    primary_method=LoginHistory.METHOD_PASSWORD,
                )
            except AccountSecurityError as exc:
                return Response({'detail': exc.message}, status=exc.status_code)
            return Response(
                {
                    'requires_2fa': True,
                    'challenge': challenge,
                },
                status=status.HTTP_200_OK,
            )

        response = Response(serializer.validated_data, status=status.HTTP_200_OK)
        try:
            record_login(
                user,
                success=True,
                method=LoginHistory.METHOD_PASSWORD,
                ip_address=self._get_client_ip(request),
                user_agent=request.META.get('HTTP_USER_AGENT', ''),
            )
            from trades.tasks import schedule_warm_stats_cache

            schedule_warm_stats_cache(user.id)
        except Exception as e:
            logger.warning(f"Erreur lors de l'enregistrement de l'historique de connexion: {str(e)}")

        if isinstance(getattr(response, 'data', None), dict):
            access = response.data.get('access')
            refresh = response.data.get('refresh')
            set_jwt_cookies(response, access=access, refresh=refresh)
            response.data = strip_tokens_from_response_data(response.data)

        return response
    
    def _get_client_ip(self, request):
        """Récupérer l'adresse IP du client en garantissant un format valide."""
        from .utils import client_ip_from_request

        return client_ip_from_request(request)

    def _normalize_ip(self, ip):
        """Compat : délègue au helper partagé."""
        from .utils import normalize_client_ip

        return normalize_client_ip(ip)


class UserRegistrationView(APIView):
    """
    Vue pour l'inscription des utilisateurs
    Le compte est désactivé par défaut et nécessite une activation par email
    Protection contre le spam d'inscriptions avec rate limiting basé sur l'email
    """
    permission_classes = [permissions.AllowAny]
    throttle_classes = [EmailBasedRegisterThrottle]
    
    def post(self, request):
        try:
            serializer = UserRegistrationSerializer(data=request.data)
            if serializer.is_valid():
                user = cast(User, serializer.save())
                
                from .email_language import resolve_email_language

                # Hors connexion : langue navigateur / body (pas encore de préférence fiable)
                language = resolve_email_language(
                    request=request,
                    user=user,
                    authenticated=False,
                )

                # Créer un token d'activation
                try:
                    activation_token = create_activation_token(user)

                    email_sent = send_activation_email(user, activation_token, language=language)
                    
                    if not email_sent:
                        # Si l'email n'a pas pu être envoyé, on retourne quand même un succès
                        # mais avec un message d'avertissement
                        return Response({
                            'message': 'Compte créé avec succès, mais l\'email d\'activation n\'a pas pu être envoyé. Veuillez contacter le support.',
                            'user': UserProfileSerializer(user).data,
                            'email_sent': False,
                            'is_active': False
                        }, status=status.HTTP_201_CREATED)
                    
                    return Response({
                        'message': 'Compte créé avec succès. Un email d\'activation a été envoyé à votre adresse email.',
                        'user': UserProfileSerializer(user).data,
                        'email_sent': True,
                        'is_active': False
                    }, status=status.HTTP_201_CREATED)
                except Exception as e:
                    # Logger l'erreur pour le debugging
                    import logging
                    logger.error(f"Erreur lors de la création du token d'activation ou de l'envoi de l'email: {str(e)}")
                    
                    # Retourner quand même un succès si l'utilisateur a été créé
                    return Response({
                        'message': 'Compte créé avec succès, mais l\'email d\'activation n\'a pas pu être envoyé. Veuillez contacter le support.',
                        'user': UserProfileSerializer(user).data,
                        'email_sent': False,
                        'is_active': False
                    }, status=status.HTTP_201_CREATED)
            
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            
        except Exception as e:
            # Logger l'erreur détaillée côté serveur pour le debugging
            import logging
            logger.error(f"Erreur lors de l'inscription: {str(e)}", exc_info=True)
            
            # Retourner une réponse d'erreur JSON générique (ne jamais exposer les détails)
            return Response({
                'error': 'Une erreur est survenue lors de la création du compte. Veuillez réessayer plus tard ou contacter le support.'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class AccountActivationView(APIView):
    """
    Vue pour activer un compte utilisateur via le token d'activation
    Protection contre les tentatives d'activation abusives avec rate limiting
    """
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ActivationThrottle]
    
    def post(self, request, token=None):
        """
        Active un compte utilisateur avec un token d'activation
        """
        if not token:
            return Response(
                {'error': 'Token d\'activation requis'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            # Récupérer le token d'activation
            activation_token = EmailActivationToken.objects.get(token=token)
            user = activation_token.user
            
            # Vérifier si le compte est déjà activé
            if user.is_active:
                return Response(
                    {
                        'message': 'Ce compte est déjà activé. Vous pouvez vous connecter.',
                        'already_activated': True,
                        'user': UserProfileSerializer(user).data
                    },
                    status=status.HTTP_200_OK
                )
            
            # Vérifier si le token est valide
            if not activation_token.is_valid():
                if activation_token.is_used:
                    # Si le token est utilisé mais le compte n'est pas actif, il y a un problème
                    # Mais normalement, si le token est utilisé, le compte devrait être actif
                    return Response(
                        {'error': 'Ce lien d\'activation a déjà été utilisé'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                elif activation_token.is_expired():
                    # Vérifier si le token expiré peut être utilisé quand même
                    if activation_token.can_be_used_expired():
                        # Le token est expiré mais peut être utilisé (moins de 30 jours, non utilisé, compte inactif)
                        # On permet l'activation
                        pass  # Continuer avec l'activation ci-dessous
                    else:
                        # Token trop ancien ou conditions non remplies, proposer de renvoyer un nouvel email
                        return Response(
                            {
                                'error': 'Ce lien d\'activation a expiré',
                                'can_resend': True,
                            },
                            status=status.HTTP_400_BAD_REQUEST
                        )
            
            # Activer le compte
            user.is_active = True
            user.is_verified = True
            user.save()
            
            # Marquer le token comme utilisé
            activation_token.is_used = True
            activation_token.save()
            
            return Response({
                'message': 'Compte activé avec succès. Vous pouvez maintenant vous connecter.',
                'already_activated': False,
                'user': UserProfileSerializer(user).data
            }, status=status.HTTP_200_OK)
            
        except Exception as e:  # EmailActivationToken.DoesNotExist ou autre exception
            import logging
            # Si c'est DoesNotExist, retourner 404, sinon 500
            if 'DoesNotExist' in str(type(e).__name__):
                return Response(
                    {'error': 'Token d\'activation invalide'},
                    status=status.HTTP_404_NOT_FOUND
                )
            logger.error(f"Erreur lors de l'activation du compte: {str(e)}")
            return Response(
                {'error': 'Une erreur est survenue lors de l\'activation du compte'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    def get(self, request, token=None):
        """
        Méthode GET pour la vérification du token (optionnel)
        """
        if not token:
            return Response(
                {'error': 'Token d\'activation requis'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            activation_token = EmailActivationToken.objects.get(token=token)
            
            if not activation_token.is_valid():
                if activation_token.is_used:
                    return Response(
                        {'valid': False, 'error': 'Ce lien d\'activation a déjà été utilisé'},
                        status=status.HTTP_200_OK
                    )
                elif activation_token.is_expired():
                    # Vérifier si le token expiré peut être utilisé quand même
                    if activation_token.can_be_used_expired():
                        # Token expiré mais utilisable (moins de 30 jours)
                        return Response({
                            'valid': True,
                            'message': 'Token expiré mais utilisable',
                            'expired_but_usable': True
                        }, status=status.HTTP_200_OK)
                    else:
                        # Token trop ancien
                        return Response(
                            {
                                'valid': False,
                                'error': 'Ce lien d\'activation a expiré',
                                'can_resend': True,
                            },
                            status=status.HTTP_200_OK
                        )
            
            return Response({
                'valid': True,
                'message': 'Token valide'
            }, status=status.HTTP_200_OK)
            
        except EmailActivationToken.DoesNotExist:
            logger.warning("Tentative de validation avec un token inexistant")
            return Response(
                {'valid': False, 'error': 'Token d\'activation invalide'},
                status=status.HTTP_200_OK
            )


class ResendActivationEmailView(APIView):
    """
    Vue pour renvoyer un email d'activation
    Protection contre les abus avec rate limiting
    """
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ActivationThrottle]
    
    def post(self, request):
        """
        Renvoie un email d'activation à l'utilisateur.
        Préférer ``token`` (lien d'activation) plutôt que ``user_id`` (déconseillé).
        """
        email = (request.data.get('email') or '').strip()
        user_id = request.data.get('user_id')
        activation_link_token = (request.data.get('token') or '').strip()

        if not email and not user_id and not activation_link_token:
            return Response(
                {'error': 'Email, token d\'activation ou identifiant requis'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            if activation_link_token:
                try:
                    act = EmailActivationToken.objects.select_related('user').get(token=activation_link_token)
                except EmailActivationToken.DoesNotExist:
                    return Response({
                        'message': 'Si ce compte existe et n\'est pas activé, un email d\'activation a été envoyé.'
                    }, status=status.HTTP_200_OK)
                user = act.user
            elif user_id:
                user = User.objects.get(id=user_id)
            else:
                user = User.objects.get(email=email)
            
            # Vérifier que le compte n'est pas déjà activé
            if user.is_active:
                return Response(
                    {'error': 'Ce compte est déjà activé'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            from .email_language import resolve_email_language

            activation_token = create_activation_token(user)
            # Endpoint public : langue navigateur
            language = resolve_email_language(request=request, user=user, authenticated=False)
            email_sent = send_activation_email(user, activation_token, language=language)
            
            if not email_sent:
                return Response(
                    {'error': 'L\'email d\'activation n\'a pas pu être envoyé. Veuillez réessayer plus tard.'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
            return Response({
                'message': 'Un nouvel email d\'activation a été envoyé à votre adresse email.'
            }, status=status.HTTP_200_OK)
            
        except Exception as e:  # User.DoesNotExist ou autre exception
            # Ne pas révéler si l'email existe ou non pour des raisons de sécurité
            # Si c'est User.DoesNotExist, on retourne le même message pour la sécurité
            if 'DoesNotExist' in str(type(e).__name__):
                return Response({
                    'message': 'Si ce compte existe et n\'est pas activé, un email d\'activation a été envoyé.'
                }, status=status.HTTP_200_OK)
            import logging
            logger.error(f"Erreur lors du renvoi de l'email d'activation: {str(e)}")
            return Response(
                {'error': 'Une erreur est survenue. Veuillez réessayer plus tard.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


def _refresh_jti_from_request(request):
    refresh_cookie = request.COOKIES.get(REFRESH_COOKIE_NAME)
    if not refresh_cookie:
        return None
    try:
        return str(RefreshToken(refresh_cookie).get('jti') or '') or None
    except Exception:
        return None


class EmailChangeConfirmView(APIView):
    """Confirmation du changement d'email via le lien reçu sur la nouvelle adresse."""
    permission_classes = [permissions.AllowAny]
    throttle_classes = [PasswordResetConfirmThrottle]

    def post(self, request):
        from .email_change import EmailChangeError, confirm_email_change

        try:
            user = confirm_email_change(
                request.data.get('token'),
                exclude_jti=_refresh_jti_from_request(request),
            )
        except EmailChangeError as exc:
            return Response({'detail': exc.message}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            'message': 'Votre adresse email a été modifiée.',
            'email': user.email,
        })


class EmailChangeResendView(APIView):
    """Renvoi du lien de confirmation vers la nouvelle adresse (demande déjà en attente)."""
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [PasswordResetThrottle]

    def post(self, request):
        from .email_change import EmailChangeError, resend_email_change_confirmation

        try:
            change_request = resend_email_change_confirmation(request.user)
        except EmailChangeError as exc:
            return Response({'detail': exc.message}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            'message': 'Un nouveau lien de confirmation a été envoyé.',
            'email_change_pending': change_request.new_email,
        })


class UserProfileView(APIView):
    """
    Vue pour récupérer, mettre à jour et supprimer le profil utilisateur
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = UserProfileSerializer(request.user)
        return Response(serializer.data)

    def put(self, request):
        from .serializers import UserFullUpdateSerializer

        user = request.user
        update_data = request.data.copy()
        current_password = update_data.pop('current_password', None)
        if isinstance(current_password, list):
            current_password = current_password[0] if current_password else None
        new_email = update_data.get('email')
        if isinstance(new_email, str):
            new_email = new_email.strip()
            update_data['email'] = new_email
        old_email = user.email
        email_changed = isinstance(new_email, str) and new_email.lower() != (old_email or '').lower()

        if email_changed:
            if not current_password or not user.check_password(current_password):
                security_logger.warning('Changement d\'email refusé (mot de passe) — user_id=%s', user.pk)
                return Response(
                    {'current_password': ['Mot de passe actuel requis pour modifier l\'email.']},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if User.objects.filter(email__iexact=new_email).exclude(pk=user.pk).exists():
                return Response(
                    {'email': ['Cet email est déjà utilisé par un autre compte.']},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        serializer = UserFullUpdateSerializer(user, data=update_data, partial=True, context={'request': request})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        # L'email n'est jamais écrit ici : il ne change qu'à la confirmation du lien.
        validated_email = serializer.validated_data.pop('email', None)
        serializer.save()

        if email_changed:
            from .email_change import request_email_change

            request_email_change(user, validated_email)

        user_data = UserProfileSerializer(user).data
        payload = {
            'message': 'Profil mis à jour avec succès',
            'user': user_data,
        }
        if email_changed:
            payload['email_change_pending'] = validated_email
        return Response(payload)

    def delete(self, request):
        """
        Supprimer définitivement le compte utilisateur et toutes les données associées
        """
        try:
            user = request.user
            
            # Supprimer tous les modèles associés à l'utilisateur
            from trades.models import ImportedTrade, TopStepImportLog, TradeStrategy
            
            # Supprimer les stratégies de trades (doit être fait avant les trades)
            TradeStrategy.objects.filter(user=user).delete()
            
            # Supprimer tous les trades associés à l'utilisateur
            ImportedTrade.objects.filter(user=user).delete()
            
            # Supprimer les logs d'import
            TopStepImportLog.objects.filter(user=user).delete()
            
            # Supprimer l'utilisateur (cela devrait supprimer en cascade le reste)
            user.delete()
            
            return Response({
                'message': 'Compte supprimé avec succès'
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            # Logger l'erreur détaillée côté serveur
            import logging
            logger.error(f"Erreur lors de la suppression du compte: {str(e)}", exc_info=True)
            
            # Retourner une erreur générique (ne jamais exposer les détails)
            return Response({
                'error': 'Une erreur est survenue lors de la suppression du compte. Veuillez réessayer plus tard ou contacter le support.'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class PasswordChangeView(APIView):
    """
    Vue pour le changement de mot de passe.
    Invalide les autres sessions JWT (refresh) en préservant la session courante.
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            user = serializer.save()
            exclude_jti = None
            refresh_cookie = request.COOKIES.get(REFRESH_COOKIE_NAME)
            if refresh_cookie:
                try:
                    exclude_jti = str(RefreshToken(refresh_cookie).get('jti') or '') or None
                except Exception as e:
                    logger.debug('Refresh cookie illisible au change-password: %s', e)
                    exclude_jti = None
            safe_blacklist_user_refresh_tokens(user, exclude_jti=exclude_jti)
            return Response({'message': 'Mot de passe modifié avec succès'})
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PasswordResetRequestView(APIView):
    """Demande d'email de réinitialisation — réponse toujours générique."""
    permission_classes = [permissions.AllowAny]
    throttle_classes = [PasswordResetThrottle]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        email = serializer.validated_data['email'].strip()
        generic = {'message': get_password_reset_generic_message()}

        try:
            user = User.objects.get(email__iexact=email, is_active=True)
        except User.DoesNotExist:
            return Response(generic, status=status.HTTP_200_OK)
        except User.MultipleObjectsReturned:
            user = User.objects.filter(email__iexact=email, is_active=True).first()
            if not user:
                return Response(generic, status=status.HTTP_200_OK)

        try:
            from .email_language import resolve_email_language

            reset_token = create_password_reset_token(user)
            # Hors connexion : langue navigateur (ignore la préférence compte)
            language = resolve_email_language(
                request=request,
                user=user,
                authenticated=False,
            )
            send_password_reset_email(user, reset_token, language=language)
        except Exception as e:
            logger.error('Erreur demande reset password: %s', e, exc_info=True)

        return Response(generic, status=status.HTTP_200_OK)


class PasswordResetConfirmView(APIView):
    """Confirmation du nouveau mot de passe via token email."""
    permission_classes = [permissions.AllowAny]
    throttle_classes = [PasswordResetConfirmThrottle]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        reset_token = serializer.validated_data['reset_token']
        user = reset_token.user
        new_password = serializer.validated_data['new_password']

        user.set_password(new_password)
        user.save(update_fields=['password'])

        reset_token.is_used = True
        reset_token.save(update_fields=['is_used'])
        PasswordResetToken.objects.filter(user=user, is_used=False).exclude(
            pk=reset_token.pk
        ).update(is_used=True)

        safe_blacklist_user_refresh_tokens(user, exclude_jti=None)

        access_cookie = request.COOKIES.get(ACCESS_COOKIE_NAME)
        if access_cookie:
            _blacklist_access_token_str(access_cookie)

        response = Response({
            'message': 'Mot de passe réinitialisé avec succès. Vous pouvez vous connecter.',
        })
        clear_jwt_cookies(response)
        return response


def _blacklist_access_token_str(access_token_str: str) -> None:
    try:
        access_token = AccessToken(access_token_str)
        jti = access_token.get('jti')
        if not jti:
            return
        from datetime import datetime, timezone as dt_timezone

        iat_timestamp = access_token.get('iat')
        exp_timestamp = access_token.get('exp')
        created_at = (
            datetime.fromtimestamp(iat_timestamp, tz=dt_timezone.utc)
            if iat_timestamp
            else timezone.now()
        )
        expires_at = (
            datetime.fromtimestamp(exp_timestamp, tz=dt_timezone.utc)
            if exp_timestamp
            else timezone.now()
        )
        user_id = access_token.get('user_id')
        user = None
        if user_id:
            try:
                user = User.objects.get(id=user_id)
            except User.DoesNotExist:
                logger.warning('Utilisateur %s non trouvé lors du logout', user_id)
            except Exception as e:
                logger.error('Erreur récupération user logout: %s', e)

        outstanding_token, _created = OutstandingToken.objects.get_or_create(
            jti=jti,
            defaults={
                'user': user,
                'token': access_token_str,
                'created_at': created_at,
                'expires_at': expires_at,
            },
        )
        BlacklistedToken.objects.get_or_create(token=outstanding_token)
        from .jwt_blacklist_cache import mark_jti_blacklisted

        mark_jti_blacklisted(jti)
    except Exception as e:
        logger.debug('Blacklist access token ignorée: %s', e)


class CookieTokenRefreshView(TokenRefreshView):
    """Refresh JWT depuis cookie tj_refresh uniquement (body.refresh ignoré)."""

    permission_classes = []

    def post(self, request, *args, **kwargs):
        cookie_refresh = request.COOKIES.get(REFRESH_COOKIE_NAME)
        if not cookie_refresh:
            raise InvalidToken('No refresh cookie')
        data = {'refresh': cookie_refresh}
        serializer = self.get_serializer(data=data)
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as e:
            raise InvalidToken(e.args[0])

        access = serializer.validated_data.get('access')
        refresh = serializer.validated_data.get('refresh')
        response = Response(strip_tokens_from_response_data(dict(serializer.validated_data)))
        set_jwt_cookies(response, access=access, refresh=refresh)
        return response


class LogoutView(APIView):
    """Déconnexion avec blacklist des tokens depuis cookies uniquement."""

    permission_classes = []

    def post(self, request):
        try:
            access_token_str = request.COOKIES.get(ACCESS_COOKIE_NAME)
            if access_token_str:
                _blacklist_access_token_str(access_token_str)

            refresh_token = request.COOKIES.get(REFRESH_COOKIE_NAME)
            if refresh_token:
                try:
                    token = RefreshToken(refresh_token)
                    refresh_jti = token.get('jti')
                    token.blacklist()
                    if refresh_jti:
                        from .jwt_blacklist_cache import mark_jti_blacklisted

                        mark_jti_blacklisted(refresh_jti)
                except Exception as e:
                    logger.debug('Blacklist refresh ignorée: %s', e)

            response = Response({'message': 'Déconnexion réussie - Tokens blacklistés'})
            clear_jwt_cookies(response)
            return response
        except Exception as e:
            logger.warning('Erreur logout: %s', e)
            response = Response({'message': 'Déconnexion réussie'})
            clear_jwt_cookies(response)
            return response


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
@ensure_csrf_cookie
def csrf_ensure(request):
    """Pose le cookie CSRF lisible par le JS (bootstrap SPA)."""
    return Response({'detail': 'CSRF cookie set'})


# Vues Admin
class AdminUserListView(generics.ListAPIView):
    """
    Vue pour lister tous les utilisateurs (admin seulement)
    """
    serializer_class = AdminUserListSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        if not has_permission(self.request.user, 'view_all_users'):
            return User.objects.none()
        # Exclure les utilisateurs anonymes et invalides
        return User.objects.exclude(
            username='AnonymousUser'
        ).exclude(
            email='AnonymousUser'
        ).exclude(
            email__isnull=True
        ).exclude(
            email=''
        ).order_by('-created_at')
    
    def list(self, request, *args, **kwargs):
        if not has_permission(request.user, 'view_all_users'):
            return Response(
                {'error': 'Permission refusée'}, 
                status=status.HTTP_403_FORBIDDEN
            )
        return super().list(request, *args, **kwargs)


class AdminUserDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    Vue pour gérer un utilisateur spécifique (admin seulement)
    """
    serializer_class = AdminUserUpdateSerializer
    permission_classes = [permissions.IsAuthenticated]
    lookup_field = 'id'
    
    def get_queryset(self):
        if not has_permission(self.request.user, 'view_all_users'):
            return User.objects.none()
        return User.objects.all()
    
    def retrieve(self, request, *args, **kwargs):
        if not has_permission(request.user, 'view_all_users'):
            return Response(
                {'error': 'Permission refusée'}, 
                status=status.HTTP_403_FORBIDDEN
            )
        return super().retrieve(request, *args, **kwargs)
    
    def update(self, request, *args, **kwargs):
        if not has_permission(request.user, 'change_users'):
            return Response(
                {'error': 'Permission refusée'}, 
                status=status.HTTP_403_FORBIDDEN
            )
        
        from accounts.roles import sync_user_role

        user = self.get_object()
        old_role = user.role

        with transaction.atomic():
            response = super().update(request, *args, **kwargs)

            # Resynchronisation systématique (même rôle inchangé) pour réparer un état groupes/role incohérent.
            if response.status_code == 200 and 'role' in request.data:
                user.refresh_from_db()
                sync_user_role(user)

        if response.status_code == 200 and 'role' in request.data:
            security_logger.info(
                'Rôle synchronisé pour user_id=%s : %s -> %s (par user_id=%s)',
                user.pk, old_role, user.role, request.user.pk,
            )

        return response
    
    def destroy(self, request, *args, **kwargs):
        if not has_permission(request.user, 'delete_users'):
            return Response(
                {'error': 'Permission refusée'}, 
                status=status.HTTP_403_FORBIDDEN
            )
        
        # Récupérer l'utilisateur à supprimer
        user_to_delete = self.get_object()
        
        # Empêcher l'auto-suppression
        if user_to_delete.id == request.user.id:
            return Response(
                {'error': 'Vous ne pouvez pas supprimer votre propre compte'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Compter les données à supprimer
        
        stats = {
            'user_email': user_to_delete.email,
            'trading_accounts': TradingAccount.objects.filter(user=user_to_delete).count(),
            'trades': ImportedTrade.objects.filter(user=user_to_delete).count(),
            'import_logs': TopStepImportLog.objects.filter(user=user_to_delete).count(),
            'trade_strategies': TradeStrategy.objects.filter(user=user_to_delete).count(),
            'position_strategies': PositionStrategy.objects.filter(user=user_to_delete).count(),
        }
        
        try:
            # Supprimer toutes les données associées (cascade automatique)
            user_to_delete.delete()
            
            return Response({
                'message': f'Utilisateur {user_to_delete.email} supprimé avec succès',
                'deleted_data': stats
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            # Logger l'erreur détaillée côté serveur
            import logging
            logger.error(f"Erreur lors de la suppression: {str(e)}", exc_info=True)
            
            # Retourner une erreur générique (ne jamais exposer les détails)
            return Response(
                {'error': 'Une erreur est survenue lors de la suppression. Veuillez réessayer plus tard ou contacter le support.'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    


class AdminUserDeletionPreviewView(APIView):
    """
    Vue pour l'aperçu des données qui seront supprimées avec un utilisateur
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, id=None):
        if not has_permission(request.user, 'delete_users'):
            return Response(
                {'error': 'Permission refusée'}, 
                status=status.HTTP_403_FORBIDDEN
            )
        
        user_to_delete = get_object_or_404(User, id=id)
        
        # Compter toutes les données associées
        
        stats = {
            'user': {
                'id': user_to_delete.id,
                'email': user_to_delete.email,
                'first_name': user_to_delete.first_name,
                'last_name': user_to_delete.last_name,
                'role': user_to_delete.role,
                'is_active': user_to_delete.is_active,
                'created_at': user_to_delete.created_at,
                'last_login': user_to_delete.last_login,
            },
            'data_summary': {
                'trading_accounts': safe_count(TradingAccount, user_to_delete),
                'trades': safe_count(ImportedTrade, user_to_delete),
                'import_logs': safe_count(TopStepImportLog, user_to_delete),
                'trade_strategies': safe_count(TradeStrategy, user_to_delete),
                'position_strategies': safe_count(PositionStrategy, user_to_delete),
            },
            'recent_activity': {
                'last_trade': safe_first(ImportedTrade, user_to_delete, '-entered_at'),
                'last_import': safe_first(TopStepImportLog, user_to_delete, '-imported_at'),
            }
        }
        
        return Response(stats)


class AdminBulkDeleteUsersView(APIView):
    """
    Vue pour supprimer plusieurs utilisateurs en une fois (admin seulement)
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        if not has_permission(request.user, 'delete_users'):
            return Response(
                {'error': 'Permission refusée'}, 
                status=status.HTTP_403_FORBIDDEN
            )
        
        user_ids = request.data.get('user_ids', [])
        if not user_ids:
            return Response(
                {'error': 'Aucun utilisateur spécifié'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Empêcher l'auto-suppression
        if request.user.id in user_ids:
            return Response(
                {'error': 'Vous ne pouvez pas supprimer votre propre compte'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        
        results = []
        errors = []
        
        for user_id in user_ids:
            try:
                user_to_delete = User.objects.filter(id=user_id).first()
                
                if not user_to_delete:
                    errors.append({
                        'user_id': user_id,
                        'error': 'Utilisateur non trouvé'
                    })
                    continue
                
                # Compter les données
                stats = {
                    'user_email': user_to_delete.email,
                    'trading_accounts': safe_count(TradingAccount, user_to_delete),
                    'trades': safe_count(ImportedTrade, user_to_delete),
                    'import_logs': safe_count(TopStepImportLog, user_to_delete),
                    'trade_strategies': safe_count(TradeStrategy, user_to_delete),
                    'position_strategies': safe_count(PositionStrategy, user_to_delete),
                }
                
                # Supprimer l'utilisateur et toutes ses données
                user_to_delete.delete()
                
                results.append({
                    'user_id': user_id,
                    'user_email': user_to_delete.email,
                    'status': 'deleted',
                    'deleted_data': stats
                })
                
            except Exception as e:
                # Logger l'erreur détaillée côté serveur
                import logging
                logger.error(f"Erreur lors de la suppression de l'utilisateur {user_id}: {str(e)}", exc_info=True)
                
                # Ajouter une erreur générique (ne jamais exposer les détails)
                errors.append({
                    'user_id': user_id,
                    'error': 'Une erreur est survenue lors de la suppression de cet utilisateur.'
                })
        
        return Response({
            'message': f'Suppression terminée: {len(results)} utilisateurs supprimés, {len(errors)} erreurs',
            'results': results,
            'errors': errors
        }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def user_permissions_view(request):
    """
    Vue pour récupérer les permissions de l'utilisateur connecté
    """
    user = request.user
    permissions_list = []
    
    # Récupérer les permissions basées sur le rôle
    if user.is_admin:
        permissions_list = [
            'view_all_users', 'add_users', 'change_users', 'delete_users',
            'view_all_trades', 'change_all_trades', 'delete_all_trades',
            'view_system_statistics', 'manage_system_settings',
            'view_admin_panel', 'export_data', 'manage_backups'
        ]
    else:
        permissions_list = [
            'view_own_trades', 'add_own_trades', 'change_own_trades',
            'delete_own_trades', 'view_own_profile', 'change_own_profile',
            'view_own_statistics'
        ]
    
    return Response({
        'user_id': user.id,
        'role': user.role,
        'permissions': permissions_list,
        'is_admin': user.is_admin
    })


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def admin_stats_view(request):
    """
    Vue pour les statistiques administrateur
    """
    if not has_permission(request.user, 'view_system_statistics'):
        return Response(
            {'error': 'Permission refusée'}, 
            status=status.HTTP_403_FORBIDDEN
        )
    
    stats = {
        'total_users': User.objects.count(),
        'active_users': User.objects.filter(is_active=True).count(),
        'admin_users': User.objects.filter(role='admin').count(),
        'regular_users': User.objects.filter(role='user').count(),
        'verified_users': User.objects.filter(is_verified=True).count(),
        # Ces statistiques seront complétées quand le modèle Trade sera créé
        'total_trades': 0,
        'trades_this_month': 0,
    }
    
    return Response(stats)


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def session_info(request):
    """Retourne les informations de session (cookie tj_access)."""
    from datetime import datetime, timedelta
    from rest_framework_simplejwt.settings import api_settings as jwt_api_settings

    try:
        access_token_str = request.COOKIES.get(ACCESS_COOKIE_NAME)
        if not access_token_str and getattr(request, 'auth', None) is not None:
            try:
                access_token_str = str(request.auth)
            except Exception:
                access_token_str = None

        if not access_token_str:
            return Response({'error': 'Token non valide ou expiré'}, status=status.HTTP_401_UNAUTHORIZED)

        token = AccessToken(access_token_str)
        exp_timestamp = token['exp']
        exp_datetime = datetime.fromtimestamp(float(exp_timestamp))
        now = datetime.now()
        time_remaining = int((exp_datetime - now).total_seconds())
        refresh_lifetime = jwt_api_settings.REFRESH_TOKEN_LIFETIME
        refresh_extra = refresh_lifetime if isinstance(refresh_lifetime, timedelta) else timedelta(hours=4)
        refresh_approx = exp_datetime + refresh_extra - (
            jwt_api_settings.ACCESS_TOKEN_LIFETIME
            if isinstance(jwt_api_settings.ACCESS_TOKEN_LIFETIME, timedelta)
            else timedelta(hours=1)
        )
        return Response({
            'access_token_expires_at': exp_datetime.isoformat(),
            'refresh_token_expires_at': refresh_approx.isoformat(),
            'session_expires_at': refresh_approx.isoformat(),
            'auto_logout_warning_at': (exp_datetime - timedelta(minutes=10)).isoformat(),
            'time_remaining': max(0, time_remaining),
            'warning_time_remaining': max(0, time_remaining - 600),
            'is_expired': time_remaining <= 0,
            'needs_refresh': time_remaining <= 600,
        })
    except Exception as e:
        logger.debug('session_info: %s', e)
        return Response({'error': 'Token non valide ou expiré'}, status=status.HTTP_401_UNAUTHORIZED)


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def extend_session(request):
    """
    Étend la session en faisant tourner le refresh du cookie (comme /token/refresh/).

    Un refresh révoqué (logout, changement de mot de passe, révocation de session)
    ne permet donc pas de réobtenir une session avec le seul access token restant.
    """
    from datetime import datetime, timedelta
    from rest_framework_simplejwt.serializers import TokenRefreshSerializer
    from rest_framework_simplejwt.settings import api_settings as jwt_api_settings

    invalid_session = Response(
        {'error': 'Session expirée ou révoquée, reconnectez-vous.'},
        status=status.HTTP_401_UNAUTHORIZED,
    )
    cookie_refresh = request.COOKIES.get(REFRESH_COOKIE_NAME)
    if not cookie_refresh:
        return invalid_session
    try:
        current_refresh = RefreshToken(cookie_refresh)
    except TokenError:
        return invalid_session
    if str(current_refresh.get(jwt_api_settings.USER_ID_CLAIM)) != str(request.user.pk):
        security_logger.warning(
            'extend_session: refresh cookie d\'un autre utilisateur (user_id=%s)',
            request.user.pk,
        )
        return invalid_session

    serializer = TokenRefreshSerializer(data={'refresh': cookie_refresh})
    try:
        serializer.is_valid(raise_exception=True)
    except (TokenError, InvalidToken, AuthenticationFailed):
        return invalid_session

    try:
        access_token = serializer.validated_data['access']
        refresh = serializer.validated_data.get('refresh', cookie_refresh)
        now = datetime.now()
        access_lifetime = jwt_api_settings.ACCESS_TOKEN_LIFETIME
        refresh_lifetime = jwt_api_settings.REFRESH_TOKEN_LIFETIME
        access_expiry = now + (access_lifetime if isinstance(access_lifetime, timedelta) else timedelta(hours=1))
        refresh_expiry = now + (refresh_lifetime if isinstance(refresh_lifetime, timedelta) else timedelta(hours=4))
        time_remaining = int((refresh_expiry - now).total_seconds())
        response = Response({
            'session_info': {
                'access_token_expires_at': access_expiry.isoformat(),
                'refresh_token_expires_at': refresh_expiry.isoformat(),
                'session_expires_at': refresh_expiry.isoformat(),
                'auto_logout_warning_at': (refresh_expiry - timedelta(minutes=10)).isoformat(),
                'time_remaining': time_remaining,
                'warning_time_remaining': max(0, time_remaining - 600),
                'is_expired': False,
                'needs_refresh': False,
            },
            'message': 'Session étendue avec succès',
        })
        set_jwt_cookies(response, access=access_token, refresh=refresh)
        return response
    except Exception as e:
        logger.warning('extend_session: %s', e)
        return Response(
            {'error': 'Erreur lors de l\'extension de la session'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


class SystemStatsView(APIView):
    """
    Vue pour récupérer les statistiques système (admin uniquement)
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        if not has_permission(request.user, 'view_all_users'):
            return Response(
                {'error': 'Permission refusée'}, 
                status=status.HTTP_403_FORBIDDEN
            )
        
        from datetime import datetime, timedelta
        import shutil
        import os
        
        try:
            # Utilisateurs actifs aujourd'hui (dernière connexion dans les dernières 24h)
            today = datetime.now().date()
            active_users_today = User.objects.filter(
                last_login__date=today
            ).count()
            
            # Total des utilisateurs
            total_users = User.objects.count()
            
            # Total des trades (à implémenter quand le modèle Trade sera créé)
            total_trades = 0  # Trade.objects.count() quand le modèle sera créé
            
            # Espace disque utilisé (approximation)
            try:
                total, used, free = shutil.disk_usage("/")
                disk_usage = f"{used // (1024**3)} GB / {total // (1024**3)} GB"
            except OSError as e:
                logger.warning(f"Impossible de récupérer l'utilisation disque: {str(e)}")
                disk_usage = "N/A"
            except Exception as e:
                logger.error(f"Erreur inattendue lors de la récupération de l'utilisation disque: {str(e)}")
                disk_usage = "N/A"
            
            # Dernière sauvegarde (à implémenter)
            last_backup = None
            
            # Uptime système (approximation)
            try:
                with open('/proc/uptime', 'r') as f:
                    uptime_seconds = float(f.readline().split()[0])
                    uptime_hours = int(uptime_seconds // 3600)
                    uptime_days = uptime_hours // 24
                    uptime_hours = uptime_hours % 24
                    system_uptime = f"{uptime_days}j {uptime_hours}h"
            except (OSError, IOError, ValueError) as e:
                logger.warning(f"Impossible de récupérer l'uptime système: {str(e)}")
                system_uptime = "N/A"
            except Exception as e:
                logger.error(f"Erreur inattendue lors de la récupération de l'uptime: {str(e)}")
                system_uptime = "N/A"
            
            return Response({
                'active_users_today': active_users_today,
                'total_users': total_users,
                'total_trades': total_trades,
                'disk_usage': disk_usage,
                'last_backup': last_backup,
                'system_uptime': system_uptime
            })
            
        except Exception as e:
            # Logger l'erreur détaillée côté serveur
            import logging
            logger.error(f"Erreur lors de la récupération des statistiques: {str(e)}", exc_info=True)
            
            # Retourner une erreur générique (ne jamais exposer les détails)
            return Response({
                'error': 'Une erreur est survenue lors de la récupération des statistiques. Veuillez réessayer plus tard.'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def create_system_backup(request):
    """
    Créer une sauvegarde du système (admin uniquement)
    """
    if not has_permission(request.user, 'view_all_users'):
        return Response(
            {'error': 'Permission refusée'}, 
            status=status.HTTP_403_FORBIDDEN
        )
    
    try:
        # Simulation d'une sauvegarde (à implémenter selon vos besoins)
        import uuid
        backup_id = str(uuid.uuid4())[:8]
        
        # Ici vous pourriez implémenter la vraie logique de sauvegarde
        # Par exemple : dump de la base de données, sauvegarde des fichiers, etc.
        
        return Response({
            'message': f'Sauvegarde créée avec succès (ID: {backup_id})',
            'backup_id': backup_id
        })
        
    except Exception as e:
        # Logger l'erreur détaillée côté serveur
        import logging
        logger.error(f"Erreur lors de la création de la sauvegarde: {str(e)}", exc_info=True)
        
        # Retourner une erreur générique (ne jamais exposer les détails)
        return Response({
            'error': 'Une erreur est survenue lors de la création de la sauvegarde. Veuillez réessayer plus tard.'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def clean_system_logs(request):
    """
    Nettoyer les logs du système (admin uniquement)
    """
    if not has_permission(request.user, 'view_all_users'):
        return Response(
            {'error': 'Permission refusée'}, 
            status=status.HTTP_403_FORBIDDEN
        )
    
    try:
        # Simulation du nettoyage des logs (à implémenter selon vos besoins)
        logs_cleaned = 0
        
        # Ici vous pourriez implémenter la vraie logique de nettoyage
        # Par exemple : suppression des anciens logs, rotation des fichiers, etc.
        
        return Response({
            'message': f'Nettoyage terminé. {logs_cleaned} logs supprimés.',
            'logs_cleaned': logs_cleaned
        })
        
    except Exception as e:
        # Logger l'erreur détaillée côté serveur
        import logging
        logger.error(f"Erreur lors du nettoyage des logs: {str(e)}", exc_info=True)
        
        # Retourner une erreur générique (ne jamais exposer les détails)
        return Response({
            'error': 'Une erreur est survenue lors du nettoyage des logs. Veuillez réessayer plus tard.'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def check_system_integrity(request):
    """
    Vérifier l'intégrité du système (admin uniquement)
    """
    if not has_permission(request.user, 'view_all_users'):
        return Response(
            {'error': 'Permission refusée'}, 
            status=status.HTTP_403_FORBIDDEN
        )
    
    try:
        # Simulation de la vérification d'intégrité (à implémenter selon vos besoins)
        issues_found = 0
        
        # Ici vous pourriez implémenter la vraie logique de vérification
        # Par exemple : vérification de la base de données, des fichiers, des permissions, etc.
        
        return Response({
            'message': f'Vérification terminée. {issues_found} problème(s) trouvé(s).',
            'issues_found': issues_found
        })
        
    except Exception as e:
        # Logger l'erreur détaillée côté serveur
        import logging
        logger.error(f"Erreur lors de la vérification d'intégrité: {str(e)}", exc_info=True)
        
        # Retourner une erreur générique (ne jamais exposer les détails)
        return Response({
            'error': 'Une erreur est survenue lors de la vérification d\'intégrité. Veuillez réessayer plus tard.'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class UserPreferencesView(APIView):
    """
    Vue pour récupérer et mettre à jour les préférences utilisateur
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        """Récupérer les préférences de l'utilisateur"""
        preferences, created = UserPreferences.objects.get_or_create(user=request.user)
        
        # Si les préférences viennent d'être créées, détecter la langue du navigateur
        if created:
            accept_language = request.META.get('HTTP_ACCEPT_LANGUAGE', '')
            detected_lang = 'en'  # Par défaut
            
            # Parser Accept-Language header (ex: "en-US,en;q=0.9,fr;q=0.8")
            if accept_language:
                # Prendre la première langue
                lang_code = accept_language.split(',')[0].split('-')[0].split(';')[0].lower()
                # Vérifier si la langue est supportée
                supported_langs = ['fr', 'en', 'es', 'de', 'it', 'pt', 'ja', 'ko', 'zh']
                if lang_code in supported_langs:
                    detected_lang = lang_code
            
            # Sauvegarder la langue détectée
            preferences.language = detected_lang
            preferences.save(update_fields=['language'])
        
        serializer = UserPreferencesSerializer(preferences)
        return Response(serializer.data)
    
    def put(self, request):
        """Mettre à jour les préférences de l'utilisateur"""
        preferences, created = UserPreferences.objects.get_or_create(user=request.user)
        serializer = UserPreferencesSerializer(preferences, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response({
                'message': 'Préférences mises à jour avec succès',
                'preferences': serializer.data
            })
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class BootstrapView(APIView):
    """
    Données initiales pour le 1er écran authentifié (preferences + settings + compte défaut).
    Dégradation gracieuse : champs partiels + _errors si un sous-ensemble échoue.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        errors: dict = {}
        preferences_data = None
        app_settings_data = None
        default_account_data = None
        has_accounts = False

        try:
            preferences, created = UserPreferences.objects.get_or_create(user=request.user)
            if created:
                accept_language = request.META.get('HTTP_ACCEPT_LANGUAGE', '')
                detected_lang = 'en'
                if accept_language:
                    lang_code = accept_language.split(',')[0].split('-')[0].split(';')[0].lower()
                    supported_langs = ['fr', 'en', 'es', 'de', 'it', 'pt', 'ja', 'ko', 'zh']
                    if lang_code in supported_langs:
                        detected_lang = lang_code
                preferences.language = detected_lang
                preferences.save(update_fields=['language'])
            preferences_data = UserPreferencesSerializer(preferences).data
        except Exception as exc:
            errors['preferences'] = str(exc)

        try:
            settings_obj = AppSettings.get_solo()
            app_settings_data = AppSettingsSerializer(settings_obj).data
        except Exception as exc:
            errors['app_settings'] = str(exc)
            app_settings_data = {'premium_restrictions_enabled': False}

        try:
            from trades.models import TradingAccount
            from trades.serializers import TradingAccountSerializer

            accounts_qs = TradingAccount.objects.filter(user=request.user).exclude(status='archived')
            has_accounts = accounts_qs.exists()
            default_account = accounts_qs.filter(is_default=True).first()
            if not default_account and has_accounts:
                default_account = (
                    accounts_qs.filter(status='active').order_by('created_at').first()
                )
                if default_account and not default_account.is_default:
                    default_account.is_default = True
                    default_account.save(update_fields=['is_default'])
            if default_account:
                default_account_data = TradingAccountSerializer(default_account).data
        except Exception as exc:
            errors['default_account'] = str(exc)

        payload = {
            'preferences': preferences_data,
            'app_settings': app_settings_data,
            'default_account': default_account_data,
            'has_accounts': has_accounts,
        }
        if errors:
            payload['_errors'] = errors
        return Response(payload)


class AppSettingsView(APIView):
    """
    Paramètres globaux de l'application (lecture pour tout utilisateur authentifié,
    écriture réservée aux administrateurs).
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        settings_obj = AppSettings.get_solo()
        return Response(AppSettingsSerializer(settings_obj).data)

    def put(self, request):
        if not getattr(request.user, 'is_admin', False):
            return Response(
                {'detail': 'Administration requise.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        settings_obj = AppSettings.get_solo()
        serializer = AppSettingsSerializer(settings_obj, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response({
                'message': 'Paramètres application mis à jour.',
                'app_settings': serializer.data,
            })
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ActiveSessionsView(APIView):
    """
    Vue pour récupérer et gérer les sessions actives
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        """Récupérer toutes les sessions actives de l'utilisateur"""
        try:
            from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
            from rest_framework_simplejwt.tokens import RefreshToken
            
            # OutstandingToken contient uniquement les refresh tokens
            # Récupérer le jti du refresh token actuel depuis le cookie/localStorage via le body
            # Pour cela, on va utiliser une approche différente : comparer les tokens par leur date de création récente
            
            # Récupérer tous les refresh tokens non expirés et non blacklistés de l'utilisateur
            now = timezone.now()
            outstanding_tokens = OutstandingToken.objects.filter(
                user=request.user,
                expires_at__gt=now
            ).select_related().order_by('-created_at')
            
            # Récupérer les jti des tokens blacklistés pour les exclure
            blacklisted_jtis = set(
                BlacklistedToken.objects.filter(
                    token__user=request.user,
                    token__expires_at__gt=now
                ).values_list('token__jti', flat=True)
            )
            
            sessions = []
            seen_jtis = set()  # Pour éviter les doublons
            
            for token in outstanding_tokens:
                # Vérifier si le token est blacklisté
                if token.jti in blacklisted_jtis:
                    continue
                
                # Éviter les doublons
                if token.jti in seen_jtis:
                    continue
                seen_jtis.add(token.jti)
                
                # Déterminer si c'est la session actuelle
                # On considère la session la plus récente comme la session actuelle
                # ou on vérifie si le token correspond au refresh token actuel
                is_current = len(sessions) == 0  # La première session (la plus récente) est la session actuelle
                
                sessions.append({
                    'jti': token.jti,
                    'created_at': token.created_at,
                    'expires_at': token.expires_at,
                    'is_current': is_current,
                    'device_info': getattr(token, 'device_info', None) or 'Unknown device'
                })
            
            # Marquer seulement la session la plus récente comme actuelle
            if sessions:
                for i, session in enumerate(sessions):
                    session['is_current'] = (i == 0)
            
            serializer = ActiveSessionSerializer(sessions, many=True)
            return Response(serializer.data)
            
        except Exception as e:
            # Logger l'erreur détaillée côté serveur
            import logging
            logger.error(f"Erreur lors de la récupération des sessions: {str(e)}", exc_info=True)
            
            # Retourner une erreur générique (ne jamais exposer les détails)
            return Response({
                'error': 'Une erreur est survenue lors de la récupération des sessions. Veuillez réessayer plus tard.'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def post(self, request):
        """Déconnecter une session spécifique ou toutes les sessions"""
        try:
            from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
            
            jti = request.data.get('jti')
            if jti:
                # Déconnecter une session spécifique
                try:
                    token = OutstandingToken.objects.get(jti=jti, user=request.user)
                    BlacklistedToken.objects.get_or_create(token=token)
                    return Response({'message': 'Session déconnectée avec succès'})
                except OutstandingToken.DoesNotExist:
                    logger.warning(f"Tentative de déconnexion d'une session inexistante: {jti}")
                    return Response(
                        {'error': 'Session non trouvée'}, 
                        status=status.HTTP_404_NOT_FOUND
                    )
            else:
                # Déconnecter toutes les sessions (y compris la session actuelle)
                # Blacklister tous les refresh tokens non expirés de l'utilisateur
                now = timezone.now()
                outstanding_tokens = OutstandingToken.objects.filter(
                    user=request.user,
                    expires_at__gt=now
                )
                
                count = 0
                for token in outstanding_tokens:
                    # Vérifier si le token n'est pas déjà blacklisté
                    if not BlacklistedToken.objects.filter(token=token).exists():
                        BlacklistedToken.objects.get_or_create(token=token)
                        count += 1
                
                return Response({
                    'message': f'{count} session(s) déconnectée(s) avec succès'
                })
                
        except Exception as e:
            # Logger l'erreur détaillée côté serveur
            import logging
            logger.error(f"Erreur lors de la déconnexion: {str(e)}", exc_info=True)
            
            # Retourner une erreur générique (ne jamais exposer les détails)
            return Response({
                'error': 'Une erreur est survenue lors de la déconnexion. Veuillez réessayer plus tard.'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class LoginHistoryView(APIView):
    """
    Vue pour récupérer l'historique des connexions
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        """Récupérer l'historique des connexions de l'utilisateur"""
        try:
            limit = int(request.query_params.get('limit', 50))
            history = LoginHistory.objects.filter(user=request.user)[:limit]
            serializer = LoginHistorySerializer(history, many=True)
            return Response(serializer.data)
        except Exception as e:
            # Logger l'erreur détaillée côté serveur
            import logging
            logger.error(f"Erreur lors de la récupération de l'historique: {str(e)}", exc_info=True)
            
            # Retourner une erreur générique (ne jamais exposer les détails)
            return Response({
                'error': 'Une erreur est survenue lors de la récupération de l\'historique. Veuillez réessayer plus tard.'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class DataExportView(APIView):
    """
    Vue pour exporter toutes les données de l'utilisateur
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        """Exporter toutes les données de l'utilisateur au format JSON"""
        try:
            from django.http import JsonResponse
            import json
            from datetime import datetime
            
            user = request.user
            
            # Préparer les données à exporter
            export_data = {
                'export_date': datetime.now().isoformat(),
                'user': {
                    'id': user.id,
                    'email': user.email,
                    'username': user.username,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'role': user.role,
                    'created_at': user.created_at.isoformat() if user.created_at else None,
                    'last_login': user.last_login.isoformat() if user.last_login else None,
                },
                'preferences': {},
                'trading_accounts': [],
                'trades': [],
                'strategies': [],
                'login_history': []
            }
            
            # Préférences
            try:
                preferences = UserPreferences.objects.get(user=user)
                export_data['preferences'] = UserPreferencesSerializer(preferences).data
            except UserPreferences.DoesNotExist:
                logger.debug(f"Aucune préférence trouvée pour l'utilisateur {user.id}")
            except Exception as e:
                logger.error(f"Erreur lors de la récupération des préférences pour export: {str(e)}")
            
            # Comptes de trading
            try:
                from trades.models import TradingAccount
                accounts = TradingAccount.objects.filter(user=user)
                for account in accounts:
                    export_data['trading_accounts'].append({
                        'id': account.id,
                        'name': account.name,
                        'account_type': account.account_type,
                        'broker_account_id': account.broker_account_id,
                        'currency': account.currency,
                        'status': account.status,
                        'is_default': account.is_default,
                        'created_at': account.created_at.isoformat() if account.created_at else None,
                        'updated_at': account.updated_at.isoformat() if account.updated_at else None,
                    })
            except Exception as e:
                # Logger l'erreur détaillée côté serveur
                import logging
                logger.error(f"Erreur lors de l'export des comptes de trading: {str(e)}", exc_info=True)
                # Ne pas exposer les détails dans l'export
                export_data['trading_accounts_error'] = 'Erreur lors de l\'export des comptes de trading'
            
            # Trades
            try:
                from trades.models import ImportedTrade
                trades = ImportedTrade.objects.filter(user=user)
                for trade in trades:
                    export_data['trades'].append({
                        'id': trade.id,
                        'external_trade_id': trade.external_trade_id,
                        'contract_name': trade.contract_name,
                        'entered_at': trade.entered_at.isoformat() if trade.entered_at else None,
                        'exited_at': trade.exited_at.isoformat() if trade.exited_at else None,
                        'entry_price': str(trade.entry_price) if trade.entry_price else None,
                        'exit_price': str(trade.exit_price) if trade.exit_price else None,
                        'fees': str(trade.fees) if trade.fees else None,
                        'pnl': str(trade.pnl) if trade.pnl else None,
                        'net_pnl': str(trade.net_pnl) if trade.net_pnl else None,
                        'size': str(trade.size) if trade.size else None,
                        'trade_type': trade.trade_type,
                        'commissions': str(trade.commissions) if trade.commissions else None,
                        'trade_day': trade.trade_day.isoformat() if trade.trade_day else None,
                        'trade_duration': str(trade.trade_duration) if trade.trade_duration else None,
                        'trading_account_id': trade.trading_account.id if trade.trading_account else None,
                        'imported_at': trade.imported_at.isoformat() if trade.imported_at else None,
                        'updated_at': trade.updated_at.isoformat() if trade.updated_at else None,
                    })
            except Exception as e:
                # Logger l'erreur détaillée côté serveur
                import logging
                logger.error(f"Erreur lors de l'export des trades: {str(e)}", exc_info=True)
                # Ne pas exposer les détails dans l'export
                export_data['trades_error'] = 'Erreur lors de l\'export des trades'
            
            # Stratégies
            try:
                from trades.models import TradeStrategy
                strategies = TradeStrategy.objects.filter(user=user).select_related('trade')
                for strategy in strategies:
                    export_data['strategies'].append({
                        'id': strategy.id,
                        'trade_id': strategy.trade.id if strategy.trade else None,
                        'trade_external_trade_id': strategy.trade.external_trade_id if strategy.trade else None,
                        'strategy_respected': strategy.strategy_respected,
                        'gain_if_strategy_respected': strategy.gain_if_strategy_respected,
                        'dominant_emotions': strategy.dominant_emotions,
                        'tp1_reached': strategy.tp1_reached,
                        'tp2_plus_reached': strategy.tp2_plus_reached,
                        'session_rating': strategy.session_rating,
                        'emotion_details': strategy.emotion_details,
                        'possible_improvements': strategy.possible_improvements,
                        'screenshot_url': transform_screenshot_url_for_response(
                            strategy.screenshot_url or '', user.id, request
                        ),
                        'video_url': strategy.video_url,
                        'created_at': strategy.created_at.isoformat() if strategy.created_at else None,
                        'updated_at': strategy.updated_at.isoformat() if strategy.updated_at else None,
                    })
            except Exception as e:
                # Logger l'erreur détaillée côté serveur
                import logging
                logger.error(f"Erreur lors de l'export des stratégies: {str(e)}", exc_info=True)
                # Ne pas exposer les détails dans l'export
                export_data['strategies_error'] = 'Erreur lors de l\'export des stratégies'
            
            # Historique des connexions
            try:
                history = LoginHistory.objects.filter(user=user)[:100]
                for entry in history:
                    export_data['login_history'].append({
                        'date': entry.date.isoformat() if entry.date else None,
                        'ip_address': entry.ip_address,
                        'user_agent': entry.user_agent,
                        'success': entry.success,
                        'method': entry.method,
                    })
            except Exception as e:
                # Logger l'erreur détaillée côté serveur
                import logging
                logger.error(f"Erreur lors de l'export de l'historique de connexion: {str(e)}", exc_info=True)
                # Ne pas exposer les détails dans l'export
                export_data['login_history_error'] = 'Erreur lors de l\'export de l\'historique de connexion'
            
            # Retourner la réponse JSON
            response = JsonResponse(export_data, json_dumps_params={'indent': 2, 'ensure_ascii': False})
            filename = f'trading_journal_export_{user.email}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response
            
        except Exception as e:
            # Logger l'erreur détaillée côté serveur
            import logging
            logger.error(f"Erreur lors de l'export des données: {str(e)}", exc_info=True)
            
            # Retourner une erreur générique (ne jamais exposer les détails)
            return Response({
                'error': 'Une erreur est survenue lors de l\'export des données. Veuillez réessayer plus tard.'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ContactView(APIView):
    """
    Vue pour envoyer un email de contact depuis la page d'accueil
    """
    permission_classes = [permissions.AllowAny]  # Accessible sans authentification
    throttle_classes = [ContactThrottle]

    def post(self, request):
        """
        Envoie un email de contact
        """
        email = request.data.get('email', '').strip()
        subject = request.data.get('subject', '').strip()
        message = request.data.get('message', '').strip()
        
        # Validation
        if not email:
            return Response(
                {'error': 'L\'adresse email est requise.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if not subject:
            return Response(
                {'error': 'Le motif est requis.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if not message:
            return Response(
                {'error': 'Le message est requis.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Validation basique de l'email
        from django.core.validators import validate_email
        from django.core.exceptions import ValidationError
        try:
            validate_email(email)
        except ValidationError:
            return Response(
                {'error': 'L\'adresse email n\'est pas valide.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            # Récupérer l'email de destination depuis les settings
            # Par défaut, utiliser DEFAULT_FROM_EMAIL ou une variable d'environnement
            contact_email = getattr(settings, 'CONTACT_EMAIL', settings.DEFAULT_FROM_EMAIL)
            
            # Construire le message
            email_subject = f'[Contact] {subject}'
            email_body = f"""
Nouveau message de contact depuis le site K&C Trading Journal

Email du demandeur: {email}
Motif: {subject}

Message:
{message}

---
Cet email a été envoyé depuis le formulaire de contact du site.
"""
            
            # Envoyer l'email
            send_mail(
                subject=email_subject,
                message=email_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[contact_email],
                fail_silently=False,
            )
            
            logger.info(f"Email de contact envoyé depuis {email} vers {contact_email}")
            
            return Response({
                'message': 'Votre message a été envoyé avec succès. Nous vous répondrons dans les plus brefs délais.'
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Erreur lors de l'envoi de l'email de contact: {str(e)}", exc_info=True)
            return Response({
                'error': 'Une erreur est survenue lors de l\'envoi de votre message. Veuillez réessayer plus tard.'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
