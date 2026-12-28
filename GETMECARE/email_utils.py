"""
GETMECARE — Centralised transactional email helpers.

All outbound mail goes through send_transactional_email() which uses
Django's built-in SMTP backend configured for ZeptoMail.

Trigger points
-------------
• signup                       → send_welcome_email()
• password changed             → send_password_changed_email()
• clock-in                     → send_clock_in_email()
• clock-out                    → send_clock_out_email()
• shift payment confirmed       → send_shift_payment_employer_email()
                                   send_shift_payment_caregiver_email()
• employer activation payment  → send_activation_confirmation_email()
• direct chat (offline)        → send_offline_chat_notification()
• support chat (offline)       → send_support_offline_notification()
• support chat resolved        → send_support_resolved_email()
• admin marks payout paid      → send_payout_notification_email()
• employer submits dispute     → send_dispute_submitted_admin_email()
• admin resolves/dismisses     → send_dispute_resolved_employer_email()
• (password reset uses Django's built-in PasswordResetView — no helper needed)
• password changed successfully   → send_password_changed_email()
"""

from __future__ import annotations

import logging
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils import timezone

logger = logging.getLogger(__name__)

ADMIN_EMAIL: str = getattr(settings, 'ADMIN_EMAIL', 'getmecareontario@gmail.com')
FROM_EMAIL: str  = getattr(settings, 'DEFAULT_FROM_EMAIL', 'GetMeCare Ontario <noreply@getmecare-ontario.com>')
SITE_NAME         = 'GetMeCare Ontario'
SITE_URL          = 'https://getmecare-ontario.com'


# ──────────────────────────────────────────────────────────────
# Internal sender
# ──────────────────────────────────────────────────────────────

def send_transactional_email(
    subject: str,
    to_email: str | list[str],
    html_body: str,
    plain_body: str = '',
) -> bool:
    """Send one transactional email.  Returns True on success, False on error."""
    if isinstance(to_email, str):
        to_email = [to_email]

    plain_body = plain_body or _strip_html(html_body)

    try:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=plain_body,
            from_email=FROM_EMAIL,
            to=to_email,
        )
        msg.attach_alternative(html_body, 'text/html')
        msg.send(fail_silently=False)
        logger.info('Email sent — subject="%s" to=%s', subject, to_email)
        return True
    except Exception:
        logger.exception('Email send failed — subject="%s" to=%s', subject, to_email)
        return False


def _strip_html(html: str) -> str:
    """Very lightweight HTML → plain-text (removes tags only)."""
    import re
    return re.sub(r'<[^>]+>', '', html).strip()


# ──────────────────────────────────────────────────────────────
# Shared HTML wrapper
# ──────────────────────────────────────────────────────────────

def _wrap(content: str) -> str:
    """Wrap content in a branded HTML email shell with logo visible in Gmail.

    Uses a hybrid approach:
    - <style> block in <head> for email clients that support it (Outlook, Apple Mail)
    - Inline styles on structural elements for Gmail which strips <style> blocks
    - Logo rendered as a hosted absolute-URL image so it shows everywhere
    """
    year = timezone.now().year
    logo_url = 'https://getmecare-ontario.com/static/Caregiver/images/sitelog.webp'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{SITE_NAME}</title>
  <style>
    body {{ margin:0; padding:0; background:#f4f6f9; font-family:Arial,sans-serif; }}
    h2   {{ margin-top:0; color:#1a6b4a; font-size:18px; }}
    .info-box {{ background:#f0f9f4; border-left:4px solid #1a6b4a;
                 padding:14px 18px; border-radius:4px; margin:20px 0; }}
    .info-box p {{ margin:4px 0; }}
    .btn {{ display:inline-block; margin-top:20px; padding:12px 28px;
            background:#1a6b4a; color:#ffffff !important; text-decoration:none;
            border-radius:5px; font-size:15px; font-weight:bold; }}
  </style>
</head>
<body style="margin:0;padding:0;background:#f4f6f9;font-family:Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f6f9;padding:24px 0;">
    <tr>
      <td align="center">
        <table width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#ffffff;border-radius:8px;overflow:hidden;box-shadow:0 2px 8px rgba(0,0,0,.08);">

          <!-- HEADER with logo -->
          <tr>
            <td style="background:#1a6b4a;padding:22px 32px;text-align:center;">
              <table cellpadding="0" cellspacing="0" style="margin:0 auto;">
                <tr>
                  <td style="vertical-align:middle;padding-right:10px;">
                    <img src="{logo_url}"
                         alt="{SITE_NAME}"
                         width="36" height="36"
                         style="display:block;width:36px;height:36px;object-fit:contain;border:0;" />
                  </td>
                  <td style="vertical-align:middle;">
                    <span style="font-size:20px;font-weight:700;color:#ffffff;letter-spacing:.4px;font-family:Arial,sans-serif;">
                      GetMe<span style="color:#F0A040;">Care</span>
                    </span>
                    <div style="font-size:9px;letter-spacing:.14em;color:#8fbfaa;text-transform:uppercase;margin-top:2px;font-family:Arial,sans-serif;">
                      Ontario
                    </div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- BODY -->
          <tr>
            <td style="padding:32px;color:#333333;font-size:15px;line-height:1.7;font-family:Arial,sans-serif;">
              {content}
            </td>
          </tr>

          <!-- FOOTER -->
          <tr>
            <td style="background:#f4f6f9;text-align:center;padding:18px 32px;font-size:12px;color:#888888;font-family:Arial,sans-serif;">
              &copy; {year} {SITE_NAME} &nbsp;|&nbsp;
              <a href="{SITE_URL}" style="color:#1a6b4a;text-decoration:none;">{SITE_URL}</a><br />
              Questions? Email us at
              <a href="mailto:{ADMIN_EMAIL}" style="color:#1a6b4a;text-decoration:none;">{ADMIN_EMAIL}</a>
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


# ──────────────────────────────────────────────────────────────
# 1. Welcome email  (fired on signup)
# ──────────────────────────────────────────────────────────────

def send_welcome_email(user) -> bool:
    role_label = 'Employer / Family' if user.is_employer else 'Caregiver / PSW'
    dashboard_url = f'{SITE_URL}/login/'

    content = f"""
    <h2>Welcome to {SITE_NAME}, {user.first_name or user.username}!</h2>
    <p>Your account has been created successfully. Here's a quick summary:</p>
    <div class="info-box">
      <p><strong>Name:</strong> {user.get_full_name() or user.username}</p>
      <p><strong>Email:</strong> {user.email}</p>
      <p><strong>Account type:</strong> {role_label}</p>
    </div>
    <p>
      {'As an <strong>Employer</strong>, you can now post job offers, browse verified caregivers, and book shifts directly through the platform.'
       if user.is_employer else
       'As a <strong>Caregiver</strong>, please complete your profile and upload your documents so our team can verify your account.'}
    </p>
    <a class="btn" href="{dashboard_url}">Go to My Dashboard</a>
    <p style="margin-top:24px;">If you have any questions, reply to this email or contact us at
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    """
    return send_transactional_email(
        subject=f'Welcome to {SITE_NAME} — Your account is ready',
        to_email=user.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 1a. Password changed confirmation
#      (fired after user successfully changes password)
# ──────────────────────────────────────────────────────────────

def send_password_changed_email(user) -> bool:
    profile_url = f'{SITE_URL}/edit-profile/'
    changed_str = timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')

    content = f"""
    <h2>Your password has been changed</h2>
    <p>Hi {user.first_name or user.username}, this is a confirmation that your
       {SITE_NAME} account password was successfully changed.</p>
    <div class="info-box">
      <p><strong>Account:</strong> {user.get_full_name() or user.username}</p>
      <p><strong>Email:</strong> {user.email}</p>
      <p><strong>Changed on:</strong> {changed_str}</p>
    </div>
    <p>If you made this change, no further action is needed.</p>
    <p>If you did <strong>not</strong> change your password, your account may have
       been compromised. Please secure your account immediately by:</p>
    <ul style="padding-left:20px;line-height:2;">
      <li>Contacting us at <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a></li>
      <li>Reviewing any recent account activity</li>
    </ul>
    <a class="btn" href="{profile_url}">Go to My Profile</a>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Your password has been changed',
        to_email=user.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 2. Clock-in notification  (fired when caregiver clocks in)
# ──────────────────────────────────────────────────────────────

def send_clock_in_email(user, shift) -> bool:
    now_str = timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')

    content = f"""
    <h2>You have clocked in — Shift #{shift.pk}</h2>
    <p>Hi {user.first_name or user.username}, this is a confirmation that you have successfully clocked in.</p>
    <div class="info-box">
      <p><strong>Shift #:</strong> {shift.pk}</p>
      <p><strong>Date:</strong> {shift.start_date.strftime('%B %d, %Y')}</p>
      <p><strong>Clock-in time:</strong> {now_str}</p>
      <p><strong>Employer:</strong> {shift.employer.get_full_name()}</p>
      <p><strong>Location:</strong> {shift.city or 'Ontario'}</p>
      <p><strong>Duration booked:</strong> {shift.duration_hours} hrs @ ${shift.hourly_rate}/hr</p>
    </div>
    <p>Have a great shift! If anything comes up, contact the platform at
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    """
    # Notify caregiver
    sent = send_transactional_email(
        subject=f'[{SITE_NAME}] Clock-in confirmed — Shift #{shift.pk}',
        to_email=user.email,
        html_body=_wrap(content),
    )

    # Notify admin
    admin_content = f"""
    <h2>Caregiver Clock-In Alert</h2>
    <div class="info-box">
      <p><strong>Caregiver:</strong> {user.get_full_name()} ({user.email})</p>
      <p><strong>Shift #:</strong> {shift.pk}</p>
      <p><strong>Date:</strong> {shift.start_date.strftime('%B %d, %Y')}</p>
      <p><strong>Clock-in time:</strong> {now_str}</p>
      <p><strong>Employer:</strong> {shift.employer.get_full_name()}</p>
    </div>
    """
    send_transactional_email(
        subject=f'[Admin] Caregiver clocked in — Shift #{shift.pk}',
        to_email=ADMIN_EMAIL,
        html_body=_wrap(admin_content),
    )
    return sent


# ──────────────────────────────────────────────────────────────
# 3. Clock-out notification  (fired when caregiver clocks out)
# ──────────────────────────────────────────────────────────────

def send_clock_out_email(user, shift, log) -> bool:
    now_str = timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')

    content = f"""
    <h2>You have clocked out — Shift #{shift.pk}</h2>
    <p>Hi {user.first_name or user.username}, great work today! Here is your shift summary:</p>
    <div class="info-box">
      <p><strong>Shift #:</strong> {shift.pk}</p>
      <p><strong>Date:</strong> {shift.start_date.strftime('%B %d, %Y')}</p>
      <p><strong>Clock-out time:</strong> {now_str}</p>
      <p><strong>Hours worked (actual):</strong> {log.hours_worked} hrs</p>
      <p><strong>Earnings (85% of booked):</strong> <strong>${log.amount_earned} CAD</strong></p>
      <p><strong>Payment status:</strong> Pending — will be settled by admin</p>
    </div>
    <p>Your earnings will be processed by the admin team. If you have any concerns,
       contact us at <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    """
    sent = send_transactional_email(
        subject=f'[{SITE_NAME}] Clock-out confirmed — Shift #{shift.pk}',
        to_email=user.email,
        html_body=_wrap(content),
    )

    # Notify admin
    admin_content = f"""
    <h2>Caregiver Clock-Out Alert</h2>
    <div class="info-box">
      <p><strong>Caregiver:</strong> {user.get_full_name()} ({user.email})</p>
      <p><strong>Shift #:</strong> {shift.pk}</p>
      <p><strong>Date:</strong> {shift.start_date.strftime('%B %d, %Y')}</p>
      <p><strong>Clock-out time:</strong> {now_str}</p>
      <p><strong>Hours worked:</strong> {log.hours_worked} hrs</p>
      <p><strong>Earnings due:</strong> ${log.amount_earned} CAD</p>
    </div>
    <p>Please review and process payment for this caregiver.</p>
    """
    send_transactional_email(
        subject=f'[Admin] Caregiver clocked out — Shift #{shift.pk} — action required',
        to_email=ADMIN_EMAIL,
        html_body=_wrap(admin_content),
    )
    return sent


# ──────────────────────────────────────────────────────────────
# 4. Shift payment — employer confirmation
# ──────────────────────────────────────────────────────────────

def send_shift_payment_employer_email(employer, shift, payment) -> bool:
    content = f"""
    <h2>Payment Confirmed — Shift #{shift.pk}</h2>
    <p>Hi {employer.first_name or employer.username}, your payment has been received and your shift is now confirmed.</p>
    <div class="info-box">
      <p><strong>Payment reference:</strong> {payment.payment_reference}</p>
      <p><strong>Shift #:</strong> {shift.pk}</p>
      <p><strong>Caregiver:</strong> {shift.caregiver.get_full_name()}</p>
      <p><strong>Date:</strong> {shift.start_date.strftime('%B %d, %Y')}</p>
      <p><strong>Start time:</strong> {shift.start_time.strftime('%I:%M %p')}</p>
      <p><strong>Duration:</strong> {shift.duration_hours} hrs</p>
      <p><strong>Rate:</strong> ${shift.hourly_rate}/hr</p>
      <p><strong>Amount charged:</strong> <strong>${payment.amount} CAD</strong></p>
      <p><strong>Location:</strong> {shift.city or 'Ontario'}</p>
    </div>
    <p>The caregiver has been notified and will arrive as scheduled.
       For any changes or concerns, contact us at
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    <a class="btn" href="{SITE_URL}/employer/shifts/">View My Shifts</a>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Payment confirmed — Shift #{shift.pk} booked',
        to_email=employer.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 5. Shift payment — caregiver notification
# ──────────────────────────────────────────────────────────────

def send_shift_payment_caregiver_email(caregiver, shift) -> bool:
    content = f"""
    <h2>New Shift Confirmed — #{shift.pk}</h2>
    <p>Hi {caregiver.first_name or caregiver.username}, great news! An employer has paid and confirmed your upcoming shift.</p>
    <div class="info-box">
      <p><strong>Shift #:</strong> {shift.pk}</p>
      <p><strong>Employer:</strong> {shift.employer.get_full_name()}</p>
      <p><strong>Date:</strong> {shift.start_date.strftime('%B %d, %Y')}</p>
      <p><strong>Start time:</strong> {shift.start_time.strftime('%I:%M %p')}</p>
      <p><strong>Duration:</strong> {shift.duration_hours} hrs</p>
      <p><strong>Your rate:</strong> ${shift.hourly_rate}/hr</p>
      <p><strong>Your expected earnings:</strong>
         <strong>${round(float(shift.duration_hours or 0) * float(shift.hourly_rate) * 0.85, 2)} CAD</strong>
         (85% of total)</p>
      <p><strong>Location:</strong> {shift.city or 'Ontario'}</p>
    </div>
    <p>Please make sure to clock in when you arrive using the platform.
       If you have any questions, contact us at
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    <a class="btn" href="{SITE_URL}/caregiver/dashboard/">View My Dashboard</a>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Shift #{shift.pk} confirmed — you have a new booking',
        to_email=caregiver.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 6. Offline chat notification
# ──────────────────────────────────────────────────────────────

def send_offline_chat_notification(recipient, sender, message_body: str, conversation_id: int) -> bool:
    """Notify a user who is not online that they have received a new message."""
    preview = message_body[:120] + ('…' if len(message_body) > 120 else '')
    chat_url = f'{SITE_URL}/chatbot/messages/{conversation_id}/'

    content = f"""
    <h2>You have a new message</h2>
    <p>Hi {recipient.first_name or recipient.username},
       <strong>{sender.get_full_name() or sender.username}</strong>
       sent you a message on {SITE_NAME}:</p>
    <div class="info-box">
      <p><em>"{preview}"</em></p>
    </div>
    <p>Log in to reply:</p>
    <a class="btn" href="{chat_url}">Open Conversation</a>
    <p style="margin-top:20px; font-size:13px; color:#888;">
      You are receiving this because you were offline when the message was sent.
      To stop these notifications, simply stay logged in while chatting.
    </p>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] New message from {sender.get_full_name() or sender.username}',
        to_email=recipient.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 7. Employer account activation confirmation
#    (fired after the Stripe activation payment is confirmed)
# ──────────────────────────────────────────────────────────────

def send_activation_confirmation_email(employer, payment) -> bool:
    dashboard_url = f'{SITE_URL}/employer/dashboard/'

    content = f"""
    <h2>Your account is now active!</h2>
    <p>Hi {employer.first_name or employer.username}, congratulations — your
       {SITE_NAME} employer account has been activated.</p>
    <div class="info-box">
      <p><strong>Account:</strong> {employer.get_full_name()}</p>
      <p><strong>Email:</strong> {employer.email}</p>
      <p><strong>Activation fee paid:</strong> ${payment.amount} CAD</p>
      <p><strong>Payment reference:</strong> {payment.payment_reference}</p>
      <p><strong>Activated on:</strong>
         {timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')}</p>
    </div>
    <p>You can now:</p>
    <ul style="padding-left:20px;line-height:2;">
      <li>Post job offers and browse verified caregivers</li>
      <li>Negotiate rates directly via the in-platform chat</li>
      <li>Book and pay for caregiver shifts</li>
    </ul>
    <a class="btn" href="{dashboard_url}">Go to My Dashboard</a>
    <p style="margin-top:24px;">Questions? Contact us at
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Account activated — welcome aboard!',
        to_email=employer.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 7b. Caregiver account activation confirmation
#     (fired when the admin activates a caregiver, either
#      automatically once all required docs are approved, or
#      manually from the manage-caregivers panel)
# ──────────────────────────────────────────────────────────────

def send_caregiver_activation_email(user) -> bool:
    dashboard_url = f'{SITE_URL}/caregiver-acc/'
    profile_url   = f'{SITE_URL}/edit-profile/'

    content = f"""
    <h2>Congratulations — your caregiver account is now active!</h2>
    <p>Hi {user.first_name or user.username}, great news — your {SITE_NAME}
       caregiver profile has been <strong>verified and activated</strong>.</p>
    <p>You are now searchable by employers and can start receiving job
       opportunities and shift bookings.</p>
    <div class="info-box">
      <p><strong>Status:</strong> Active &amp; Verified</p>
      <p><strong>Activated on:</strong>
         {timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')}</p>
    </div>
    <p>To help employers find you, make sure your profile is complete and
       includes a <strong>profile photo</strong> — profiles with photos get
       the most contact requests.</p>
    <a class="btn" href="{dashboard_url}">Go to My Dashboard</a>
    <p style="margin-top:16px;">
      <a class="btn" href="{profile_url}" style="background:#142e21;">Complete My Profile</a>
    </p>
    <p style="margin-top:24px;">Questions? Contact us at
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Your caregiver account has been activated!',
        to_email=user.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 8. Support chat resolved  (fired when admin marks chat resolved)
# ──────────────────────────────────────────────────────────────

def send_support_resolved_email(user, chat) -> bool:
    content = f"""
    <h2>Your support request has been resolved</h2>
    <p>Hi {user.first_name or user.username}, we are happy to let you know that
       your support chat (#{chat.pk}) has been marked as resolved by our team.</p>
    <div class="info-box">
      <p><strong>Support Chat #:</strong> {chat.pk}</p>
      <p><strong>Opened on:</strong> {chat.created_at.strftime('%B %d, %Y')}</p>
      <p><strong>Resolved on:</strong>
         {timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')}</p>
    </div>
    <p>If your issue was not fully addressed or if you have further questions,
       please open a new support chat from your dashboard or contact us directly at
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    <a class="btn" href="{SITE_URL}/chatbot/support/">Open Support Chat</a>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Your support request has been resolved',
        to_email=user.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 9. Support chat offline notification
#    (fired when a support message arrives and the recipient is offline)
# ──────────────────────────────────────────────────────────────

def send_support_offline_notification(recipient, sender, message_body: str, chat_id: int, is_admin: bool = False) -> bool:
    """Notify offline user or admin of a new support message."""
    preview  = message_body[:120] + ('…' if len(message_body) > 120 else '')
    chat_url = (
        f'{SITE_URL}/chatbot/admin/support/{chat_id}/'
        if is_admin else
        f'{SITE_URL}/chatbot/support/{chat_id}/'
    )

    if is_admin:
        subject_line = f'[{SITE_NAME}] New support message from {sender.get_full_name() or sender.username}'
        heading      = 'New support message received'
        intro        = (
            f'<strong>{sender.get_full_name() or sender.username}</strong> '
            f'sent a new support message:'
        )
    else:
        subject_line = f'[{SITE_NAME}] Our team has replied to your support request'
        heading      = 'You have a reply from support'
        intro        = f'Our support team sent you a message:'

    content = f"""
    <h2>{heading}</h2>
    <p>Hi {recipient.first_name or recipient.username}, {intro}</p>
    <div class="info-box">
      <p><em>"{preview}"</em></p>
    </div>
    <a class="btn" href="{chat_url}">View Support Chat</a>
    <p style="margin-top:20px; font-size:13px; color:#888;">
      You received this because you were offline when the message was sent.
    </p>
    """
    return send_transactional_email(
        subject=subject_line,
        to_email=recipient.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 10. Caregiver payout notification
#     (fired when admin marks a ShiftLog as paid)
# ──────────────────────────────────────────────────────────────

def send_payout_notification_email(caregiver, log) -> bool:
    shift    = log.shift
    paid_str = timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')

    content = f"""
    <h2>Your payment has been sent!</h2>
    <p>Hi {caregiver.first_name or caregiver.username}, great news — the admin has
       processed your payout for Shift #{shift.pk}.</p>
    <div class="info-box">
      <p><strong>Shift #:</strong> {shift.pk}</p>
      <p><strong>Date worked:</strong> {shift.start_date.strftime('%B %d, %Y')}</p>
      <p><strong>Hours worked:</strong> {log.hours_worked} hrs</p>
      <p><strong>Amount sent:</strong> <strong style="color:#1a6b4a;">${log.amount_earned} CAD</strong></p>
      <p><strong>Payment processed on:</strong> {paid_str}</p>
    </div>
    <p>Please allow 1–3 business days for the funds to appear in your account,
       depending on your bank. If you have any questions, contact us at
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    <a class="btn" href="{SITE_URL}/caregiver/dashboard/">View My Dashboard</a>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Your payout of ${log.amount_earned} CAD has been sent',
        to_email=caregiver.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 11. Dispute submitted — notify admin
# ──────────────────────────────────────────────────────────────

def send_dispute_submitted_admin_email(dispute) -> bool:
    employer  = dispute.employer
    caregiver = dispute.caregiver
    shift     = dispute.shift
    admin_url = f'{SITE_URL}/admin-app/disputes/{dispute.pk}/'

    content = f"""
    <h2>New Complaint / Dispute Submitted — #{dispute.pk}</h2>
    <p>An employer has raised a dispute. Please review it promptly.</p>
    <div class="info-box">
      <p><strong>Dispute #:</strong> {dispute.pk}</p>
      <p><strong>Category:</strong> {dispute.get_category_display()}</p>
      <p><strong>Employer:</strong> {employer.get_full_name()} ({employer.email})</p>
      <p><strong>Caregiver:</strong> {caregiver.get_full_name()} ({caregiver.email})</p>
      {'<p><strong>Shift #:</strong> ' + str(shift.pk) + ' (' + shift.start_date.strftime('%B %d, %Y') + ')</p>' if shift else ''}
      <p><strong>Description:</strong><br />{dispute.description}</p>
      <p><strong>Submitted on:</strong>
         {timezone.localtime(dispute.created_at).strftime('%B %d, %Y at %I:%M %p')}</p>
    </div>
    <a class="btn" href="{admin_url}">Review Dispute</a>
    """
    return send_transactional_email(
        subject=f'[Admin] New dispute #{dispute.pk} — {dispute.get_category_display()} — action required',
        to_email=ADMIN_EMAIL,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 12. Dispute resolved — notify employer
# ──────────────────────────────────────────────────────────────

def send_dispute_resolved_employer_email(dispute) -> bool:
    employer     = dispute.employer
    resolved_str = (
        timezone.localtime(dispute.resolved_at).strftime('%B %d, %Y at %I:%M %p')
        if dispute.resolved_at else 'N/A'
    )
    disputes_url = f'{SITE_URL}/employer/disputes/'

    content = f"""
    <h2>Your Dispute Has Been Resolved — #{dispute.pk}</h2>
    <p>Hi {employer.first_name or employer.username}, our team has reviewed and
       updated the status of your dispute.</p>
    <div class="info-box">
      <p><strong>Dispute #:</strong> {dispute.pk}</p>
      <p><strong>Category:</strong> {dispute.get_category_display()}</p>
      <p><strong>Status:</strong> <strong>{dispute.get_status_display()}</strong></p>
      <p><strong>Resolved on:</strong> {resolved_str}</p>
      {('<p><strong>Admin note:</strong><br />' + dispute.admin_note + '</p>') if dispute.admin_note else ''}
    </div>
    <p>If you have further concerns or the issue has not been fully addressed,
       please contact us at <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    <a class="btn" href="{disputes_url}">View My Disputes</a>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Dispute #{dispute.pk} has been {dispute.get_status_display().lower()}',
        to_email=employer.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 13. Job posted — broadcast to all active caregivers
#     (fired when an employer saves a new JobPosting)
# ──────────────────────────────────────────────────────────────

def send_job_posted_caregivers_email(job) -> int:
    """
    Send a job-alert email to every active, verified caregiver.
    Returns the number of emails successfully sent.
    """
    from Account.models import CaregiverProfile  # local import to avoid circular deps

    employer      = job.employer
    jobs_url      = f'{SITE_URL}/caregiver/browse-jobs/'
    care_type_label = job.get_care_type_display() if hasattr(job, 'get_care_type_display') else (job.care_type or 'Not specified')

    content_template = """
    <h2>New job opportunity — {title}</h2>
    <p>Hi {{name}}, a new job has just been posted on {site} that may match your profile.</p>
    <div class="info-box">
      <p><strong>Job title:</strong> {title}</p>
      <p><strong>Care type:</strong> {care_type}</p>
      <p><strong>Location:</strong> {city}</p>
      <p><strong>Schedule:</strong> {schedule}</p>
      {rate_line}
      <p><strong>Posted by:</strong> {employer_name}</p>
    </div>
    <p>Log in to your caregiver dashboard to view full details and apply directly.</p>
    <a class="btn" href="{jobs_url}">View Job</a>
    <p style="margin-top:20px; font-size:13px; color:#888;">
      You received this alert because you are a verified caregiver on {site}.
    </p>
    """.format(
        title        = job.title,
        site         = SITE_NAME,
        care_type    = care_type_label,
        city         = getattr(job, 'city', '') or getattr(job, 'location', '') or 'Ontario',
        schedule     = getattr(job, 'schedule', '') or 'Flexible',
        rate_line    = (
            f'<p><strong>Rate:</strong> ${job.hourly_rate}/hr</p>'
            if getattr(job, 'hourly_rate', None) else ''
        ),
        employer_name = employer.get_full_name() or employer.username,
        jobs_url      = jobs_url,
    )

    # Fetch all active caregivers who have an email address
    active_profiles = CaregiverProfile.objects.filter(
        status=CaregiverProfile.STATUS_ACTIVE
    ).select_related('user').exclude(user__email='')

    sent_count = 0
    for profile in active_profiles:
        user = profile.user
        if not user.email:
            continue
        personalised = content_template.replace(
            '{name}',
            user.first_name or user.username,
        )
        ok = send_transactional_email(
            subject   = f'[{SITE_NAME}] New job: {job.title} — Apply now',
            to_email  = user.email,
            html_body = _wrap(personalised),
        )
        if ok:
            sent_count += 1

    logger.info('Job-post broadcast: sent=%d for job_pk=%s', sent_count, job.pk)
    return sent_count


# ──────────────────────────────────────────────────────────────
# 14. Document upload reminder  (every 2 days until all 5 uploaded)
# ──────────────────────────────────────────────────────────────

def send_document_reminder_email(user, uploaded_count: int, required_count: int) -> bool:
    docs_url    = f'{SITE_URL}/caregiver/documents/'
    remaining   = required_count - uploaded_count

    content = f"""
    <h2>Don't forget — upload your documents</h2>
    <p>Hi {user.first_name or user.username}, your GetMeCare Ontario caregiver account
       is almost ready, but you still have <strong>{remaining} required document(s)</strong>
       to upload before your profile can be verified.</p>
    <div class="info-box">
      <p><strong>Documents uploaded:</strong> {uploaded_count} of {required_count}</p>
      <p><strong>Still needed:</strong> {remaining} document(s)</p>
    </div>
    <p>Required documents:</p>
    <ul style="padding-left:20px;line-height:2.2;font-size:14px;">
      <li>PSW Certificate</li>
      <li>Vulnerable Sector Check</li>
      <li>Government-issued ID</li>
      <li>First Aid / CPR Certificate</li>
      <li>Resume / CV</li>
    </ul>
    <p>Once all documents are uploaded and approved by our team, your profile will be
       activated and you'll start receiving shift offers from employers.</p>
    <a class="btn" href="{docs_url}">Upload Documents Now</a>
    <p style="margin-top:20px; font-size:13px; color:#888;">
      You're receiving this reminder because your document submission is incomplete.
      Contact us at <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a> if you need help.
    </p>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Action required — {remaining} document(s) still needed',
        to_email=user.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 15. Profile completion reminder  (every 2 days until complete)
# ──────────────────────────────────────────────────────────────

def send_profile_reminder_email(user, missing_fields: list[str]) -> bool:
    profile_url = f'{SITE_URL}/edit-profile/'

    missing_html = ''.join(f'<li>{f}</li>' for f in missing_fields)

    content = f"""
    <h2>Complete your caregiver profile</h2>
    <p>Hi {user.first_name or user.username}, employers on {SITE_NAME} look at
       your profile before reaching out. A complete profile significantly increases
       your chances of getting booked for shifts.</p>
    <div class="info-box">
      <p><strong>Missing information:</strong></p>
      <ul style="padding-left:20px;line-height:2;margin-top:6px;">
        {missing_html}
      </ul>
    </div>
    <p>It only takes a few minutes to fill in the missing details.</p>
    <a class="btn" href="{profile_url}">Complete My Profile</a>
    <p style="margin-top:20px; font-size:13px; color:#888;">
      You're receiving this reminder because your caregiver profile is incomplete.
      Contact us at <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a> if you need help.
    </p>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Your profile is incomplete — employers are waiting',
        to_email=user.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 15b. Profile photo upload reminder  (every 24 h until photo added)
# ──────────────────────────────────────────────────────────────

def send_profile_photo_reminder_email(user) -> bool:
    profile_url = f'{SITE_URL}/edit-profile/'

    content = f"""
    <h2>Add your profile photo — it's your selling point</h2>
    <p>Hi {user.first_name or user.username}, on {SITE_NAME} employers look at a
       caregiver's profile photo <strong>before</strong> deciding who to reach out to.
       Right now your profile has no photo, which makes employers less likely to
       contact you for shifts.</p>
    <div class="info-box">
      <p><strong>Status:</strong> Profile photo missing</p>
      <p>A clear, friendly photo builds trust and makes you stand out to employers.</p>
    </div>
    <p>Uploading one takes less than a minute — you can add or change it any time
       from your edit profile page.</p>
    <a class="btn" href="{profile_url}">Upload My Photo Now</a>
    <p style="margin-top:20px; font-size:13px; color:#888;">
      You're receiving this reminder because your caregiver profile has no photo yet.
      Contact us at <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a> if you need help.
    </p>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Add your photo — employers reach out to profiles with photos',
        to_email=user.email,
        html_body=_wrap(content),
    )

# ──────────────────────────────────────────────────────────────
# 16. Employer activation reminder  (every 2 days while inactive)
# ──────────────────────────────────────────────────────────────

def send_employer_activation_reminder_email(employer) -> bool:
    activate_url  = f'{SITE_URL}/employer/activate/'
    activation_fee = '39.99'   # mirrors EmployerProfile.ACTIVATION_FEE

    content = f"""
    <h2>Your employer account is not yet activated</h2>
    <p>Hi {employer.first_name or employer.username}, you signed up on {SITE_NAME}
       but your account is still <strong>inactive</strong>.</p>
    <p>Without activating, you cannot:</p>
    <ul style="padding-left:20px;line-height:2.2;font-size:14px;">
      <li>Post job offers visible to verified caregivers</li>
      <li>Book a caregiver for a shift</li>
      <li>Send direct messages to caregivers</li>
    </ul>
    <div class="info-box">
      <p><strong>One-time activation fee:</strong>
         <strong style="color:#1a6b4a;">${activation_fee} CAD</strong></p>
      <p>This is a single payment — no monthly subscription. Once activated,
         your account remains active permanently.</p>
    </div>
    <a class="btn" href="{activate_url}">Activate My Account Now</a>
    <p style="margin-top:20px; font-size:13px; color:#888;">
      You're receiving this reminder because your account has not been activated yet.
      Questions? Contact us at <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.
    </p>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Activate your account to start hiring caregivers',
        to_email=employer.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 17. Document rejected — notify caregiver to re-upload
# ──────────────────────────────────────────────────────────────

def send_document_rejected_email(user, doc) -> bool:
    """
    Notify a caregiver that a specific document was rejected by the admin
    and ask them to re-upload it.
    """
    docs_url    = f'{SITE_URL}/caregiver/documents/'
    doc_label   = doc.get_doc_type_display()
    admin_note  = doc.note.strip() if doc.note else ''

    content = f"""
    <h2>Document rejected — action required</h2>
    <p>Hi {user.first_name or user.username}, our admin team has reviewed one of
       your uploaded documents and it could not be approved.</p>
    <div class="info-box">
      <p><strong>Document:</strong> {doc_label}</p>
      <p><strong>Status:</strong> <span style="color:#c62828;font-weight:700;">Rejected</span></p>
      {('<p><strong>Reason:</strong> ' + admin_note + '</p>') if admin_note else ''}
    </div>
    <p>Please re-upload a valid copy of your <strong>{doc_label}</strong> as soon as
       possible. Your profile cannot be fully verified until all required documents
       are approved.</p>
    <a class="btn" href="{docs_url}">Re-upload Document</a>
    <p style="margin-top:20px;">If you have questions about why your document was
       rejected or need guidance on what is accepted, please contact us at
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Your {doc_label} was rejected — please re-upload',
        to_email=user.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 18. Password changed successfully
#     (fired after a user successfully resets their password)
# ──────────────────────────────────────────────────────────────

def send_password_changed_email(user) -> bool:
    login_url = f'{SITE_URL}/login/'

    content = f"""
    <h2>Your password has been changed</h2>
    <p>Hi {user.first_name or user.username}, this is a confirmation that your
       {SITE_NAME} password was changed successfully.</p>
    <div class="info-box">
      <p><strong>Account:</strong> {user.get_full_name() or user.username}</p>
      <p><strong>Email:</strong> {user.email}</p>
      <p><strong>Changed on:</strong>
         {timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')}</p>
    </div>
    <p>If you made this change, no further action is needed.</p>
    <p>If you did <strong>not</strong> change your password, your account may have been
       compromised. Please contact us immediately at
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a> and reset your password again.</p>
    <a class="btn" href="{login_url}">Sign In</a>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Your password has been changed',
        to_email=user.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 17. Employer account suspended by admin
# ──────────────────────────────────────────────────────────────

def send_employer_suspended_email(employer, reason: str) -> bool:
    support_url = f'{SITE_URL}/chatbot/support/'
    changed_str = timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')

    content = f"""
    <h2 style="color:#c62828;">Your account has been suspended</h2>
    <p>Hi {employer.first_name or employer.username}, we are writing to inform you that
       your <strong>{SITE_NAME}</strong> employer account has been
       <strong>temporarily suspended</strong> by our admin team.</p>
    <div class="info-box" style="border-left-color:#c62828;background:#fdecea;">
      <p><strong>Account:</strong> {employer.get_full_name()}</p>
      <p><strong>Email:</strong> {employer.email}</p>
      <p><strong>Status:</strong> Suspended</p>
      <p><strong>Effective:</strong> {changed_str}</p>
      <p><strong>Reason:</strong><br />{reason or 'No reason provided.'}</p>
    </div>
    <p>While your account is suspended you will <strong>not</strong> be able to post
       jobs, book shifts, or browse caregivers. You can still access your
       <strong>support chat</strong> to contact our team.</p>
    <p>If you believe this was a mistake or would like to appeal, please reach out
       to us through the support chat or by emailing
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    <a class="btn" href="{support_url}" style="background:#c62828;">Contact Support</a>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Your account has been suspended',
        to_email=employer.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 18. Employer account deactivated by admin
# ──────────────────────────────────────────────────────────────

def send_employer_deactivated_email(employer, reason: str) -> bool:
    support_url = f'{SITE_URL}/chatbot/support/'
    changed_str = timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')

    content = f"""
    <h2 style="color:#7b1fa2;">Your account has been deactivated</h2>
    <p>Hi {employer.first_name or employer.username}, we are writing to inform you that
       your <strong>{SITE_NAME}</strong> employer account has been
       <strong>deactivated</strong> by our admin team.</p>
    <div class="info-box" style="border-left-color:#7b1fa2;background:#f3e8ff;">
      <p><strong>Account:</strong> {employer.get_full_name()}</p>
      <p><strong>Email:</strong> {employer.email}</p>
      <p><strong>Status:</strong> Deactivated</p>
      <p><strong>Effective:</strong> {changed_str}</p>
      <p><strong>Reason:</strong><br />{reason or 'No reason provided.'}</p>
    </div>
    <p>Your account has been deactivated and your listings have been removed from
       the platform. You can still access your <strong>support chat</strong>
       to contact our team.</p>
    <p>If you have questions or would like to appeal this decision, please contact
       us through the support chat or email
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    <a class="btn" href="{support_url}" style="background:#7b1fa2;">Contact Support</a>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Your account has been deactivated',
        to_email=employer.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 19. Employer account reactivated by admin
# ──────────────────────────────────────────────────────────────

def send_employer_reactivated_email(employer) -> bool:
    dashboard_url = f'{SITE_URL}/employer/dashboard/'
    changed_str   = timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')

    content = f"""
    <h2 style="color:#1a6b4a;">Your account has been reactivated</h2>
    <p>Hi {employer.first_name or employer.username}, great news — your
       <strong>{SITE_NAME}</strong> employer account has been
       <strong>reactivated</strong> by our admin team.</p>
    <div class="info-box">
      <p><strong>Account:</strong> {employer.get_full_name()}</p>
      <p><strong>Email:</strong> {employer.email}</p>
      <p><strong>Status:</strong> Active</p>
      <p><strong>Reactivated on:</strong> {changed_str}</p>
    </div>
    <p>You now have full access to the platform again. You can post jobs,
       browse caregivers, and manage your shifts as usual.</p>
    <a class="btn" href="{dashboard_url}">Go to My Dashboard</a>
    <p style="margin-top:24px;">Questions? Contact us at
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Your account has been reactivated',
        to_email=employer.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 20. Hourly rate missing reminder
#     (fired every 2 days while a caregiver has no hourly_rate set)
# ──────────────────────────────────────────────────────────────

def send_hourly_rate_reminder_email(user) -> bool:
    """
    Remind a caregiver to set their hourly rate.
    Sent separately from the general profile reminder so it stands out.
    """
    profile_url = f'{SITE_URL}/edit-profile/'

    content = f"""
    <h2>You haven't set your hourly rate yet</h2>
    <p>Hi {user.first_name or user.username}, your caregiver profile on
       <strong>{SITE_NAME}</strong> is missing one important detail —
       your <strong>hourly rate</strong>.</p>
    <div class="info-box" style="border-left-color:#c96000;background:#fffbf2;">
      <p><strong>Why this matters:</strong></p>
      <ul style="padding-left:20px;line-height:2;margin-top:6px;">
        <li>Employers search and filter caregivers by rate — without one, you won't appear in many results.</li>
        <li>Your account <strong>cannot be activated</strong> until your hourly rate is set.</li>
        <li>Families want to know the cost upfront before they reach out.</li>
      </ul>
    </div>
    <p>Setting your rate takes less than 30 seconds. Go to your profile and enter
       your preferred hourly rate in CAD under <strong>Profile &rarr; Hourly Rate</strong>.</p>
    <a class="btn" href="{profile_url}" style="background:#c96000;">Set My Hourly Rate Now</a>
    <p style="margin-top:20px; font-size:13px; color:#888;">
      You are receiving this reminder because your caregiver profile is missing
      an hourly rate. Questions? Contact us at
      <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.
    </p>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Action needed — set your hourly rate to get booked',
        to_email=user.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 21. Caregiver account suspended by admin
# ──────────────────────────────────────────────────────────────

def send_caregiver_suspended_email(caregiver, reason: str) -> bool:
    support_url = f'{SITE_URL}/chatbot/support/'
    changed_str = timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')

    content = f"""
    <h2 style="color:#c62828;">Your caregiver account has been suspended</h2>
    <p>Hi {caregiver.first_name or caregiver.username}, we are writing to inform you
       that your <strong>{SITE_NAME}</strong> caregiver account has been
       <strong>temporarily suspended</strong> by our admin team.</p>
    <div class="info-box" style="border-left-color:#c62828;background:#fdecea;">
      <p><strong>Account:</strong> {caregiver.get_full_name()}</p>
      <p><strong>Email:</strong> {caregiver.email}</p>
      <p><strong>Status:</strong> Suspended</p>
      <p><strong>Effective:</strong> {changed_str}</p>
      <p><strong>Reason:</strong><br />{reason or 'No reason provided.'}</p>
    </div>
    <p>While your account is suspended you will not be able to appear in search
       results or receive new bookings. You can still access your
       <strong>support chat</strong> to contact our team.</p>
    <p>If you believe this is a mistake or would like to appeal, please reach out
       through the support chat or email
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    <a class="btn" href="{support_url}" style="background:#c62828;">Contact Support</a>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Your caregiver account has been suspended',
        to_email=caregiver.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 22. Caregiver account deactivated by admin
# ──────────────────────────────────────────────────────────────

def send_caregiver_deactivated_email(caregiver, reason: str) -> bool:
    support_url = f'{SITE_URL}/chatbot/support/'
    changed_str = timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')

    content = f"""
    <h2 style="color:#7b1fa2;">Your caregiver account has been deactivated</h2>
    <p>Hi {caregiver.first_name or caregiver.username}, we are writing to inform you
       that your <strong>{SITE_NAME}</strong> caregiver account has been
       <strong>deactivated</strong> by our admin team.</p>
    <div class="info-box" style="border-left-color:#7b1fa2;background:#f3e8ff;">
      <p><strong>Account:</strong> {caregiver.get_full_name()}</p>
      <p><strong>Email:</strong> {caregiver.email}</p>
      <p><strong>Status:</strong> Deactivated</p>
      <p><strong>Effective:</strong> {changed_str}</p>
      <p><strong>Reason:</strong><br />{reason or 'No reason provided.'}</p>
    </div>
    <p>Your profile has been removed from the platform. You can still access your
       <strong>support chat</strong> to contact our team.</p>
    <p>If you have questions or would like to appeal, contact us through the
       support chat or email
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    <a class="btn" href="{support_url}" style="background:#7b1fa2;">Contact Support</a>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Your caregiver account has been deactivated',
        to_email=caregiver.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 23. Caregiver account reactivated by admin
# ──────────────────────────────────────────────────────────────

def send_caregiver_reactivated_email(caregiver) -> bool:
    dashboard_url = f'{SITE_URL}/caregiver-acc/'
    changed_str   = timezone.localtime(timezone.now()).strftime('%B %d, %Y at %I:%M %p')

    content = f"""
    <h2 style="color:#1a6b4a;">Your caregiver account has been reactivated</h2>
    <p>Hi {caregiver.first_name or caregiver.username}, great news — your
       <strong>{SITE_NAME}</strong> caregiver account has been
       <strong>reactivated</strong> by our admin team.</p>
    <div class="info-box">
      <p><strong>Account:</strong> {caregiver.get_full_name()}</p>
      <p><strong>Email:</strong> {caregiver.email}</p>
      <p><strong>Status:</strong> Active</p>
      <p><strong>Reactivated on:</strong> {changed_str}</p>
    </div>
    <p>Your profile is now visible to employers again and you can receive
       new bookings as normal.</p>
    <a class="btn" href="{dashboard_url}">Go to My Dashboard</a>
    <p style="margin-top:24px;">Questions? Contact us at
       <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.</p>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Your caregiver account has been reactivated',
        to_email=caregiver.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# 24. First-job-post reminder  (daily until employer posts first job)
#     Stops automatically once ANY JobPosting exists for the employer.
# ──────────────────────────────────────────────────────────────

def send_first_job_post_reminder_email(employer, days_waiting: int | None = None) -> bool:
    """Remind an employer with zero job posts to create their first posting.

    Sent daily by the send_first_job_reminders management command until the
    employer creates their first JobPosting — then it stops on its own
    (the command skips employers that have any JobPosting row).
    """
    post_job_url = f'{SITE_URL}/employer/post-job/'
    waiting_line = (
        f'<p>You signed up <strong>{days_waiting} day{"s" if days_waiting != 1 else ""} ago</strong> '
        f'but haven\'t posted a job yet — verified caregivers in Ontario are waiting to hear from you.</p>'
        if days_waiting else
        '<p>You haven\'t posted a job yet — verified caregivers in Ontario are waiting to hear from you.</p>'
    )

    content = f"""
    <h2>Post your first job — it takes 60 seconds</h2>
    <p>Hi {employer.first_name or employer.username},</p>
    {waiting_line}
    <div class="info-box" style="border-left-color:#c96000;background:#fffbf2;">
      <p><strong>Why post today?</strong></p>
      <ul style="padding-left:20px;line-height:2;margin-top:6px;">
        <li>Your listing goes live instantly in front of verified caregivers</li>
        <li>Caregivers can reach out to you directly about your posting</li>
        <li>Posting is free once your account is activated — unlimited listings</li>
      </ul>
    </div>
    <p><strong>How it works (3 quick steps):</strong></p>
    <ol style="padding-left:20px;line-height:2;font-size:14px;">
      <li>Click the button below and add a title, city &amp; care type</li>
      <li>Set your hourly rate and weekly hours</li>
      <li>Hit <strong>Post Job</strong> — done, caregivers can find you</li>
    </ol>
    <a class="btn" href="{post_job_url}" style="background:#c96000;">Post My First Job Now</a>
    <p style="margin-top:20px; font-size:13px; color:#888;">
      You're receiving this reminder because you haven't created a job posting yet.
      It stops automatically once you post your first job.
      Questions? Contact us at <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.
    </p>
    """
    return send_transactional_email(
        subject=f'[{SITE_NAME}] Post your first job — caregivers are waiting',
        to_email=employer.email,
        html_body=_wrap(content),
    )


# ──────────────────────────────────────────────────────────────
# Operational & Matching Email Notifications (Gmail / Transactional)
# ──────────────────────────────────────────────────────────────

def send_admin_new_care_request_email(payload: dict) -> bool:
    """Send an immediate operational alert to Admin Gmail when a new care request is submitted."""
    admin_addr = getattr(settings, 'ADMIN_EMAIL', ADMIN_EMAIL)
    job_id = payload.get('job_posting_id', '')
    title = payload.get('title') or 'New care request'
    name = payload.get('name') or 'A family'
    email = payload.get('email', '')
    phone = payload.get('phone', 'Not provided')
    city = payload.get('city', 'Ontario')
    care_type = payload.get('care_type', 'General Care')
    rate = f"${payload['hourly_rate']}/hr" if payload.get('hourly_rate') else "Flexible"
    care_desc = payload.get('care_request', '')
    matching_url = f"{SITE_URL}/admin-panel/job-requests/{job_id}/matches/"

    content = f"""
    <h2>🆕 Action Required: New Care Request Received</h2>
    <p>A new care request has just been submitted and is waiting for caregiver matching.</p>
    <div class="info-box" style="border-left-color:#1a6b4a;background:#f0f9f4;">
      <p style="margin:6px 0;"><strong>Job Posting:</strong> #{job_id} — {title}</p>
      <p style="margin:6px 0;"><strong>Client / Family:</strong> {name}</p>
      <p style="margin:6px 0;"><strong>Email:</strong> <a href="mailto:{email}">{email}</a></p>
      <p style="margin:6px 0;"><strong>Phone:</strong> {phone}</p>
      <p style="margin:6px 0;"><strong>City:</strong> {city}</p>
      <p style="margin:6px 0;"><strong>Care Focus:</strong> {care_type}</p>
      <p style="margin:6px 0;"><strong>Target Rate:</strong> {rate}</p>
    </div>
    <div style="background:#ffffff;border:1px solid #dde2d8;padding:12px 16px;border-radius:6px;margin:16px 0;">
      <p style="font-size:12px;font-weight:700;color:#888;text-transform:uppercase;margin:0 0 6px;">Care Needs &amp; Instructions:</p>
      <p style="font-size:14px;color:#333;margin:0;line-height:1.5;">{care_desc}</p>
    </div>
    <a class="btn" href="{matching_url}" style="background:#1a6b4a;color:#ffffff;display:inline-block;padding:12px 24px;border-radius:6px;text-decoration:none;font-weight:700;">Open Candidate Matching Desk</a>
    <p style="margin-top:20px;font-size:12px;color:#888;">
      This operational alert was dispatched automatically by the GetMeCare Ontario matching engine.
    </p>
    """
    subject = f"🆕 [New Care Request] #{job_id} in {city} — {name}"
    return send_transactional_email(
        subject=subject,
        to_email=admin_addr,
        html_body=_wrap(content),
    )


def send_matched_candidates_to_employer_email(job, candidates: list, site_domain: str = None) -> bool:
    """Send curated top-matched caregiver profiles directly to the employer's inbox."""
    employer = job.employer
    domain = site_domain or SITE_URL.replace('https://', '').replace('http://', '')
    proto = 'https' if not domain.startswith('127.0.0.1') and not domain.startswith('localhost') else 'http'
    candidates_cards = ""

    for cand in candidates[:4]:
        user = cand.user
        cand_name = user.get_full_name() or user.username
        profile_url = f"{proto}://{domain}/caregiver/{cand.pk}/"
        care_types = ', '.join(cand.care_types_display) if hasattr(cand, 'care_types_display') and cand.care_types_display else (cand.care_type or 'Personal Support & Care')
        skills = ', '.join(cand.skills_list[:3]) if hasattr(cand, 'skills_list') and cand.skills_list else (cand.skills or 'Personal Care, Companionship')
        rate_str = f"${cand.hourly_rate} CAD/hr" if cand.hourly_rate else "Rate on request"
        city_str = cand.city or "Ontario"

        candidates_cards += f"""
        <div style="background:#ffffff;border:1px solid #d8e4dc;border-radius:8px;padding:16px;margin-bottom:14px;box-shadow:0 1px 4px rgba(0,0,0,0.04);">
          <table width="100%" cellpadding="0" cellspacing="0">
            <tr>
              <td style="vertical-align:top;">
                <div style="font-size:16px;font-weight:700;color:#1b3a2d;margin-bottom:4px;">
                  {cand_name} <span style="background:#e6f5ee;color:#1a6b4a;font-size:11px;padding:2px 8px;border-radius:12px;font-weight:700;margin-left:6px;">✓ VSC &amp; ID Verified</span>
                </div>
                <div style="font-size:13px;color:#555;margin-bottom:6px;">
                  📍 {city_str} &nbsp;|&nbsp; 💰 <strong>{rate_str}</strong> &nbsp;|&nbsp; 🕒 {cand.hours_available or 'Flexible'} hrs/wk
                </div>
                <div style="font-size:13px;color:#444;margin-bottom:8px;">
                  <strong>Care Focus:</strong> {care_types}<br/>
                  <strong>Key Skills:</strong> {skills}
                </div>
                <a href="{profile_url}" style="display:inline-block;background:#1a6b4a;color:#ffffff;padding:8px 16px;border-radius:4px;font-size:13px;font-weight:700;text-decoration:none;margin-top:4px;">
                  View Verified Profile &rarr;
                </a>
              </td>
            </tr>
          </table>
        </div>
        """

    content = f"""
    <h2>We've Hand-Picked Verified Caregivers for Your Request</h2>
    <p>Hi {employer.first_name or employer.username},</p>
    <p>Our clinical coordination desk reviewed your care request for <strong>"{job.title}"</strong> in <strong>{job.city or 'Ontario'}</strong>. Below are the top verified, background-checked Personal Support Workers matching your requirements:</p>
    
    <div style="margin:20px 0;">
      {candidates_cards}
    </div>

    <div class="info-box" style="border-left-color:#c96000;background:#fffbf2;">
      <p style="margin:4px 0;"><strong>Next Steps:</strong></p>
      <p style="margin:4px 0;font-size:13px;">1. Click the profiles above to review certifications, references, and availability.</p>
      <p style="margin:4px 0;font-size:13px;">2. Once you find the right fit, finalize your booking directly through your <a href="{proto}://{domain}/employer/dashboard/">Employer Dashboard</a>.</p>
    </div>

    <p style="margin-top:20px; font-size:13px; color:#888;">
      Need assistance or have specific clinical care guidelines? You can reply directly to this email or reach us at <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.
    </p>
    """

    subject = f"[{SITE_NAME}] Verified Caregiver Matches for Your Care Request — #{job.pk}"
    return send_transactional_email(
        subject=subject,
        to_email=employer.email,
        html_body=_wrap(content),
    )


def send_single_candidate_profile_to_employer_email(job, profile, site_domain: str = None) -> bool:
    """Send one recommended caregiver's verified profile overview to the employer via email."""
    return send_matched_candidates_to_employer_email(job, [profile], site_domain=site_domain)


def send_payment_link_to_employer_email(employer, job, caregiver, checkout_url: str) -> bool:
    """Send the $39 CAD verification/match paylink to the employer via email."""
    cand_name = caregiver.get_full_name() if caregiver else "your selected caregiver"
    job_title = job.title if job else "Care Service"

    content = f"""
    <h2>Confirm Your Caregiver Booking — GetMeCare Ontario</h2>
    <p>Hi {employer.first_name or employer.username},</p>
    <p>Great news! Your booking request with <strong>{cand_name}</strong> for <em>"{job_title}"</em> is ready to be finalized.</p>
    
    <div class="info-box" style="border-left-color:#1a6b4a;background:#f0f9f4;">
      <p style="margin:4px 0;"><strong>Booking Summary:</strong></p>
      <p style="margin:4px 0;">• Caregiver: <strong>{cand_name}</strong> (VSC &amp; ID Cleared)</p>
      <p style="margin:4px 0;">• Job / Request: <strong>#{job.pk if job else ''} — {job_title}</strong></p>
      <p style="margin:4px 0;">• Match Verification Fee: <strong>$39.00 CAD</strong> (One-time)</p>
    </div>

    <p>To finalize your match and unlock shift parameter programming, please complete the secure payment below:</p>

    <div style="text-align:center;margin:28px 0;">
      <a class="btn" href="{checkout_url}" style="background:#1a6b4a;color:#ffffff;padding:14px 32px;font-size:16px;border-radius:6px;text-decoration:none;font-weight:700;display:inline-block;">
        Complete Booking Payment ($39 CAD) &rarr;
      </a>
    </div>

    <p style="font-size:13px;color:#555;line-height:1.6;">
      <strong>What this covers:</strong> Direct caregiver booking lock, verified insurance &amp; criminal background check validation, dedicated care-coordinator support, and access to GPS-verified time-card tracking.
    </p>

    <p style="margin-top:24px;font-size:12px;color:#888;">
      If you did not initiate this booking or have questions, contact our support desk immediately at <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.
    </p>
    """

    subject = f"[{SITE_NAME}] Complete Your Caregiver Match ($39 CAD) — Job #{job.pk if job else ''}"
    return send_transactional_email(
        subject=subject,
        to_email=employer.email,
        html_body=_wrap(content),
    )


def send_admin_general_alert_email(subject: str, message: str, event: str = '', payload: dict = None) -> bool:
    """Send an operational notification directly to Admin's Gmail."""
    admin_addr = getattr(settings, 'ADMIN_EMAIL', ADMIN_EMAIL)
    formatted_msg = message.replace('\n', '<br/>')
    content = f"""
    <h2>System Notification — {event.replace('_', ' ').title() if event else 'Admin Alert'}</h2>
    <div class="info-box" style="border-left-color:#1a6b4a;background:#f0f9f4;font-family:monospace;font-size:13px;line-height:1.6;">
      {formatted_msg}
    </div>
    <p style="font-size:12px;color:#888;margin-top:16px;">
      Dispatched by GetMeCare Ontario Admin Alerts Gateway.
    </p>
    """
    return send_transactional_email(
        subject=f"[GetMeCare Alert] {subject}",
        to_email=admin_addr,
        html_body=_wrap(content),
        plain_body=message,
    )


def send_whatsapp_reminder_email(user, site_domain: str = None) -> bool:
    """Send an email reminder to an older user without a WhatsApp number encouraging them to link it."""
    domain = site_domain or SITE_URL.replace('https://', '').replace('http://', '')
    proto = 'https' if not domain.startswith('127.0.0.1') and not domain.startswith('localhost') else 'http'
    add_wa_url = f"{proto}://{domain}/account/add-whatsapp/"

    name = user.first_name or user.username
    is_caregiver = getattr(user, 'is_caregiver', False)

    if is_caregiver:
        role_benefit = """
        <li><strong>Instant Job Alerts:</strong> Receive notifications directly on WhatsApp when families in your area post urgent care shifts.</li>
        <li><strong>Faster Client Connection:</strong> Approved employers can message you directly on WhatsApp to coordinate schedules.</li>
        """
    else:
        role_benefit = """
        <li><strong>Real-Time Candidate Updates:</strong> Get notified instantly on WhatsApp when verified PSWs are matched to your care request.</li>
        <li><strong>Direct Coordination:</strong> Connect seamlessly with your assigned caregiver desk on WhatsApp.</li>
        """

    content = f"""
    <h2>Action Required: Connect Your WhatsApp Number</h2>
    <p>Hi {name},</p>
    <p>We've upgraded <strong>GetMeCare Ontario</strong> with real-time WhatsApp coordination to make caregiver matching and communications significantly faster.</p>

    <div class="info-box" style="border-left-color:#25d366;background:#f0faf3;">
      <p style="margin:4px 0;font-weight:700;color:#128c7e;">Why connect WhatsApp?</p>
      <ul style="padding-left:20px;line-height:1.7;margin:6px 0;font-size:13.5px;">
        {role_benefit}
        <li><strong>Free &amp; Verified:</strong> No spam, strictly operational care coordination and shift updates.</li>
      </ul>
    </div>

    <p>Because your account was created before WhatsApp integration was mandatory, your profile does not currently have a verified WhatsApp number on file.</p>

    <div style="text-align:center;margin:28px 0;">
      <a class="btn" href="{add_wa_url}" style="background:#25d366;color:#ffffff;padding:14px 32px;font-size:15px;border-radius:6px;text-decoration:none;font-weight:700;display:inline-block;">
        Add WhatsApp Number to My Account &rarr;
      </a>
    </div>

    <p style="font-size:12.5px;color:#777;line-height:1.5;">
      Takes less than 30 seconds. If you already have your WhatsApp connected or experience any issues, please contact our support desk at <a href="mailto:{ADMIN_EMAIL}">{ADMIN_EMAIL}</a>.
    </p>
    """

    subject = f"[{SITE_NAME}] Action Required: Connect your WhatsApp number to your account"
    return send_transactional_email(
        subject=subject,
        to_email=user.email,
        html_body=_wrap(content),
    )


def send_employer_converted_to_caregiver_email(user, site_domain: str = None) -> bool:
    """Notify a user that their account role has been converted to a Caregiver / PSW profile."""
    domain = site_domain or SITE_URL.replace('https://', '').replace('http://', '')
    proto = 'https' if not domain.startswith('127.0.0.1') and not domain.startswith('localhost') else 'http'
    login_url = f"{proto}://{domain}/account/login/"
    docs_url = f"{proto}://{domain}/caregiver/documents/"
    profile_url = f"{proto}://{domain}/caregiver/profile/"

    name = user.get_full_name() or user.username

    content = f"""
    <h2>Account Updated: You're Now Registered as a Caregiver</h2>
    <p>Hello {name},</p>
    <p>Your account on <strong>GetMeCare Ontario</strong> has been updated by administration from an Employer account to an independent <strong>Caregiver / Personal Support Worker (PSW)</strong> profile.</p>

    <div class="info-box" style="border-left-color:#00897b;background:#e0f2f1;padding:16px;margin:20px 0;border-radius:6px;">
      <p style="margin:0 0 10px;font-weight:700;color:#004d40;font-size:15px;">Required Next Steps to Activate Your Account:</p>
      <p style="margin:0 0 10px;font-size:13.5px;color:#263238;">
        Your caregiver profile is currently <strong>Pending Admin Review</strong>. Before your profile can be activated and made visible to Ontario families searching for care, you must complete the following onboarding steps:
      </p>
      <ol style="padding-left:22px;line-height:1.75;margin:0;font-size:13.5px;color:#263238;">
        <li><strong>Log In to Your Portal:</strong> Access your new Caregiver portal at <a href="{login_url}" style="color:#00695c;font-weight:600;">{login_url}</a> using your current login details.</li>
        <li><strong>Upload Required Verification Documents:</strong> Navigate to your Document Verification section and submit:
          <ul style="margin:4px 0;">
            <li>Police Vulnerable Sector Check (VSC)</li>
            <li>PSW Certificate, Nursing Diploma, or relevant healthcare credential</li>
            <li>Standard First Aid &amp; CPR Level C</li>
            <li>Government-issued Photo ID (Driver's License or Passport)</li>
          </ul>
        </li>
        <li><strong>Upload Your Profile Picture:</strong> Add a clear, professional photo headshot to build trust with families seeking care.</li>
        <li><strong>Update Your Profile Details:</strong> Set your hourly rates, available hours, and care specialities.</li>
      </ol>
    </div>

    <div style="text-align:center;margin:32px 0;">
      <a class="btn" href="{docs_url}" style="background:#00897b;color:#ffffff;padding:14px 34px;font-size:15px;border-radius:6px;text-decoration:none;font-weight:700;display:inline-block;box-shadow:0 4px 12px rgba(0,137,123,0.3);">
        Log In &amp; Upload Documents &rarr;
      </a>
    </div>

    <p style="font-size:13px;color:#666;line-height:1.5;">
      Once your compliance documents and profile photo are uploaded, our administration team will review and activate your verified profile within 24–48 hours. If you believe this role change was done in error or need assistance, please reply directly to this email or reach us at <a href="mailto:{ADMIN_EMAIL}" style="color:#00695c;">{ADMIN_EMAIL}</a>.
    </p>
    """

    subject = f"[{SITE_NAME}] Action Required: Your account has been converted to a Caregiver profile"
    return send_transactional_email(
        subject=subject,
        to_email=user.email,
        html_body=_wrap(content),
    )


def send_admin_broadcast_email(
    recipients: list[str],
    subject: str,
    message_body: str,
) -> tuple[int, int]:
    """Send an admin announcement email individually to each recipient over one SMTP connection.

    Returns ``(sent_count, failed_count)``.
    """
    from django.core.mail import get_connection
    from django.utils.html import escape

    clean_recipients = []
    seen = set()
    for email in recipients:
        addr = (email or '').strip()
        if addr and addr.lower() not in seen:
            seen.add(addr.lower())
            clean_recipients.append(addr)

    if not clean_recipients:
        return 0, 0

    paragraphs = [
        f'<p style="margin:0 0 14px;font-size:15px;line-height:1.65;color:#2c3e50;">{escape(p).replace(chr(10), "<br>")}</p>'
        for p in message_body.strip().split('\n\n')
        if p.strip()
    ]
    body_html = '\n'.join(paragraphs) or f'<p>{escape(message_body)}</p>'
    html_body = _wrap(
        f'<h2 style="margin-top:0;color:#1a6b4a;">{escape(subject)}</h2>'
        f'{body_html}'
        f'<hr style="border:none;border-top:1px solid #e5e9ec;margin:24px 0 14px;">'
        f'<p style="font-size:12.5px;color:#7f8c8d;margin:0;">'
        f'You are receiving this announcement as a registered member of {SITE_NAME}.'
        f'</p>'
    )
    plain_body = message_body.strip()

    sent_count = 0
    failed_count = 0

    connection = get_connection(fail_silently=False)
    try:
        connection.open()
        for addr in clean_recipients:
            try:
                msg = EmailMultiAlternatives(
                    subject=subject,
                    body=plain_body,
                    from_email=FROM_EMAIL,
                    to=[addr],
                    connection=connection,
                )
                msg.attach_alternative(html_body, 'text/html')
                msg.send(fail_silently=False)
                sent_count += 1
            except Exception:
                logger.exception('Broadcast email failed for %s', addr)
                failed_count += 1
    except Exception:
        logger.exception('Broadcast SMTP connection failed')
        failed_count = len(clean_recipients) - sent_count
    finally:
        try:
            connection.close()
        except Exception:
            pass

    logger.info(
        'Admin broadcast email finished — subject="%s" sent=%d failed=%d',
        subject, sent_count, failed_count,
    )
    return sent_count, failed_count

