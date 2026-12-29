from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from Account.models import (
    CareCoinTransaction,
    CaregiverProfile,
    CaregiverUnlock,
    CustomUser,
    EmployerPayment,
    EmployerProfile,
    JobPosting,
)
from Chatbot.models import DirectConversation, DirectMessage
from EmployerApp.care_coins import (
    credit_care_coins_purchase,
    process_expired_unlocks,
    unlock_caregiver,
)


class CareCoinsFlowTests(TestCase):
    def setUp(self):
        self.employer = CustomUser.objects.create_user(
            username='emp1',
            email='emp1@example.com',
            password='Password123!',
            first_name='Alice',
            last_name='Employer',
            role=CustomUser.EMPLOYER,
        )
        self.emp_profile = EmployerProfile.objects.create(user=self.employer, care_coins=0)

        self.caregiver = CustomUser.objects.create_user(
            username='cg1',
            email='cg1@example.com',
            password='Password123!',
            first_name='Bob',
            last_name='Caregiver',
            phone='613-555-0199',
            role=CustomUser.CAREGIVER,
        )
        self.cg_profile = CaregiverProfile.objects.create(
            user=self.caregiver,
            status=CaregiverProfile.STATUS_ACTIVE,
            account_status=CaregiverProfile.ACCOUNT_ACTIVE,
            shift_access_paid_at=timezone.now(),
            hourly_rate=Decimal('28.00'),
            city='Ottawa',
        )

    def test_free_actions_with_zero_coins(self):
        self.client.force_login(self.employer)

        # 1. Post a care request for free (0 coins)
        resp = self.client.post(
            reverse('EmployerApp:post_job'),
            {
                'title': 'Evening Companion Care',
                'care_type': 'companion',
                'city': 'Ottawa',
                'description': 'Looking for help in the evenings.',
                'hours_per_week': 12,
                'hourly_rate': '26.00',
                'schedule': 'flexible',
            },
        )
        self.assertRedirects(resp, reverse('EmployerApp:my_jobs'))
        self.assertTrue(JobPosting.objects.filter(employer=self.employer, title='Evening Companion Care').exists())

        # 2. Browse full PSW profile for free (0 coins) — displays Care Coins modal packages
        prof_resp = self.client.get(reverse('caregiver_profile', kwargs={'pk': self.cg_profile.pk}))
        self.assertEqual(prof_resp.status_code, 200)
        self.assertContains(prof_resp, 'Quick Match Pack')
        self.assertContains(prof_resp, '$9.99 CAD')
        self.assertContains(prof_resp, 'Family Choice Pack')
        self.assertContains(prof_resp, '$19.99 CAD')
        self.assertContains(prof_resp, 'MOST POPULAR')

        # 3. View incoming job application conversation for free (0 coins)
        conv, _ = DirectConversation.get_or_create_for(self.employer, self.caregiver)
        DirectMessage.objects.create(
            conversation=conv,
            sender=self.caregiver,
            body='Hi! I saw your job post and would love to apply.',
        )
        room_resp = self.client.get(reverse('chat_room', kwargs={'conv_id': conv.pk}))
        self.assertEqual(room_resp.status_code, 200)
        self.assertContains(room_resp, 'Unlock Direct Reply')

    def test_zero_coins_blocks_message_send_with_402(self):
        self.client.force_login(self.employer)
        conv, _ = DirectConversation.get_or_create_for(self.employer, self.caregiver)
        DirectMessage.objects.create(
            conversation=conv,
            sender=self.caregiver,
            body='Interested in your care request.',
        )

        # chat_start redirects to chat_room?checkout=1 for existing application thread
        start_resp = self.client.get(reverse('chat_start', kwargs={'user_id': self.caregiver.pk}))
        self.assertEqual(start_resp.status_code, 302)
        self.assertIn('checkout=1', start_resp.url)

        # chat_send returns 402 with needs_coins=True
        send_resp = self.client.post(
            reverse('chat_send', kwargs={'conv_id': conv.pk}),
            {'body': 'Hello Bob!'},
        )
        self.assertEqual(send_resp.status_code, 402)
        self.assertTrue(send_resp.json()['needs_coins'])

    def test_one_coin_unlock_and_unlimited_followups(self):
        self.emp_profile.care_coins = 2
        self.emp_profile.save(update_fields=['care_coins'])
        self.client.force_login(self.employer)

        # Clicking Contact / Message Caregiver deducts 1 coin
        start_resp = self.client.get(reverse('chat_start', kwargs={'user_id': self.caregiver.pk}))
        self.assertEqual(start_resp.status_code, 302)

        self.emp_profile.refresh_from_db()
        self.assertEqual(self.emp_profile.care_coins, 1)
        self.assertTrue(
            CaregiverUnlock.objects.filter(
                employer=self.employer,
                caregiver=self.caregiver,
                status=CaregiverUnlock.STATUS_ACTIVE,
            ).exists()
        )

        conv, _ = DirectConversation.get_or_create_for(self.employer, self.caregiver)

        # Multiple follow-up messages are 100% free (do NOT deduct another coin)
        for idx in range(3):
            r = self.client.post(
                reverse('chat_send', kwargs={'conv_id': conv.pk}),
                {'body': f'Follow-up message #{idx}'},
            )
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.json()['ok'])

        self.emp_profile.refresh_from_db()
        self.assertEqual(self.emp_profile.care_coins, 1)

        # Caregiver phone number remains hidden until caregiver replies in-app
        prof_resp = self.client.get(reverse('caregiver_profile', kwargs={'pk': self.cg_profile.pk}))
        self.assertNotContains(prof_resp, '613-555-0199')
        room_resp = self.client.get(reverse('chat_room', kwargs={'conv_id': conv.pk}))
        self.assertNotContains(room_resp, '613-555-0199')

        # Once caregiver replies in-app, phone number is revealed
        self.client.force_login(self.caregiver)
        self.client.post(reverse('chat_send', kwargs={'conv_id': conv.pk}), {'body': 'Happy to help!'})

        self.client.force_login(self.employer)
        prof_resp = self.client.get(reverse('caregiver_profile', kwargs={'pk': self.cg_profile.pk}))
        self.assertContains(prof_resp, '613-555-0199')
        room_resp = self.client.get(reverse('chat_room', kwargs={'conv_id': conv.pk}))
        self.assertContains(room_resp, '613-555-0199')

    def test_24_hour_auto_refund_rule(self):
        self.emp_profile.care_coins = 1
        self.emp_profile.save(update_fields=['care_coins'])

        ok, unlock, status_code = unlock_caregiver(self.employer, self.caregiver)
        self.assertTrue(ok)
        self.assertEqual(status_code, 'unlocked')
        self.emp_profile.refresh_from_db()
        self.assertEqual(self.emp_profile.care_coins, 0)

        # Simulate employer's first message sent 25 hours ago with no caregiver reply
        unlock.first_employer_message_at = timezone.now() - timedelta(hours=25)
        unlock.save(update_fields=['first_employer_message_at'])

        refunded = process_expired_unlocks(employer=self.employer)
        self.assertEqual(refunded, 1)

        self.emp_profile.refresh_from_db()
        unlock.refresh_from_db()
        self.assertEqual(self.emp_profile.care_coins, 1)
        self.assertEqual(unlock.status, CaregiverUnlock.STATUS_REFUNDED)
        self.assertTrue(
            CareCoinTransaction.objects.filter(
                employer=self.employer,
                transaction_type=CareCoinTransaction.TYPE_REFUND,
                amount=1,
            ).exists()
        )

    def test_no_refund_when_caregiver_replied(self):
        self.emp_profile.care_coins = 1
        self.emp_profile.save(update_fields=['care_coins'])

        self.client.force_login(self.employer)
        self.client.get(reverse('chat_start', kwargs={'user_id': self.caregiver.pk}))
        conv, _ = DirectConversation.get_or_create_for(self.employer, self.caregiver)

        self.client.post(reverse('chat_send', kwargs={'conv_id': conv.pk}), {'body': 'Hi Bob!'})

        # Caregiver replies
        self.client.force_login(self.caregiver)
        self.client.post(reverse('chat_send', kwargs={'conv_id': conv.pk}), {'body': 'Hi Alice!'})

        unlock = CaregiverUnlock.objects.get(employer=self.employer, caregiver=self.caregiver)
        self.assertEqual(unlock.status, CaregiverUnlock.STATUS_REPLIED)

        # Even after 25 hours, no refund happens because caregiver replied
        CaregiverUnlock.objects.filter(pk=unlock.pk).update(
            first_employer_message_at=timezone.now() - timedelta(hours=25)
        )
        self.assertEqual(process_expired_unlocks(employer=self.employer), 0)
        self.emp_profile.refresh_from_db()
        self.assertEqual(self.emp_profile.care_coins, 0)

    def test_credit_care_coins_packages_and_idempotency(self):
        # Quick Match Pack ($9.99 -> 3 coins)
        credited = credit_care_coins_purchase(self.employer, 'quick_match', 'REF-QM-1')
        self.assertTrue(credited)
        # Idempotent replay
        self.assertFalse(credit_care_coins_purchase(self.employer, 'quick_match', 'REF-QM-1'))

        self.emp_profile.refresh_from_db()
        self.assertEqual(self.emp_profile.care_coins, 3)
        self.assertFalse(self.emp_profile.has_priority_badge)

        # Family Choice Pack ($19.99 -> 10 coins + priority badge)
        credited_fc = credit_care_coins_purchase(self.employer, 'family_choice', 'REF-FC-1')
        self.assertTrue(credited_fc)
        self.emp_profile.refresh_from_db()
        self.assertEqual(self.emp_profile.care_coins, 13)
        self.assertTrue(self.emp_profile.has_priority_badge)
        self.assertEqual(
            EmployerPayment.objects.filter(
                employer=self.employer,
                payment_type=EmployerPayment.TYPE_CARE_COINS,
            ).count(),
            2,
        )

    @patch('EmployerApp.stripe_payments.create_checkout_session')
    def test_stripe_care_coins_checkout_redirects(self, mock_create):
        mock_create.return_value = type('Session', (), {'url': 'https://checkout.stripe.com/test'})()
        self.client.force_login(self.employer)
        resp = self.client.post(
            reverse('EmployerApp:stripe_care_coins_checkout'),
            {'package_key': 'family_choice'},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, 'https://checkout.stripe.com/test')
        mock_create.assert_called_once()
        self.assertEqual(mock_create.call_args.kwargs['amount'], 19.99)


class HomepageAndHowItWorksCopyTests(TestCase):
    def test_homepage_safety_boxes_updated(self):
        resp = self.client.get(reverse('home'))
        self.assertEqual(resp.status_code, 200)
        body = ' '.join(resp.content.decode('utf-8').split())
        self.assertIn('Direct Connection, Zero Agency Markups', body)
        self.assertIn(
            'Browse VSC-verified PSWs for free and use Care Coins to message and hire caregivers directly.',
            body,
        )
        self.assertIn('24-Hour Response Guarantee', body)
        self.assertIn(
            'Pay caregivers directly at their hourly rate. If a caregiver doesn’t reply within 24 hours, your Care Coin is automatically refunded.',
            body,
        )
        self.assertNotIn('Admin-Mediated Matching', body)
        self.assertNotIn('No Charge Until Shift Completes', body)

    def test_how_it_works_updated_to_care_coins(self):
        resp = self.client.get(reverse('how_it_works'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Care Coins')
        self.assertNotContains(resp, '$39 CAD admin vetting fee')
        self.assertNotContains(resp, '85% goes directly to your caregiver')


class RemovedShiftsAndDisputesTests(TestCase):
    def setUp(self):
        self.employer = CustomUser.objects.create_user(
            username='emp_nodisp',
            email='empnodisp@example.com',
            password='Password123!',
            role=CustomUser.EMPLOYER,
        )
        EmployerProfile.objects.create(user=self.employer)

    def test_dashboard_does_not_show_my_shifts_or_disputes(self):
        self.client.force_login(self.employer)
        resp = self.client.get(reverse('EmployerApp:dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'My Shifts')
        self.assertNotContains(resp, 'My Disputes')
        self.assertNotContains(resp, 'Dispute a Shift')
        self.assertNotContains(resp, 'disputeShiftCard')

    def test_shifts_and_disputes_urls_removed(self):
        self.client.force_login(self.employer)
        self.assertEqual(self.client.get('/employer/shifts/').status_code, 404)
        self.assertEqual(self.client.get('/employer/disputes/').status_code, 404)
        self.assertEqual(self.client.post('/employer/disputes/submit/').status_code, 404)
