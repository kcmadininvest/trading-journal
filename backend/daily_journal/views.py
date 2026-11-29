import os
from collections import defaultdict

from django.core import signing
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Max, Prefetch
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action, api_view, permission_classes, throttle_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response

from accounts.throttling import ProtectedMediaThrottle

from .image_access import load_journal_image_payload
from .models import DailyJournalEntry, DailyJournalImage
from .serializers import (
    DailyJournalEntrySerializer,
    DailyJournalImageSerializer,
    DailyJournalImageUpdateSerializer,
)
from .validators import validate_journal_image

JOURNAL_IMAGE_CONTENT_TYPES = {
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.webp': 'image/webp',
}


class DailyJournalEntryViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = DailyJournalEntrySerializer  # type: ignore

    def get_queryset(self):
        if not self.request.user.is_authenticated:
            return DailyJournalEntry.objects.none()  # type: ignore

        queryset = DailyJournalEntry.objects.filter(user=self.request.user).select_related('trading_account').prefetch_related(
            Prefetch('images', queryset=DailyJournalImage.objects.select_related('entry'))
        )  # type: ignore

        date = self.request.query_params.get('date')
        start_date = self.request.query_params.get('start_date')
        end_date = self.request.query_params.get('end_date')
        trading_account = self.request.query_params.get('trading_account')

        if date:
            queryset = queryset.filter(date=date)
        if start_date:
            queryset = queryset.filter(date__gte=start_date)
        if end_date:
            queryset = queryset.filter(date__lte=end_date)
        if trading_account:
            queryset = queryset.filter(trading_account_id=trading_account)

        return queryset.order_by('-date', '-updated_at')

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=False, methods=['get'])
    def grouped(self, request):
        """
        Retourne les entrées groupées par année et mois.
        """
        queryset = DailyJournalEntry.objects.filter(user=request.user).select_related('trading_account').prefetch_related(
            Prefetch('images', queryset=DailyJournalImage.objects.select_related('entry'))
        )  # type: ignore

        start_date = request.query_params.get('start_date')
        end_date = request.query_params.get('end_date')
        trading_account = request.query_params.get('trading_account')
        search = request.query_params.get('search')

        if start_date:
            queryset = queryset.filter(date__gte=start_date)
        if end_date:
            queryset = queryset.filter(date__lte=end_date)
        if trading_account:
            queryset = queryset.filter(trading_account_id=trading_account)
        if search:
            queryset = queryset.filter(content__icontains=search)

        queryset = queryset.order_by('-date', '-updated_at')

        grouped: dict = defaultdict(lambda: defaultdict(list))
        for entry in queryset:
            year = entry.date.year
            month = entry.date.month
            grouped[year][month].append({
                'id': entry.id,
                'date': entry.date.isoformat(),
                'content_preview': (entry.content or '')[:400],
                'images_count': entry.images.count(),
                'updated_at': entry.updated_at.isoformat(),
                'trading_account': entry.trading_account_id,
                'trading_account_name': entry.trading_account.name if entry.trading_account else None,
            })

        years_payload = []
        for year in sorted(grouped.keys(), reverse=True):
            months_payload = []
            for month in sorted(grouped[year].keys(), reverse=True):
                months_payload.append({
                    'month': month,
                    'entries': grouped[year][month],
                })
            years_payload.append({
                'year': year,
                'months': months_payload,
            })

        return Response({'years': years_payload})

    @action(detail=True, methods=['post'], parser_classes=[MultiPartParser, FormParser])
    def images(self, request, pk=None):
        entry = self.get_object()
        image = request.FILES.get('image')
        caption = request.data.get('caption', '')

        if not image:
            return Response(
                {'error': 'Aucun fichier image fourni.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # objects.create() n'exécute pas les validateurs du champ : validation explicite obligatoire.
        try:
            validate_journal_image(image)
        except DjangoValidationError as exc:
            return Response(
                {'error': ' '.join(exc.messages)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        max_order = entry.images.aggregate(max_order=Max('order')).get('max_order') or 0
        journal_image = DailyJournalImage.objects.create(
            entry=entry,
            image=image,
            caption=caption,
            order=max_order + 1,
        )
        serializer = DailyJournalImageSerializer(journal_image, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(
        detail=True,
        methods=['patch', 'delete'],
        url_path='images/(?P<image_id>[^/.]+)',
    )
    def image_detail(self, request, pk=None, image_id=None):
        entry = self.get_object()
        image = get_object_or_404(DailyJournalImage, pk=image_id, entry=entry)

        if request.method == 'DELETE':
            image.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)

        serializer = DailyJournalImageUpdateSerializer(image, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(DailyJournalImageSerializer(image, context={'request': request}).data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
@throttle_classes([ProtectedMediaThrottle])
def serve_journal_image_file(request, pk: int):
    """
    Sert le fichier image après vérification d'un jeton signé (lié à l'image et au propriétaire).
    Permet l'affichage dans <img src> sans en-tête Authorization.
    """
    raw = (request.GET.get('s') or '').strip()
    if not raw:
        return Response(status=status.HTTP_403_FORBIDDEN)
    try:
        payload = load_journal_image_payload(raw)
    except (signing.BadSignature, signing.SignatureExpired):
        return Response(status=status.HTTP_403_FORBIDDEN)

    if payload.get('i') != pk:
        return Response(status=status.HTTP_403_FORBIDDEN)

    journal_image = get_object_or_404(
        DailyJournalImage.objects.select_related('entry'),
        pk=pk,
        entry__user_id=payload['u'],
    )
    if not journal_image.image:
        return Response(status=status.HTTP_404_NOT_FOUND)

    # Fichiers hérités d'avant la validation à l'upload : jamais servis s'ils ne sont pas des images.
    extension = os.path.splitext(journal_image.image.name)[1].lower()
    content_type = JOURNAL_IMAGE_CONTENT_TYPES.get(extension)
    if content_type is None:
        return Response(status=status.HTTP_404_NOT_FOUND)

    file_handle = journal_image.image.open('rb')
    response = FileResponse(file_handle, content_type=content_type)
    response['Cache-Control'] = 'private, max-age=3600'
    response['X-Content-Type-Options'] = 'nosniff'
    response['Content-Disposition'] = 'inline'
    response['Content-Security-Policy'] = "default-src 'none'; sandbox"
    return response
