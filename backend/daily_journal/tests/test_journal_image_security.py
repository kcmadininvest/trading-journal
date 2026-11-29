"""Sécurité upload / service des images du journal (XSS stockée, contenu non-image, IDOR)."""
import shutil
import tempfile
from datetime import date
from io import BytesIO
from urllib.parse import urlparse

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from accounts.models import User
from daily_journal.image_access import sign_journal_image_payload
from daily_journal.models import DailyJournalEntry, DailyJournalImage

_TMP_MEDIA = tempfile.mkdtemp(prefix='tj-journal-img-tests-')

_HTML_PAYLOAD = b'<html><body><script>alert(document.domain)</script></body></html>'
_SVG_PAYLOAD = (
    b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)">'
    b'<script>alert(document.cookie)</script></svg>'
)


def _png_bytes(size: tuple[int, int] = (120, 120)) -> bytes:
    buffer = BytesIO()
    Image.new('RGB', size, color=(10, 120, 200)).save(buffer, format='PNG')
    return buffer.getvalue()


@override_settings(MEDIA_ROOT=_TMP_MEDIA)
class JournalImageUploadSecurityTests(APITestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        super().tearDownClass()
        shutil.rmtree(_TMP_MEDIA, ignore_errors=True)

    def setUp(self) -> None:
        self.owner = User.objects.create_user(
            email='journal-img-owner@example.com',
            username='journal_img_owner',
            password='testpass123',
        )
        self.other = User.objects.create_user(
            email='journal-img-other@example.com',
            username='journal_img_other',
            password='testpass123',
        )
        self.entry = DailyJournalEntry.objects.create(user=self.owner, date=date(2026, 11, 20))
        self.upload_url = f'/api/daily-journal/entries/{self.entry.pk}/images/'
        self.client.force_authenticate(user=self.owner)

    def _upload(self, name: str, content: bytes, content_type: str):
        return self.client.post(
            self.upload_url,
            {'image': SimpleUploadedFile(name, content, content_type=content_type)},
            format='multipart',
        )

    def _assert_rejected(self, response) -> None:
        self.assertEqual(response.status_code, 400, getattr(response, 'data', None))
        self.assertFalse(DailyJournalImage.objects.filter(entry=self.entry).exists())

    def test_valid_png_is_accepted_and_renamed_server_side(self) -> None:
        response = self._upload('my-chart.png', _png_bytes(), 'image/png')

        self.assertEqual(response.status_code, 201, response.data)
        image = DailyJournalImage.objects.get(entry=self.entry)
        stored_name = image.image.name.rsplit('/', 1)[-1]
        self.assertNotIn('my-chart', stored_name)
        self.assertRegex(stored_name, r'^[0-9a-f]{32}\.png$')

    def test_html_file_is_rejected(self) -> None:
        self._assert_rejected(self._upload('evil.html', _HTML_PAYLOAD, 'text/html'))

    def test_svg_file_is_rejected(self) -> None:
        self._assert_rejected(self._upload('evil.svg', _SVG_PAYLOAD, 'image/svg+xml'))

    def test_html_disguised_as_png_is_rejected(self) -> None:
        self._assert_rejected(self._upload('evil.png', _HTML_PAYLOAD, 'image/png'))

    def test_javascript_file_is_rejected(self) -> None:
        self._assert_rejected(self._upload('evil.js', b'alert(1)', 'application/javascript'))

    def test_oversized_file_is_rejected(self) -> None:
        oversized = _png_bytes() + b'\0' * (5 * 1024 * 1024)
        self._assert_rejected(self._upload('big.png', oversized, 'image/png'))

    def test_cannot_upload_to_another_users_entry(self) -> None:
        self.client.force_authenticate(user=self.other)
        response = self._upload('chart.png', _png_bytes(), 'image/png')

        self.assertEqual(response.status_code, 404)
        self.assertFalse(DailyJournalImage.objects.filter(entry=self.entry).exists())


@override_settings(MEDIA_ROOT=_TMP_MEDIA)
class JournalImageServeSecurityTests(APITestCase):
    def setUp(self) -> None:
        self.owner = User.objects.create_user(
            email='journal-serve-owner@example.com',
            username='journal_serve_owner',
            password='testpass123',
        )
        self.entry = DailyJournalEntry.objects.create(user=self.owner, date=date(2026, 11, 21))

    def _serve(self, image: DailyJournalImage, token: str | None = None):
        signed = token if token is not None else sign_journal_image_payload(image.pk, self.owner.pk)
        return self.client.get(f'/api/daily-journal/journal-images/{image.pk}/', {'s': signed})

    def test_valid_image_served_with_hardening_headers(self) -> None:
        image = DailyJournalImage.objects.create(
            entry=self.entry,
            image=SimpleUploadedFile('ok.png', _png_bytes(), content_type='image/png'),
        )

        response = self._serve(image)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/png')
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(response['Content-Disposition'], 'inline')
        self.assertIn('sandbox', response['Content-Security-Policy'])
        self.assertTrue(b''.join(response.streaming_content).startswith(b'\x89PNG'))

    def test_legacy_non_image_file_is_never_served(self) -> None:
        # Simule un fichier déposé avant le correctif (objects.create contourne les validateurs).
        legacy = DailyJournalImage.objects.create(
            entry=self.entry,
            image=SimpleUploadedFile('legacy.html', _HTML_PAYLOAD, content_type='text/html'),
        )

        response = self._serve(legacy)

        self.assertEqual(response.status_code, 404)

    def test_missing_or_forged_signature_is_refused(self) -> None:
        image = DailyJournalImage.objects.create(
            entry=self.entry,
            image=SimpleUploadedFile('ok.png', _png_bytes(), content_type='image/png'),
        )

        self.assertEqual(self.client.get(f'/api/daily-journal/journal-images/{image.pk}/').status_code, 403)
        self.assertEqual(self._serve(image, token='forged:token').status_code, 403)

    def test_token_for_another_image_is_refused(self) -> None:
        first = DailyJournalImage.objects.create(
            entry=self.entry,
            image=SimpleUploadedFile('a.png', _png_bytes(), content_type='image/png'),
        )
        second = DailyJournalImage.objects.create(
            entry=self.entry,
            image=SimpleUploadedFile('b.png', _png_bytes(), content_type='image/png'),
        )

        token_for_first = sign_journal_image_payload(first.pk, self.owner.pk)

        self.assertEqual(self._serve(second, token=token_for_first).status_code, 403)

    def test_entry_listing_exposes_working_signed_url(self) -> None:
        image = DailyJournalImage.objects.create(
            entry=self.entry,
            image=SimpleUploadedFile('ok.png', _png_bytes(), content_type='image/png'),
        )
        self.client.force_authenticate(user=self.owner)

        response = self.client.get(f'/api/daily-journal/entries/{self.entry.pk}/')

        self.assertEqual(response.status_code, 200)
        parsed = urlparse(response.data['images'][0]['image_url'])
        self.assertEqual(parsed.path, f'/api/daily-journal/journal-images/{image.pk}/')
        self.client.force_authenticate(user=None)
        served = self.client.get(f'{parsed.path}?{parsed.query}')
        self.assertEqual(served.status_code, 200)
