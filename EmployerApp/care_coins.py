"""
Care Coins wallet, unlock, and 24-hour auto-refund service layer.

Packages (CAD):
  - quick_match   : $9.99 CAD  -> 3 Care Coins
  - family_choice : $19.99 CAD -> 10 Care Coins + priority badge on care requests
"""

from datetime import timedelta
from decimal import Decimal
import logging

from django.db import transaction
from django.utils import timezone

from Account.models import (
    CareCoinTransaction,
    CaregiverUnlock,
    CustomUser,
    EmployerPayment,
    EmployerProfile,
    Notification,
)

logger = logging.getLogger(__name__)

AUTO_REFUND_HOURS = 24

CARE_COIN_PACKAGES = {
    'quick_match': {
        'key': 'quick_match',
        'name': 'Quick Match Pack',
        'price_cad': Decimal('9.99'),
        'coins': 3,
        'most_popular': False,
        'priority_badge': False,
        'benefits': (
            'Unlock direct chat & phone contact with up to 3 '
            'VSC-verified PSWs + unlimited messaging.'
        ),
    },
    'family_choice': {
        'key': 'family_choice',
        'name': 'Family Choice Pack',
        'price_cad': Decimal('19.99'),
        'coins': 10,
        'most_popular': True,
        'priority_badge': True,
        'benefits': (
            'Unlock direct chat & phone contact with up to 10 '
            'VSC-verified PSWs + unlimited messaging + priority badge on care requests.'
        ),
    },
}


def get_care_coin_packages() -> list[dict]:
    """Return ordered Care Coin packages for UI rendering."""
    return [CARE_COIN_PACKAGES['quick_match'], CARE_COIN_PACKAGES['family_choice']]


def get_active_unlock(employer: CustomUser, caregiver: CustomUser) -> CaregiverUnlock | None:
    """Return the active or replied unlock for (employer, caregiver), if any."""
    if not employer or not caregiver:
        return None
    return (
        CaregiverUnlock.objects.filter(
            employer=employer,
            caregiver=caregiver,
            status__in=[CaregiverUnlock.STATUS_ACTIVE, CaregiverUnlock.STATUS_REPLIED],
        )
        .order_by('-unlocked_at')
        .first()
    )


def is_caregiver_unlocked(employer: CustomUser, caregiver: CustomUser) -> bool:
    """True if the employer has an active or replied unlock for this caregiver."""
    return get_active_unlock(employer, caregiver) is not None


def is_phone_revealed(employer: CustomUser, caregiver: CustomUser) -> bool:
    """True only after the unlocked caregiver has replied in-app (prevents grab-and-refund)."""
    unlock = get_active_unlock(employer, caregiver)
    return unlock is not None and unlock.status == CaregiverUnlock.STATUS_REPLIED


def unlock_caregiver(
    employer: CustomUser,
    caregiver: CustomUser,
) -> tuple[bool, CaregiverUnlock | None, str]:
    """
    Ensure an employer has unlocked a caregiver, deducting 1 Care Coin if needed.

    Returns (ok, unlock_obj, status_code) where status_code is one of:
      - 'already_unlocked'
      - 'unlocked'
      - 'insufficient_coins'
      - 'invalid_users'
    """
    if not employer.is_employer or not caregiver.is_caregiver:
        return False, None, 'invalid_users'

    with transaction.atomic():
        EmployerProfile.objects.get_or_create(user=employer)
        profile = EmployerProfile.objects.select_for_update().get(user=employer)

        existing = get_active_unlock(employer, caregiver)
        if existing:
            return True, existing, 'already_unlocked'

        if profile.care_coins < 1:
            return False, None, 'insufficient_coins'

        profile.care_coins -= 1
        profile.save(update_fields=['care_coins', 'updated_at'])

        unlock = CaregiverUnlock.objects.create(
            employer=employer,
            caregiver=caregiver,
            coins_spent=1,
            status=CaregiverUnlock.STATUS_ACTIVE,
        )
        CareCoinTransaction.objects.create(
            employer=employer,
            transaction_type=CareCoinTransaction.TYPE_UNLOCK,
            amount=-1,
            balance_after=profile.care_coins,
            caregiver=caregiver,
            description=f'Unlocked contact with {caregiver.get_full_name()}',
        )
        return True, unlock, 'unlocked'


def credit_care_coins_purchase(
    employer: CustomUser,
    package_key: str,
    reference: str,
) -> bool:
    """
    Credit Care Coins from a completed package purchase (idempotent by reference).
    Returns True if newly credited, False if already processed or invalid package.
    """
    pkg = CARE_COIN_PACKAGES.get(package_key)
    if not pkg:
        logger.warning('Unknown Care Coin package_key=%s', package_key)
        return False

    with transaction.atomic():
        if reference and CareCoinTransaction.objects.filter(
            payment_reference=reference,
            transaction_type=CareCoinTransaction.TYPE_PURCHASE,
        ).exists():
            return False

        EmployerProfile.objects.get_or_create(user=employer)
        profile = EmployerProfile.objects.select_for_update().get(user=employer)

        profile.care_coins += pkg['coins']
        update_fields = ['care_coins', 'updated_at']
        if pkg['priority_badge'] and not profile.has_priority_badge:
            profile.has_priority_badge = True
            update_fields.append('has_priority_badge')
        if not profile.is_active:
            profile.is_active = True
            profile.activation_paid_at = timezone.now()
            update_fields.extend(['is_active', 'activation_paid_at'])
        profile.save(update_fields=update_fields)

        CareCoinTransaction.objects.create(
            employer=employer,
            transaction_type=CareCoinTransaction.TYPE_PURCHASE,
            amount=pkg['coins'],
            balance_after=profile.care_coins,
            package_key=pkg['key'],
            payment_reference=reference,
            description=f"{pkg['name']} ({pkg['coins']} Care Coins)",
        )
        EmployerPayment.objects.create(
            employer=employer,
            payment_type=EmployerPayment.TYPE_CARE_COINS,
            amount=pkg['price_cad'],
            status=EmployerPayment.STATUS_COMPLETED,
            payment_reference=reference,
            description=f"{pkg['name']} — {pkg['coins']} Care Coins",
        )
        Notification.send(
            user=employer,
            title=f"{pkg['coins']} Care Coins Added",
            message=(
                f"Your {pkg['name']} purchase is complete. "
                f"You now have {profile.care_coins} Care Coin(s) available."
            ),
            notification_type=Notification.TYPE_PAYMENT,
            link='/employer/',
        )
        return True


def record_employer_message(
    employer: CustomUser,
    caregiver: CustomUser,
    sent_at=None,
) -> None:
    """Record timestamp of employer's first message on an active unlock."""
    if not employer.is_employer or not caregiver.is_caregiver:
        return
    now = sent_at or timezone.now()
    CaregiverUnlock.objects.filter(
        employer=employer,
        caregiver=caregiver,
        status=CaregiverUnlock.STATUS_ACTIVE,
        first_employer_message_at__isnull=True,
    ).update(first_employer_message_at=now)


def record_caregiver_reply(
    caregiver: CustomUser,
    employer: CustomUser,
    replied_at=None,
) -> None:
    """Mark an active unlock as replied when the caregiver responds."""
    if not caregiver.is_caregiver or not employer.is_employer:
        return
    now = replied_at or timezone.now()
    CaregiverUnlock.objects.filter(
        employer=employer,
        caregiver=caregiver,
        status=CaregiverUnlock.STATUS_ACTIVE,
        caregiver_replied_at__isnull=True,
    ).update(
        caregiver_replied_at=now,
        status=CaregiverUnlock.STATUS_REPLIED,
    )


def process_expired_unlocks(employer: CustomUser | None = None, now=None) -> int:
    """
    24-Hour Auto-Refund Rule:
    If an unlocked caregiver does not reply within 24 hours of the employer's
    first message, automatically credit 1 Care Coin back to the employer's wallet.
    """
    current_time = now or timezone.now()
    cutoff = current_time - timedelta(hours=AUTO_REFUND_HOURS)

    qs = CaregiverUnlock.objects.filter(
        status=CaregiverUnlock.STATUS_ACTIVE,
        caregiver_replied_at__isnull=True,
        first_employer_message_at__isnull=False,
        first_employer_message_at__lte=cutoff,
    )
    if employer is not None:
        qs = qs.filter(employer=employer)

    refunded_count = 0
    for unlock_id in qs.values_list('pk', flat=True):
        with transaction.atomic():
            unlock = (
                CaregiverUnlock.objects.select_for_update()
                .select_related('employer', 'caregiver')
                .filter(pk=unlock_id)
                .first()
            )
            if (
                not unlock
                or unlock.status != CaregiverUnlock.STATUS_ACTIVE
                or unlock.caregiver_replied_at is not None
            ):
                continue

            EmployerProfile.objects.get_or_create(user=unlock.employer)
            profile = EmployerProfile.objects.select_for_update().get(user=unlock.employer)
            profile.care_coins += unlock.coins_spent
            profile.save(update_fields=['care_coins', 'updated_at'])

            unlock.status = CaregiverUnlock.STATUS_REFUNDED
            unlock.refunded_at = current_time
            unlock.save(update_fields=['status', 'refunded_at'])

            CareCoinTransaction.objects.create(
                employer=unlock.employer,
                transaction_type=CareCoinTransaction.TYPE_REFUND,
                amount=unlock.coins_spent,
                balance_after=profile.care_coins,
                caregiver=unlock.caregiver,
                description=(
                    f"24h auto-refund: {unlock.caregiver.get_full_name()} "
                    f"did not reply within 24 hours"
                ),
            )
            Notification.send(
                user=unlock.employer,
                title='1 Care Coin Auto-Refunded',
                message=(
                    f"{unlock.caregiver.get_full_name()} did not reply within 24 hours. "
                    f"1 Care Coin has been automatically credited back to your wallet."
                ),
                notification_type=Notification.TYPE_PAYMENT,
                link='/employer/',
            )
            refunded_count += 1

    return refunded_count
