from django.core import mail
from django.test import TestCase

from django.urls import reverse

from Account.models import CaregiverProfile, CustomUser, EmployerPayment, JobPosting


class DeleteJobRequestTests(TestCase):
    def setUp(self):
        self.admin = CustomUser.objects.create_user(
            username='admin',
            password='test-password-123',
            is_staff=True,
        )
        self.employer = CustomUser.objects.create_user(
            username='employer',
            password='test-password-123',
            role=CustomUser.EMPLOYER,
        )
        self.job = JobPosting.objects.create(
            employer=self.employer,
            title='In-home care',
            care_type='senior_elder',
            city='Ottawa',
        )
        self.url = reverse('AdminApp:delete_job_request', args=[self.job.pk])

    def test_staff_can_delete_care_request_with_post(self):
        self.client.force_login(self.admin)

        response = self.client.post(self.url)

        self.assertRedirects(response, reverse('AdminApp:job_requests'))
        self.assertFalse(JobPosting.objects.filter(pk=self.job.pk).exists())
        self.assertTrue(CustomUser.objects.filter(pk=self.employer.pk).exists())

    def test_get_does_not_delete_care_request(self):
        self.client.force_login(self.admin)

        response = self.client.get(self.url)

        self.assertRedirects(response, reverse('AdminApp:job_requests'))
        self.assertTrue(JobPosting.objects.filter(pk=self.job.pk).exists())

    def test_non_staff_cannot_delete_care_request(self):
        self.client.force_login(self.employer)

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('Account:login'))
        self.assertTrue(JobPosting.objects.filter(pk=self.job.pk).exists())


class BroadcastEmailTests(TestCase):
    def setUp(self):
        self.admin = CustomUser.objects.create_user(
            username='adm_bcast',
            email='admin@example.com',
            password='test-password-123',
            is_staff=True,
        )
        self.employer = CustomUser.objects.create_user(
            username='emp_bcast',
            email='employer@example.com',
            password='test-password-123',
            role=CustomUser.EMPLOYER,
        )
        self.caregiver = CustomUser.objects.create_user(
            username='cg_bcast',
            email='caregiver@example.com',
            password='test-password-123',
            role=CustomUser.CAREGIVER,
        )
        self.no_email_user = CustomUser.objects.create_user(
            username='noemail_bcast',
            email='',
            password='test-password-123',
            role=CustomUser.EMPLOYER,
        )
        self.url = reverse('AdminApp:broadcast_email')

    def test_non_staff_cannot_access_broadcast_email(self):
        self.client.force_login(self.employer)
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('Account:login'))

    def test_staff_can_view_and_send_broadcast_to_all_users(self):
        self.client.force_login(self.admin)

        get_resp = self.client.get(self.url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, 'Send Email to Registered Users')

        post_resp = self.client.post(
            self.url,
            {
                'audience': 'all',
                'subject': 'Important Update',
                'message': 'Hello everyone,\n\nCare Coins are now live!',
            },
        )
        self.assertRedirects(post_resp, self.url)
        # admin, employer, caregiver each receive 1 individual email; no_email_user skipped
        self.assertEqual(len(mail.outbox), 3)
        recipients = sorted(m.to[0] for m in mail.outbox)
        self.assertEqual(
            recipients,
            ['admin@example.com', 'caregiver@example.com', 'employer@example.com'],
        )
        for msg in mail.outbox:
            self.assertEqual(msg.subject, 'Important Update')
            self.assertEqual(len(msg.to), 1)
            self.assertIn('Care Coins are now live!', msg.body)

    def test_empty_subject_or_message_does_not_send(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            self.url,
            {'audience': 'all', 'subject': '', 'message': 'Body'},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)


class AdminAllPaymentsTests(TestCase):
    def setUp(self):
        from decimal import Decimal
        from django.utils import timezone

        self.admin = CustomUser.objects.create_user(
            username='adm_pay',
            email='admpay@example.com',
            password='test-password-123',
            is_staff=True,
        )
        self.employer = CustomUser.objects.create_user(
            username='emp_pay',
            email='emppay@example.com',
            password='test-password-123',
            role=CustomUser.EMPLOYER,
        )
        self.caregiver = CustomUser.objects.create_user(
            username='cg_pay',
            email='cgpay@example.com',
            password='test-password-123',
            role=CustomUser.CAREGIVER,
        )
        EmployerPayment.objects.create(
            employer=self.employer,
            payment_type=EmployerPayment.TYPE_ACTIVATION,
            amount=Decimal('39.99'),
            status=EmployerPayment.STATUS_COMPLETED,
            payment_reference='ACT-1',
            description='Activation Fee',
        )
        EmployerPayment.objects.create(
            employer=self.employer,
            payment_type=EmployerPayment.TYPE_CARE_COINS,
            amount=Decimal('19.99'),
            status=EmployerPayment.STATUS_COMPLETED,
            payment_reference='COINS-1',
            description='Family Choice Pack — 10 Care Coins',
        )
        CaregiverProfile.objects.create(
            user=self.caregiver,
            shift_access_paid_at=timezone.now(),
            shift_access_payment_reference='CG-REG-1',
        )

    def test_all_payments_shows_activation_care_coins_and_caregiver_fees(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('AdminApp:employer_payments'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'ACT-1')
        self.assertContains(resp, 'COINS-1')
        self.assertContains(resp, 'CG-REG-1')
        self.assertContains(resp, 'Care Coins')
        self.assertContains(resp, 'Shift Access')
