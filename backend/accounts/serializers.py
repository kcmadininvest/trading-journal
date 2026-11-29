from rest_framework import serializers
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken
import re
from datetime import datetime, timedelta
from .models import AppSettings, User, UserPreferences

# Aligné sur trading_activity.constants.COMMON_CURRENCY_CODES (éviter import cross-app au chargement)
_ALLOWED_DEFAULT_CURRENCIES = frozenset(
    {
        'USD', 'EUR', 'GBP', 'CHF', 'CAD', 'AUD', 'JPY', 'CNY', 'SEK', 'NOK', 'DKK',
        'PLN', 'HKD', 'SGD', 'NZD', 'MXN', 'ZAR',
    }
)

_JOURNAL_PERIOD_PRESETS = frozenset({
    'today', 'thisWeek', 'lastWeek', 'thisMonth', 'lastMonth',
    'last3Months', 'last6Months', 'thisYear', 'rollingYear', 'lastYear', 'allTime', 'custom',
})
_YMD_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')

# Aligné sur trading_activity.ordering (éviter import cross-app au chargement)
_TRADING_ACTIVITY_LEDGER_SORT_TABS = frozenset({'debit', 'credit', 'tax'})
_TRADING_ACTIVITY_LEDGER_SORT_FIELDS = {
    'debit': frozenset({'date', 'category', 'label', 'total', 'invoice_reference'}),
    'credit': frozenset({'date', 'amount'}),
    'tax': frozenset({'date', 'payment_type', 'label', 'amount', 'reference'}),
}
_TRADING_ACTIVITY_LEDGER_SORT_DIRECTIONS = frozenset({'asc', 'desc'})


class UserRegistrationSerializer(serializers.ModelSerializer):
    """
    Sérialiseur pour l'inscription des utilisateurs
    """
    password = serializers.CharField(
        write_only=True,
        validators=[validate_password],
        style={'input_type': 'password'},
        error_messages={
            'required': 'Le mot de passe est requis.',
            'min_length': 'Le mot de passe doit contenir au minimum 8 caractères.',
        }
    )
    password_confirm = serializers.CharField(
        write_only=True,
        style={'input_type': 'password'},
        error_messages={
            'required': 'La confirmation du mot de passe est requise.',
        }
    )
    
    class Meta:
        model = User
        fields = (
            'email', 'username', 'first_name', 'last_name',
            'password', 'password_confirm'
        )
        extra_kwargs = {
            'email': {
                'required': True,
                'error_messages': {
                    'required': 'L\'adresse email est requise.',
                    'invalid': 'Veuillez entrer une adresse email valide.',
                }
            },
            'username': {
                'error_messages': {
                    'required': 'Le nom d\'utilisateur est requis.',
                }
            },
            'first_name': {
                'required': True,
                'error_messages': {
                    'required': 'Le prénom est requis.',
                }
            },
            'last_name': {
                'required': True,
                'error_messages': {
                    'required': 'Le nom est requis.',
                }
            },
        }
    
    def validate_email(self, value):
        """Vérifier si l'email est déjà utilisé"""
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("Un compte avec ces informations existe déjà.")
        return value
    
    def validate_username(self, value):
        """Vérifier si le nom d'utilisateur est déjà utilisé"""
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("Un compte avec ces informations existe déjà.")
        return value
    
    def validate_password(self, value):
        """Valider le mot de passe avec des messages d'erreur personnalisés"""
        try:
            validate_password(value)
        except Exception as e:
            # Formater les messages d'erreur Django pour qu'ils soient plus clairs
            error_messages = []
            
            # Django ValidationError a un attribut messages ou error_list
            if hasattr(e, 'messages'):
                messages = e.messages
            elif hasattr(e, 'error_list'):
                messages = [str(err) for err in e.error_list]
            elif hasattr(e, 'message'):
                messages = [str(e.message)]
            else:
                messages = [str(e)]
            
            for error in messages:
                error_str = str(error).lower()
                if 'too short' in error_str or 'trop court' in error_str or 'au minimum' in error_str:
                    error_messages.append("Le mot de passe doit contenir au minimum 8 caractères.")
                elif 'too common' in error_str or 'trop commun' in error_str:
                    error_messages.append("Ce mot de passe est trop commun. Veuillez choisir un mot de passe plus sécurisé.")
                elif 'similar' in error_str or 'similaire' in error_str:
                    error_messages.append("Le mot de passe ne peut pas être trop similaire à vos informations personnelles.")
                elif 'numeric' in error_str or 'numérique' in error_str:
                    error_messages.append("Le mot de passe ne peut pas être entièrement numérique.")
                else:
                    # Nettoyer le message d'erreur Django
                    cleaned_msg = str(error).replace('Ce mot de passe ', '').replace('This password ', '')
                    error_messages.append(cleaned_msg if cleaned_msg else "Le mot de passe ne respecte pas les critères de sécurité.")
            
            raise serializers.ValidationError(error_messages[0] if len(error_messages) == 1 else error_messages)
        return value
    
    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({
                'password_confirm': "Les mots de passe ne correspondent pas. Veuillez les saisir à nouveau."
            })
        return attrs
    
    def create(self, validated_data):
        validated_data.pop('password_confirm')
        # Désactiver le compte par défaut - l'utilisateur devra l'activer via email
        validated_data['is_active'] = False
        user = User.objects.create_user(**validated_data)
        return user


class UserLoginSerializer(serializers.Serializer):
    """
    Sérialiseur pour la connexion des utilisateurs
    """
    email = serializers.EmailField()
    password = serializers.CharField(
        style={'input_type': 'password'},
        write_only=True
    )
    
    def validate(self, attrs):
        email = attrs.get('email')
        password = attrs.get('password')
        
        if email and password:
            user = authenticate(
                request=self.context.get('request'),
                username=email,
                password=password
            )
            
            if not user:
                raise serializers.ValidationError(
                    'Email ou mot de passe incorrect.',
                    code='authorization'
                )
            
            if not user.is_active:
                raise serializers.ValidationError(
                    'Ce compte n\'est pas activé. Veuillez vérifier votre email et cliquer sur le lien d\'activation.',
                    code='authorization'
                )
            
            attrs['user'] = user
            return attrs
        else:
            raise serializers.ValidationError(
                'Email et mot de passe requis.',
                code='authorization'
            )


class UserProfileSerializer(serializers.ModelSerializer):
    """
    Sérialiseur pour le profil utilisateur
    """
    full_name = serializers.CharField(source='get_full_name', read_only=True)
    is_admin = serializers.BooleanField(read_only=True)
    is_regular_user = serializers.BooleanField(read_only=True)
    email_change_pending = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            'id', 'email', 'username', 'first_name', 'last_name',
            'full_name', 'role', 'is_verified', 'is_active',
            'is_admin', 'is_regular_user', 'email_change_pending',
            'created_at', 'updated_at',
        )
        read_only_fields = (
            'id', 'role', 'is_verified', 'email_change_pending',
            'created_at', 'updated_at',
        )

    def get_email_change_pending(self, obj):
        from .email_change import get_pending_email_change

        pending = get_pending_email_change(obj)
        return pending.new_email if pending else None


class UserUpdateSerializer(serializers.ModelSerializer):
    """
    Sérialiseur pour la mise à jour du profil utilisateur
    """
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'username')
    
    def update(self, instance, validated_data):
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class UserFullUpdateSerializer(serializers.ModelSerializer):
    """
    Sérialiseur pour la mise à jour complète du profil utilisateur
    Permet aux admins de modifier le rôle et le statut
    """
    email = serializers.EmailField(required=False)
    
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'username', 'email', 'role', 'is_verified', 'is_active')
    
    def update(self, instance, validated_data):
        # Vérifier si l'utilisateur actuel est admin
        current_user = self.context['request'].user
        if not current_user.is_admin:
            # Si ce n'est pas un admin, ne permettre que la modification des champs de base
            allowed_fields = ['first_name', 'last_name', 'username', 'email']
            filtered_data = {k: v for k, v in validated_data.items() if k in allowed_fields}
            validated_data = filtered_data
        
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class PasswordChangeSerializer(serializers.Serializer):
    """
    Sérialiseur pour le changement de mot de passe
    """
    old_password = serializers.CharField(
        style={'input_type': 'password'},
        write_only=True
    )
    new_password = serializers.CharField(
        validators=[validate_password],
        style={'input_type': 'password'},
        write_only=True
    )
    new_password_confirm = serializers.CharField(
        style={'input_type': 'password'},
        write_only=True
    )
    
    def validate_old_password(self, value):
        user = self.context['request'].user
        if not user.check_password(value):
            raise serializers.ValidationError("Ancien mot de passe incorrect.")
        return value
    
    def validate(self, attrs):
        if attrs['new_password'] != attrs['new_password_confirm']:
            raise serializers.ValidationError("Les nouveaux mots de passe ne correspondent pas.")
        return attrs
    
    def save(self, **kwargs):
        user = self.context['request'].user
        if hasattr(self, 'validated_data') and self.validated_data and isinstance(self.validated_data, dict):
            new_password = self.validated_data.get('new_password')
            if new_password:
                user.set_password(new_password)
                user.save()
        return user


class PasswordResetRequestSerializer(serializers.Serializer):
    """Demande d'email de réinitialisation (forgot password)."""
    email = serializers.EmailField(required=True)


class PasswordResetConfirmSerializer(serializers.Serializer):
    """Confirmation de réinitialisation avec token + nouveau mot de passe."""
    token = serializers.UUIDField(required=True)
    new_password = serializers.CharField(
        style={'input_type': 'password'},
        write_only=True,
    )
    new_password_confirm = serializers.CharField(
        style={'input_type': 'password'},
        write_only=True,
    )

    def validate(self, attrs):
        from .models import PasswordResetToken

        if attrs['new_password'] != attrs['new_password_confirm']:
            raise serializers.ValidationError(
                {'new_password_confirm': 'Les mots de passe ne correspondent pas.'}
            )

        try:
            reset_token = PasswordResetToken.objects.select_related('user').get(
                token=attrs['token']
            )
        except PasswordResetToken.DoesNotExist:
            raise serializers.ValidationError(
                {'token': 'Lien de réinitialisation invalide ou expiré.'}
            )

        if not reset_token.is_valid():
            raise serializers.ValidationError(
                {'token': 'Lien de réinitialisation invalide ou expiré.'}
            )

        from django.core.exceptions import ValidationError as DjangoValidationError

        try:
            validate_password(attrs['new_password'], user=reset_token.user)
        except DjangoValidationError as e:
            raise serializers.ValidationError({'new_password': list(e.messages)})

        attrs['reset_token'] = reset_token
        return attrs


class AdminUserListSerializer(serializers.ModelSerializer):
    """
    Sérialiseur pour la liste des utilisateurs (admin seulement)
    """
    full_name = serializers.CharField(source='get_full_name', read_only=True)
    trades_count = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = (
            'id', 'email', 'username', 'first_name', 'last_name',
            'full_name', 'role', 'is_verified', 'is_active',
            'trades_count', 'created_at', 'last_login'
        )
    
    def get_trades_count(self, obj):
        # Cette méthode sera implémentée quand le modèle Trade sera créé
        return 0


class AdminUserUpdateSerializer(serializers.ModelSerializer):
    """
    Sérialiseur pour la mise à jour des utilisateurs par l'admin
    """
    full_name = serializers.CharField(source='get_full_name', read_only=True)
    trades_count = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = (
            'id', 'email', 'username', 'first_name', 'last_name',
            'full_name', 'role', 'is_verified', 'is_active',
            'trades_count', 'created_at', 'last_login'
        )
        read_only_fields = ('id', 'email', 'created_at', 'last_login')
    
    def get_trades_count(self, obj):
        # Cette méthode sera implémentée quand le modèle Trade sera créé
        return 0
    
    def update(self, instance, validated_data):
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    Sérialiseur personnalisé pour la connexion avec gestion de l'expiration automatique
    """
    
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        
        # Ajouter des informations personnalisées au token
        token['user_id'] = user.id
        token['username'] = user.username
        token['is_admin'] = user.is_admin
        token['session_start'] = datetime.now().isoformat()
        
        # Calculer l'expiration de la session (2 heures)
        session_expiry = datetime.now() + timedelta(hours=2)
        token['session_expiry'] = session_expiry.isoformat()
        
        return token
    
    def validate(self, attrs):
        email = attrs.get(self.username_field)
        if isinstance(email, str):
            attrs[self.username_field] = email.strip().lower()
        data = super().validate(attrs)
        
        # Ajouter des informations de session à la réponse
        refresh = self.get_token(self.user)
        
        # Calculer les temps d'expiration
        now = datetime.now()
        access_expiry = now + timedelta(minutes=15)  # Access token expire dans 15 minutes
        refresh_expiry = now + timedelta(hours=2)    # Refresh token expire dans 2 heures
        
        # Créer un nouveau dictionnaire avec les données
        result = {}
        if isinstance(data, dict):
            result.update(data)
        
        if self.user:
            result['user'] = {
                'id': self.user.id,
                'email': self.user.email,
                'username': self.user.username,
                'first_name': self.user.first_name,
                'last_name': self.user.last_name,
                'full_name': self.user.get_full_name(),
                'role': self.user.role,
                'is_verified': self.user.is_verified,
                'is_active': self.user.is_active,
                'is_admin': self.user.is_admin,
                'is_regular_user': self.user.is_regular_user,
                'created_at': self.user.created_at.isoformat(),
                'updated_at': self.user.updated_at.isoformat(),
            }
        result['session_info'] = {
            'access_token_expires_at': access_expiry.isoformat(),
            'refresh_token_expires_at': refresh_expiry.isoformat(),
            'session_expires_at': refresh_expiry.isoformat(),
            'auto_logout_warning_at': (refresh_expiry - timedelta(minutes=5)).isoformat(),  # Avertissement 5 min avant
        }
        
        return result


class SessionInfoSerializer(serializers.Serializer):
    """
    Sérialiseur pour les informations de session
    """
    access_token_expires_at = serializers.DateTimeField()
    refresh_token_expires_at = serializers.DateTimeField()
    session_expires_at = serializers.DateTimeField()
    auto_logout_warning_at = serializers.DateTimeField()
    time_remaining = serializers.IntegerField(help_text="Temps restant en secondes")
    warning_time_remaining = serializers.IntegerField(help_text="Temps avant avertissement en secondes")


class UserPreferencesSerializer(serializers.ModelSerializer):
    """
    Sérialiseur pour les préférences utilisateur
    """

    def validate_journal_period(self, value):
        if value is None:
            return value
        if not isinstance(value, dict):
            raise serializers.ValidationError('journal_period doit être un objet JSON ou null.')
        preset = value.get('preset')
        if not isinstance(preset, str) or preset not in _JOURNAL_PERIOD_PRESETS:
            raise serializers.ValidationError('preset de période invalide.')
        if preset == 'custom':
            start, end = value.get('start'), value.get('end')
            if not isinstance(start, str) or not isinstance(end, str):
                raise serializers.ValidationError('Pour une période custom, start et end (chaînes) sont requis.')
            if not _YMD_RE.match(start) or not _YMD_RE.match(end):
                raise serializers.ValidationError('Dates custom invalides (attendu YYYY-MM-DD).')
            if start > end:
                raise serializers.ValidationError('start doit être antérieur ou égal à end.')
        return value

    def validate_journal_position_strategies(self, value):
        if value is None:
            return value
        if not isinstance(value, dict):
            raise serializers.ValidationError('journal_position_strategies doit être un objet ou null.')
        cleaned = {}
        for raw_key, raw_val in value.items():
            if not isinstance(raw_key, str):
                raise serializers.ValidationError('Les clés de journal_position_strategies doivent être des chaînes.')
            key = raw_key.strip()
            if key == 'all':
                pass
            elif key.isdigit() and int(key) > 0:
                pass
            else:
                raise serializers.ValidationError(f'Clé de compte invalide: {raw_key!r}.')
            if raw_val is None:
                cleaned[key] = None
            elif isinstance(raw_val, bool):
                raise serializers.ValidationError('Valeur booléenne non autorisée pour une stratégie.')
            elif isinstance(raw_val, int):
                if raw_val < 1:
                    raise serializers.ValidationError('Identifiant de stratégie invalide.')
                cleaned[key] = raw_val
            else:
                raise serializers.ValidationError('Valeur de stratégie invalide (entier ou null).')
        return cleaned

    def validate_default_currency(self, value: str) -> str:
        if not value:
            return 'USD'
        code = str(value).strip().upper()
        if code not in _ALLOWED_DEFAULT_CURRENCIES:
            raise serializers.ValidationError('Code devise non supporté pour la rentabilité activité.')
        return code

    def validate_trading_activity_ledger_sort(self, value):
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise serializers.ValidationError(
                'trading_activity_ledger_sort doit être un objet JSON.'
            )
        cleaned = {}
        for raw_tab, raw_entry in value.items():
            if not isinstance(raw_tab, str) or raw_tab not in _TRADING_ACTIVITY_LEDGER_SORT_TABS:
                raise serializers.ValidationError(f'Onglet de tri invalide: {raw_tab!r}.')
            if not isinstance(raw_entry, dict):
                raise serializers.ValidationError(
                    f'Entrée de tri invalide pour {raw_tab} (objet attendu).'
                )
            field = raw_entry.get('field')
            direction = raw_entry.get('direction')
            allowed_fields = _TRADING_ACTIVITY_LEDGER_SORT_FIELDS[raw_tab]
            if not isinstance(field, str) or field not in allowed_fields:
                raise serializers.ValidationError(f'Champ de tri invalide pour {raw_tab}.')
            if not isinstance(direction, str) or direction not in _TRADING_ACTIVITY_LEDGER_SORT_DIRECTIONS:
                raise serializers.ValidationError(f'Direction de tri invalide pour {raw_tab}.')
            cleaned[raw_tab] = {'field': field, 'direction': direction}
        return cleaned

    class Meta:
        model = UserPreferences
        fields = (
            'language', 'timezone', 'date_format', 'number_format', 'default_currency', 'pnl_display',
            'theme', 'font_size', 'font_family', 'sidebar_collapsed', 'email_goal_alerts',
            'import_guide_collapsed', 'items_per_page', 'privacy_overrides',
            'show_pre_market', 'journal_period', 'journal_position_strategies',
            'market_replay_logarithmic', 'market_replay_autofit',
            'daily_journal_table_editor', 'daily_journal_view_mode',
            'journal_questions_positions_collapsed',
            'tutorials_progress', 'tutorials_auto_prompt_dismissed',
            'trading_activity_ledger_sort',
            'created_at', 'updated_at',
        )
        read_only_fields = ('created_at', 'updated_at')


class AppSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = AppSettings
        fields = ('premium_restrictions_enabled', 'updated_at')
        read_only_fields = ('updated_at',)


class ActiveSessionSerializer(serializers.Serializer):
    """
    Sérialiseur pour les sessions actives
    """
    jti = serializers.CharField()
    created_at = serializers.DateTimeField()
    expires_at = serializers.DateTimeField()
    is_current = serializers.BooleanField()
    device_info = serializers.CharField(required=False, allow_null=True)


class LoginHistorySerializer(serializers.Serializer):
    """
    Sérialiseur pour l'historique des connexions
    """
    date = serializers.DateTimeField()
    ip_address = serializers.CharField(required=False, allow_null=True)
    user_agent = serializers.CharField(required=False, allow_null=True)
    success = serializers.BooleanField()
    method = serializers.CharField(required=False, allow_blank=True)
    method_label = serializers.SerializerMethodField()

    def get_method_label(self, obj):
        if hasattr(obj, 'get_method_display'):
            return obj.get_method_display()
        return getattr(obj, 'method', '') or ''
