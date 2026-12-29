from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Sum, Q
from decimal import Decimal
from django.utils import timezone

from Account.models import CaregiverProfile, CaregiverDocument, Shift, ShiftLog, JobPosting
from GETMECARE.whatsapp import whatsapp_digits, whatsapp_link
from EmployerApp import stripe_payments


def caregiver_required(view_func):
    """Decorator: must be logged in AND have caregiver role."""
    @login_required(login_url='Account:login')
    def wrapper(request, *args, **kwargs):
        if not request.user.is_caregiver:
            messages.error(request, 'Access denied. Caregiver account required.')
            return redirect('Account:login')
        return view_func(request, *args, **kwargs)
    wrapper.__name__ = view_func.__name__
    return wrapper


def caregiver_moderation_check(view_func):
    """
    Decorator: redirect suspended/deactivated caregivers back to their
    dashboard for every view except the dashboard itself.
    Only support chat remains accessible (handled separately in Chatbot views).
    """
    @login_required(login_url='Account:login')
    def wrapper(request, *args, **kwargs):
        if request.user.is_caregiver:
            try:
                profile = request.user.caregiver_profile
            except CaregiverProfile.DoesNotExist:
                return view_func(request, *args, **kwargs)
            if profile.is_moderation_restricted:
                messages.warning(
                    request,
                    'Your account is currently restricted. '
                    'Please contact support if you have any questions.'
                )
                return redirect('CareGiverAcc:dashboard')
        return view_func(request, *args, **kwargs)
    wrapper.__name__ = view_func.__name__
    return wrapper


def caregiver_shift_access_required(view_func):
    """Keep unpaid caregivers out of shift-facing pages until Stripe confirms payment."""
    @caregiver_required
    def wrapper(request, *args, **kwargs):
        profile, _ = CaregiverProfile.objects.get_or_create(user=request.user)
        if not profile.has_shift_access:
            messages.info(request, 'Complete your $9.99 Shift Access payment to start receiving shifts.')
            return redirect('CareGiverAcc:activate_shift_access')
        return view_func(request, *args, **kwargs)
    wrapper.__name__ = view_func.__name__
    return wrapper


@caregiver_required
def activate_shift_access(request):
    """Present the one-time caregiver fee immediately after registration."""
    profile, _ = CaregiverProfile.objects.get_or_create(user=request.user)
    if profile.has_shift_access:
        return redirect('CareGiverAcc:dashboard')
    return render(request, 'CareGiverAcc/activate-shift-access.html', {
        'shift_access_fee': CaregiverProfile.SHIFT_ACCESS_FEE,
    })


def _complete_shift_access(caregiver, reference):
    """Idempotently record a verified caregiver access payment."""
    profile, _ = CaregiverProfile.objects.get_or_create(user=caregiver)
    if profile.has_shift_access:
        return
    profile.shift_access_paid_at = timezone.now()
    profile.shift_access_payment_reference = reference
    profile.save(update_fields=['shift_access_paid_at', 'shift_access_payment_reference'])


@caregiver_required
def stripe_shift_access_checkout(request):
    if request.method != 'POST':
        return redirect('CareGiverAcc:activate_shift_access')
    profile, _ = CaregiverProfile.objects.get_or_create(user=request.user)
    if profile.has_shift_access:
        return redirect('CareGiverAcc:dashboard')
    reference = stripe_payments.generate_reference('CG-ACCESS')
    try:
        session = stripe_payments.create_checkout_session(
            amount=CaregiverProfile.SHIFT_ACCESS_FEE,
            customer_name=request.user.get_full_name() or request.user.get_username(),
            customer_email=request.user.email,
            reference=reference,
            success_url=request.build_absolute_uri(reverse('CareGiverAcc:stripe_shift_access_callback')) + '?session_id={CHECKOUT_SESSION_ID}',
            cancel_url=request.build_absolute_uri(reverse('CareGiverAcc:activate_shift_access')),
            metadata={'payment_type': 'caregiver_shift_access', 'user_id': str(request.user.pk)},
            description='GetMeCare — one-time Shift Access fee',
        )
    except Exception:
        import logging
        logging.getLogger(__name__).exception('Stripe Shift Access checkout failed for user %s', request.user.pk)
        messages.error(request, 'We could not open the secure payment page. Please try again.')
        return redirect('CareGiverAcc:activate_shift_access')
    request.session['stripe_shift_access_ref'] = reference
    return redirect(session.url, status=303)


@caregiver_required
def stripe_shift_access_callback(request):
    session_id = request.GET.get('session_id', '')
    if not session_id:
        messages.error(request, 'Payment reference not found. Please try again.')
        return redirect('CareGiverAcc:activate_shift_access')
    try:
        result = stripe_payments.verify_payment(session_id)
    except Exception:
        import logging
        logging.getLogger(__name__).exception('Stripe Shift Access verification failed: %s', session_id)
        messages.error(request, 'We could not verify your payment. Please contact support.')
        return redirect('CareGiverAcc:activate_shift_access')
    if (
        result['status'] != 'success'
        or result['currency'] != 'CAD'
        or Decimal(str(result['amount'])) != Decimal(str(CaregiverProfile.SHIFT_ACCESS_FEE))
        or result['metadata'].get('payment_type') != 'caregiver_shift_access'
        or result['metadata'].get('user_id') != str(request.user.pk)
    ):
        messages.error(request, 'This payment could not be verified for your account.')
        return redirect('CareGiverAcc:activate_shift_access')
    _complete_shift_access(request.user, result['reference'] or session_id)
    request.session.pop('stripe_shift_access_ref', None)
    messages.success(request, 'Payment confirmed — your Shift Access is active. Complete your profile and documents so our team can approve you for shifts.')
    return redirect('CareGiverAcc:dashboard')


def _sidebar_context(user):
    """Return the context variables required by base_caregiver.html sidebar."""
    profile, _ = CaregiverProfile.objects.get_or_create(user=user)
    total_earned = (
        ShiftLog.objects.filter(shift__caregiver=user, payment_status=ShiftLog.PAY_PAID)
        .aggregate(t=Sum('amount_earned'))['t'] or Decimal('0.00')
    )
    completed_count = Shift.objects.filter(
        caregiver=user, status=Shift.STATUS_COMPLETED,
    ).count()
    doc_types = set(CaregiverDocument.objects.filter(user=user).values_list('doc_type', flat=True))

    is_verified = profile.status == CaregiverProfile.STATUS_ACTIVE
    has_bank    = bool(profile.bank_account_number and profile.bank_transit_number)

    checklist = [
        {'label': 'Identity verified',        'done': 'government_id'           in doc_types},
        {'label': 'PSW certificate uploaded', 'done': 'psw_certificate'         in doc_types},
        {'label': 'Vulnerable sector check',  'done': 'vulnerable_sector_check' in doc_types},
        {'label': 'Compliance interview',     'done': is_verified},
        {'label': 'Direct deposit details',   'done': has_bank},
    ]

    # Once admin has verified the caregiver, onboarding is complete regardless
    if is_verified:
        onboarding_pct = 100
    else:
        onboarding_pct = int(sum(1 for c in checklist if c['done']) / len(checklist) * 100)
    
    # Count upcoming shifts for badge
    today = timezone.now().date()
    upcoming_shifts_count = Shift.objects.filter(
        caregiver=user,
        status=Shift.STATUS_SCHEDULED,
        start_date__gte=today,
    ).count()
    
    return {
        'profile':         profile,
        'total_earned':    f"{total_earned:.2f}",
        'completed_count': completed_count,
        'onboarding_pct':  onboarding_pct,
        'checklist':       checklist,
        'upcoming_shifts_count': upcoming_shifts_count,
        # moderation
        'account_status':        profile.account_status,
        'account_status_reason': profile.status_reason,
        'is_moderation_restricted': profile.is_moderation_restricted,
    }


@caregiver_shift_access_required
def dashboard(request):
    import json
    from datetime import timedelta, datetime as dt

    user  = request.user
    today = timezone.now().date()
    now   = timezone.now()

    ctx = _sidebar_context(user)
    profile = ctx['profile']

    q = request.GET.get('q', '').strip()

    upcoming_qs = Shift.objects.filter(
        caregiver=user,
        status=Shift.STATUS_SCHEDULED,
        start_date__gte=today,
    ).select_related('employer')

    latest_jobs_qs = JobPosting.objects.filter(status=JobPosting.STATUS_OPEN)

    if q:
        upcoming_qs = upcoming_qs.filter(
            Q(employer__first_name__icontains=q) |
            Q(employer__last_name__icontains=q) |
            Q(city__icontains=q)
        )
        latest_jobs_qs = latest_jobs_qs.filter(
            Q(title__icontains=q) |
            Q(city__icontains=q)
        )

    search_upcoming_count = upcoming_qs.count()
    search_jobs_count = latest_jobs_qs.count()

    upcoming = upcoming_qs.order_by('start_date', 'start_time')[:5]

    # All schedulable shifts for the clock-in picker (no cap)
    clockable_shifts = Shift.objects.filter(
        caregiver=user,
        status=Shift.STATUS_SCHEDULED,
    ).order_by('start_date', 'start_time')

    history = ShiftLog.objects.filter(
        shift__caregiver=user,
        shift__status=Shift.STATUS_COMPLETED,
    ).select_related('shift', 'shift__employer').order_by('-shift__start_date')[:10]

    earned_this_month = (
        ShiftLog.objects.filter(
            shift__caregiver=user,
            payment_status=ShiftLog.PAY_PAID,
            clock_out_time__year=now.year,
            clock_out_time__month=now.month,
        ).aggregate(t=Sum('amount_earned'))['t'] or Decimal('0.00')
    )

    # ── Weekly earnings chart data ──────────────────────────────
    monday = today - timedelta(days=today.weekday())
    week_days = [monday + timedelta(days=i) for i in range(7)]
    day_labels = [d.strftime('%a').upper() for d in week_days]

    week_logs = ShiftLog.objects.filter(
        shift__caregiver=user,
        clock_out_time__date__gte=monday,
        clock_out_time__date__lte=monday + timedelta(days=6),
    ).select_related('shift')

    day_totals = {d: Decimal('0.00') for d in week_days}
    for log in week_logs:
        if log.clock_out_time and log.amount_earned:
            d = log.clock_out_time.date()
            if d in day_totals:
                day_totals[d] += log.amount_earned

    weekly_data   = [float(day_totals[d]) for d in week_days]
    weekly_total  = sum(weekly_data)
    weekly_labels = day_labels

    prev_monday = monday - timedelta(days=7)
    prev_logs = ShiftLog.objects.filter(
        shift__caregiver=user,
        clock_out_time__date__gte=prev_monday,
        clock_out_time__date__lte=prev_monday + timedelta(days=6),
    ).select_related('shift')
    prev_total = float(
        prev_logs.aggregate(t=Sum('amount_earned'))['t'] or Decimal('0.00')
    )
    if prev_total > 0:
        week_change_pct = round((weekly_total - prev_total) / prev_total * 100, 1)
    else:
        week_change_pct = None

    hour = now.hour
    greeting = 'Good morning' if hour < 12 else ('Good afternoon' if hour < 17 else 'Good evening')

    # ── Shift tracker state ──────────────────────────────────────
    # Priority 1: active (clocked in)
    active_log = ShiftLog.objects.filter(
        shift__caregiver=user,
        shift__status=Shift.STATUS_IN_PROGRESS,
        clock_in_time__isnull=False,
        clock_out_time__isnull=True,
    ).select_related('shift').first()

    # Priority 2: just completed (most recent completed today)
    recently_completed = ShiftLog.objects.filter(
        shift__caregiver=user,
        shift__status=Shift.STATUS_COMPLETED,
        clock_out_time__date=today,
    ).order_by('-clock_out_time').first()

    # Priority 3: next scheduled shift
    next_shift = Shift.objects.filter(
        caregiver=user,
        status=Shift.STATUS_SCHEDULED,
        start_date__gte=today,
    ).order_by('start_date', 'start_time').first()

    tracker_state        = 'none'
    tracker_shift_pk     = 0
    tracker_start_iso    = ''
    tracker_clock_in_iso = ''
    tracker_duration_secs = 0

    if active_log:
        tracker_state        = 'active'
        tracker_shift_pk     = active_log.shift.pk
        tracker_clock_in_iso = active_log.clock_in_time.isoformat()
        # Duration in seconds so the JS countdown knows when to auto-clock-out
        dur = active_log.shift.duration_hours
        tracker_duration_secs = int(float(dur) * 3600) if dur else 0
    elif recently_completed and not active_log and not next_shift:
        tracker_state      = 'completed'
        tracker_shift_pk   = recently_completed.shift.pk
    elif next_shift:
        # Combine shift date + start_time to get naive datetime, then make aware
        naive_start = dt.combine(next_shift.start_date, next_shift.start_time)
        aware_start = timezone.make_aware(naive_start) if timezone.is_naive(naive_start) else naive_start
        tracker_shift_pk  = next_shift.pk
        tracker_start_iso = aware_start.isoformat()
        if now >= aware_start:
            tracker_state = 'ready'       # start time passed, not clocked in yet
        else:
            tracker_state = 'countdown'   # counting down to start

    ctx.update({
        'upcoming':          upcoming,
        'history':           history,
        'earned_this_month': f"{earned_this_month:,.2f}",
        'greeting':          greeting,
        'today':             today,
        'weekly_labels':     json.dumps(weekly_labels),
        'weekly_data':       json.dumps(weekly_data),
        'weekly_total':      f"{weekly_total:,.2f}",
        'week_change_pct':   week_change_pct,
        'latest_jobs':       latest_jobs_qs.order_by('-created_at')[:3],
        'search_q':          q,
        'search_upcoming_count': search_upcoming_count,
        'search_jobs_count': search_jobs_count,
        # Tracker
        'tracker_state':          tracker_state,
        'tracker_shift_pk':       tracker_shift_pk,
        'tracker_start_iso':      tracker_start_iso,
        'tracker_clock_in_iso':   tracker_clock_in_iso,
        'tracker_duration_secs':  tracker_duration_secs if tracker_state == 'active' else 0,
        # Clock-in picker
        'clockable_shifts':       clockable_shifts,
        'clockable_count':        clockable_shifts.count(),
        # Profile-photo reminder — shows a popup on the dashboard until the
        # caregiver uploads a photo (their selling point to employers).
        'show_profile_photo_reminder': not bool(profile.profile_image),
    })
    return render(request, 'CareGiverAcc/dashboard.html', ctx)


@caregiver_shift_access_required
@caregiver_moderation_check
def my_schedule(request):
    from django.core.paginator import Paginator
    from datetime import datetime as dt

    user  = request.user
    today = timezone.now().date()
    now   = timezone.now()

    upcoming = Shift.objects.filter(
        caregiver=user,
        status__in=[Shift.STATUS_SCHEDULED, Shift.STATUS_IN_PROGRESS],
        start_date__gte=today,
    ).order_by('start_date', 'start_time')

    # Shift history — paginated at 10
    history_qs = ShiftLog.objects.filter(
        shift__caregiver=user,
        shift__status=Shift.STATUS_COMPLETED,
    ).select_related('shift', 'shift__employer').order_by('-shift__start_date')

    paginator    = Paginator(history_qs, 10)
    page_number  = request.GET.get('page', 1)
    history_page = paginator.get_page(page_number)

    # ── Same tracker state logic as dashboard ────────────────────
    active_log = ShiftLog.objects.filter(
        shift__caregiver=user,
        shift__status=Shift.STATUS_IN_PROGRESS,
        clock_in_time__isnull=False,
        clock_out_time__isnull=True,
    ).select_related('shift').first()

    recently_completed = ShiftLog.objects.filter(
        shift__caregiver=user,
        shift__status=Shift.STATUS_COMPLETED,
        clock_out_time__date=today,
    ).order_by('-clock_out_time').first()

    next_shift = Shift.objects.filter(
        caregiver=user,
        status=Shift.STATUS_SCHEDULED,
        start_date__gte=today,
    ).order_by('start_date', 'start_time').first()

    # All schedulable shifts for the clock-in picker
    clockable_shifts = Shift.objects.filter(
        caregiver=user,
        status=Shift.STATUS_SCHEDULED,
    ).order_by('start_date', 'start_time')

    tracker_state         = 'none'
    tracker_shift_pk      = 0
    tracker_start_iso     = ''
    tracker_clock_in_iso  = ''
    tracker_duration_secs = 0

    if active_log:
        tracker_state        = 'active'
        tracker_shift_pk     = active_log.shift.pk
        tracker_clock_in_iso = active_log.clock_in_time.isoformat()
        dur = active_log.shift.duration_hours
        tracker_duration_secs = int(float(dur) * 3600) if dur else 0
    elif recently_completed and not active_log and not next_shift:
        tracker_state    = 'completed'
        tracker_shift_pk = recently_completed.shift.pk
    elif next_shift:
        naive_start = dt.combine(next_shift.start_date, next_shift.start_time)
        aware_start = timezone.make_aware(naive_start) if timezone.is_naive(naive_start) else naive_start
        tracker_shift_pk  = next_shift.pk
        tracker_start_iso = aware_start.isoformat()
        tracker_state     = 'ready' if now >= aware_start else 'countdown'

    ctx = _sidebar_context(user)
    ctx.update({
        'shifts':               upcoming,
        'shift_history':        history_page,        # Page object
        'today':                today,
        # Tracker
        'tracker_state':          tracker_state,
        'tracker_shift_pk':       tracker_shift_pk,
        'tracker_start_iso':      tracker_start_iso,
        'tracker_clock_in_iso':   tracker_clock_in_iso,
        'tracker_duration_secs':  tracker_duration_secs,
        # Clock-in picker
        'clockable_shifts':       clockable_shifts,
        'clockable_count':        clockable_shifts.count(),
    })
    return render(request, 'CareGiverAcc/my-schedule.html', ctx)


@caregiver_shift_access_required
@caregiver_moderation_check
def earnings(request):
    logs = ShiftLog.objects.filter(
        shift__caregiver=request.user,
        clock_out_time__isnull=False,
    ).select_related('shift').order_by('-clock_out_time')

    total = logs.aggregate(t=Sum('amount_earned'))['t'] or Decimal('0.00')
    paid  = logs.filter(payment_status=ShiftLog.PAY_PAID).aggregate(t=Sum('amount_earned'))['t'] or Decimal('0.00')

    ctx = _sidebar_context(request.user)
    ctx.update({
        'logs':    logs,
        'total':   f"{total:.2f}",
        'paid':    f"{paid:.2f}",
        'pending': f"{(total - paid):.2f}",
    })
    return render(request, 'CareGiverAcc/earnings.html', ctx)


@caregiver_required
@caregiver_moderation_check
def documents(request):
    from Account.forms import DocumentUploadForm, ProfileImageForm, REQUIRED_DOC_TYPES

    # Get or create the caregiver profile
    profile, _ = CaregiverProfile.objects.get_or_create(user=request.user)

    # Get all user documents in a single query, ordered by upload date
    user_docs = CaregiverDocument.objects.filter(
        user=request.user
    ).select_related('user').order_by('-uploaded_at')

    # Build per-type status map for the required checklist
    latest_by_type = {}
    uploaded_types = set()
    for doc in user_docs:
        uploaded_types.add(doc.doc_type)
        if doc.doc_type not in latest_by_type:
            latest_by_type[doc.doc_type] = doc

    required_checklist = []
    for dt in REQUIRED_DOC_TYPES:
        doc = latest_by_type.get(dt)
        required_checklist.append({
            'key':     dt,
            'label':   dict(CaregiverDocument.DOC_TYPE_CHOICES).get(dt, dt),
            'uploaded': doc is not None,
            'status':   doc.status if doc else None,
            'doc':      doc,
        })

    all_uploaded   = all(item['uploaded'] for item in required_checklist)
    all_approved   = all(
        item['doc'] and item['doc'].status == CaregiverDocument.STATUS_APPROVED
        for item in required_checklist
    )

    # Check if profile photo exists
    has_profile_photo = bool(profile.profile_image)

    # Handle profile photo upload
    if request.method == 'POST':
        action = request.POST.get('action', 'document')

        if action == 'photo':
            # Handle profile photo upload
            if 'profile_image' not in request.FILES:
                messages.error(request, 'No file received. Please select an image and try again.')
                return redirect('CareGiverAcc:documents')

            image_form = ProfileImageForm(request.POST, request.FILES, instance=profile)
            if image_form.is_valid():
                try:
                    image_form.save()
                    messages.success(request, 'Profile photo uploaded successfully. Employers will now see your photo!')
                except Exception as exc:
                    messages.error(request, f'Photo upload failed: {str(exc) or "Please try again."}')
            else:
                error_msg = '; '.join(
                    str(e) for errors in image_form.errors.values() for e in errors
                )
                messages.error(request, f'Invalid image: {error_msg}')
            return redirect('CareGiverAcc:documents')

        else:
            # Handle document upload
            is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
            form = DocumentUploadForm(request.POST, request.FILES, uploaded_types=uploaded_types)
            if form.is_valid():
                dt = form.cleaned_data['doc_type']
                if dt in uploaded_types and dt != CaregiverDocument.DOC_OTHER:
                    err_msg = (
                        f'You have already uploaded a {dict(CaregiverDocument.DOC_TYPE_CHOICES)[dt]}. '
                        'Wait for admin review before re-uploading.'
                    )
                    if is_ajax:
                        from django.http import JsonResponse
                        return JsonResponse({'ok': False, 'error': err_msg}, status=400)
                    messages.error(request, err_msg)
                else:
                    try:
                        doc = form.save(commit=False)
                        doc.user = request.user
                        doc.save()
                        ok_msg = f'{doc.get_doc_type_display()} uploaded successfully.'
                        if is_ajax:
                            from django.http import JsonResponse
                            messages.success(request, ok_msg)
                            return JsonResponse({'ok': True, 'message': ok_msg})
                        messages.success(request, ok_msg)
                    except Exception as exc:
                        err_msg = f'Upload failed while saving file: {str(exc) or "Please try again."}'
                        if is_ajax:
                            from django.http import JsonResponse
                            return JsonResponse({'ok': False, 'error': err_msg}, status=500)
                        messages.error(request, err_msg)
                return redirect('CareGiverAcc:documents')
            else:
                error_msg = '; '.join(
                    str(e) for errors in form.errors.values() for e in errors
                ) or 'Upload failed. Please check the file and try again.'
                if is_ajax:
                    from django.http import JsonResponse
                    return JsonResponse({'ok': False, 'error': error_msg}, status=400)
                messages.error(request, error_msg)
    else:
        form = DocumentUploadForm(uploaded_types=uploaded_types)

    # Count remaining required types still to be uploaded (excluding blank choice)
    remaining_required = [
        dt for dt in REQUIRED_DOC_TYPES if dt not in uploaded_types
    ]
    has_remaining_types = len(remaining_required) > 0

    ctx = _sidebar_context(request.user)
    ctx.update({
        'form':               form,
        'user_docs':          user_docs,
        'required_checklist': required_checklist,
        'all_uploaded':       all_uploaded,
        'all_approved':       all_approved,
        'uploaded_types':     uploaded_types,
        'has_remaining_types': has_remaining_types,
        'profile':            profile,
        'has_profile_photo':  has_profile_photo,
    })
    return render(request, 'CareGiverAcc/documents.html', ctx)


@caregiver_required
@caregiver_moderation_check
def reupload_document(request, doc_id):
    """Replace a rejected document with a new file and reset it to pending."""
    doc = get_object_or_404(CaregiverDocument, pk=doc_id, user=request.user)

    if doc.status != CaregiverDocument.STATUS_REJECTED:
        messages.error(request, 'Only rejected documents can be re-uploaded.')
        return redirect('CareGiverAcc:documents')

    if request.method == 'POST' and request.FILES.get('file'):
        import os
        from Account.forms import DocumentUploadForm
        uploaded = request.FILES['file']
        if uploaded.size > DocumentUploadForm.MAX_FILE_SIZE_BYTES:
            messages.error(request, 'File size must be 10 MB or less.')
            return redirect('CareGiverAcc:documents')
        ext = os.path.splitext(uploaded.name or '')[1].lower()
        if ext and ext not in DocumentUploadForm.ALLOWED_EXTENSIONS:
            messages.error(
                request,
                'Unsupported file type. Please upload PDF, JPG, PNG, WEBP, HEIC, or DOC/DOCX.',
            )
            return redirect('CareGiverAcc:documents')
        try:
            # Delete old file from storage
            if doc.file:
                doc.file.delete(save=False)
            doc.file = uploaded
            doc.status = CaregiverDocument.STATUS_PENDING
            doc.note = ''
            doc.reviewed_at = None
            doc.save()
            messages.success(
                request,
                f'{doc.get_doc_type_display()} re-uploaded successfully. It is now pending admin review.'
            )
        except Exception as exc:
            messages.error(request, f'Re-upload failed: {str(exc) or "Please try again."}')
    else:
        messages.error(request, 'No file was selected.')

    return redirect('CareGiverAcc:documents')


@caregiver_required
@caregiver_moderation_check
def serve_document(request, doc_id):
    """Serve the caregiver's own document inline in the browser."""
    import mimetypes, os
    from django.http import HttpResponse, Http404
    doc = get_object_or_404(CaregiverDocument, pk=doc_id, user=request.user)
    file_path = doc.file.path
    if not os.path.exists(file_path):
        raise Http404('File not found.')
    mime_type, _ = mimetypes.guess_type(file_path)
    if not mime_type:
        mime_type = 'application/octet-stream'
    with open(file_path, 'rb') as f:
        response = HttpResponse(f.read(), content_type=mime_type)
    response['Content-Disposition'] = f'inline; filename="{os.path.basename(file_path)}"'
    return response


@caregiver_required
def dismiss_activation_modal(request):
    """
    Permanently dismiss the activation reminder modal.

    Sets CaregiverProfile.activation_modal_dismissed = True in the DB
    so the modal never shows again, even after session expiry or on a
    different device.

    Accepts an optional ?next= query param so the Upload Documents and
    Edit Profile buttons can pass through here before redirecting onward.
    """
    try:
        from Account.models import CaregiverProfile
        profile, _ = CaregiverProfile.objects.get_or_create(user=request.user)
        if not profile.activation_modal_dismissed:
            profile.activation_modal_dismissed = True
            profile.save(update_fields=['activation_modal_dismissed'])
    except Exception:
        pass

    # Also clear the old session key for backwards compatibility
    request.session.pop('caregiver_activation_dismissed', None)

    next_url = request.GET.get('next', '')
    # Safety check — only allow relative URLs (prevent open redirect)
    if next_url and next_url.startswith('/') and not next_url.startswith('//'):
        return redirect(next_url)
    return redirect('CareGiverAcc:dashboard')


# ──────────────────────────────────────────────────────────────
# WhatsApp number management (caregiver-facing)
# ──────────────────────────────────────────────────────────────
def _normalise_whatsapp(raw):
    """
    Clean a user-entered phone number into a wa.me-friendly digit string.

    Uses the EXACT rule the ``wa_link`` template filter applies
    (``len(digits) < 7`` => invalid) so the saved value and the
    rendered WhatsApp link can never disagree.
    """
    return whatsapp_digits(raw)


@caregiver_required
def update_whatsapp(request):
    """
    Save the caregiver's WhatsApp-enabled phone number to ``user.phone``.

    Returns JSON ``{ok, wa_link}`` for the popup to re-render without a
    full page reload, and falls back to a normal POST redirect for
    non-JS submissions.
    """
    if request.method != 'POST':
        return redirect('CareGiverAcc:dashboard')

    raw = (request.POST.get('phone') or request.POST.get('whatsapp') or '').strip()
    from Account.phone_utils import normalize_phone
    try:
        phone = normalize_phone(raw)
    except ValueError as exc:
        error = str(exc)
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'ok': False, 'error': error}, status=400)
        messages.error(request, error)
        return redirect(request.META.get('HTTP_REFERER') or 'CareGiverAcc:dashboard')

    request.user.phone = phone
    request.user.save(update_fields=['phone'])

    wa_link = whatsapp_link(phone)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'ok': True, 'wa_link': wa_link, 'phone': phone})

    messages.success(request, 'Your WhatsApp number has been updated.')
    return redirect(request.META.get('HTTP_REFERER') or 'CareGiverAcc:dashboard')
