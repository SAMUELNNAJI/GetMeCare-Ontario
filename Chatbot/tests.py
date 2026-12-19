from django.test import TestCase
from django.urls import reverse

from Account.models import CaregiverProfile, CustomUser
from Chatbot.views import _get_chat_block_reason


class CaregiverChatPaymentGateTests(TestCase):
    def setUp(self):
        self.caregiver = CustomUser.objects.create_user(
            username='caregiver',
            password='test-password',
            role=CustomUser.CAREGIVER,
        )

    def test_unpaid_caregiver_is_blocked_from_chat(self):
        CaregiverProfile.objects.create(
            user=self.caregiver,
            status=CaregiverProfile.STATUS_ACTIVE,
        )
        self.client.force_login(self.caregiver)

        response = self.client.get(reverse('chat_start', args=[self.caregiver.pk]))

        self.assertRedirects(
            response,
            reverse('CareGiverAcc:activate_shift_access'),
            fetch_redirect_response=False,
        )

    def test_paid_caregiver_passes_payment_gate(self):
        from django.utils import timezone

        CaregiverProfile.objects.create(
            user=self.caregiver,
            status=CaregiverProfile.STATUS_ACTIVE,
            shift_access_paid_at=timezone.now(),
        )

        block = _get_chat_block_reason(self.caregiver)

        self.assertIsNone(block)


class GuestApplyModalTests(TestCase):
    def test_browse_jobs_shows_auth_modal_trigger_for_guest(self):
        response = self.client.get(reverse('browse_jobs'))

        self.assertContains(response, 'apply-auth-trigger')
        self.assertContains(response, 'id="applyAuthModal"')
