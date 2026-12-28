from django.urls import path
from . import views

app_name = 'AdminApp'

urlpatterns = [
    path('admin-panel/',                                      views.dashboard,          name='dashboard'),
    path('admin-panel/users/',                                views.manage_users,       name='manage_users'),
    path('admin-panel/broadcast-email/',                      views.broadcast_email,    name='broadcast_email'),
    path('admin-panel/users/<int:user_id>/delete/',           views.delete_user,        name='delete_user'),
    path('admin-panel/users/send-whatsapp-reminders/',        views.send_whatsapp_reminders, name='send_whatsapp_reminders'),
    path('admin-panel/users/<int:user_id>/send-whatsapp-reminder/', views.send_single_whatsapp_reminder, name='send_single_whatsapp_reminder'),
    path('admin-panel/caregivers/',                           views.manage_caregivers,  name='manage_caregivers'),
    path('admin-panel/employers/',                            views.manage_employers,    name='manage_employers'),
    path('admin-panel/employers/<int:profile_id>/activate/',  views.activate_employer,   name='activate_employer'),
    path('admin-panel/employers/<int:profile_id>/convert-to-caregiver/', views.convert_employer_to_caregiver, name='convert_employer_to_caregiver'),
    path('admin-panel/employers/<int:profile_id>/suspend/',   views.suspend_employer,    name='suspend_employer'),
    path('admin-panel/employers/<int:profile_id>/delete/',    views.delete_employer,     name='delete_employer'),
    path('admin-panel/employers/<int:profile_id>/deactivate/', views.deactivate_employer, name='deactivate_employer'),
    path('admin-panel/employers/<int:profile_id>/reactivate/', views.reactivate_employer, name='reactivate_employer'),
    path('admin-panel/documents/',                            views.review_documents,   name='review_documents'),
    path('admin-panel/documents/<int:doc_id>/approve/',       views.approve_document,   name='approve_document'),
    path('admin-panel/documents/<int:doc_id>/reject/',        views.reject_document,    name='reject_document'),
    path('admin-panel/documents/<int:doc_id>/revoke/',        views.revoke_document,    name='revoke_document'),
    path('admin-panel/documents/<int:doc_id>/view/',          views.serve_document,     name='serve_document'),
    path('admin-panel/caregivers/<int:profile_id>/activate/',    views.activate_caregiver,    name='activate_caregiver'),
    path('admin-panel/caregivers/<int:profile_id>/suspend/',     views.suspend_caregiver,     name='suspend_caregiver'),
    path('admin-panel/caregivers/<int:profile_id>/delete/',      views.delete_caregiver,      name='delete_caregiver'),
    path('admin-panel/caregivers/<int:profile_id>/deactivate/',  views.deactivate_caregiver,  name='deactivate_caregiver'),
    path('admin-panel/caregivers/<int:profile_id>/reactivate/',  views.reactivate_caregiver,  name='reactivate_caregiver'),
    path('admin-panel/shifts/',                               views.manage_shifts,      name='manage_shifts'),
    path('admin-panel/shifts/program/',                       views.program_shift,       name='program_shift'),
    # Operational Workflow: Job Requests & Candidate Matching
    path('admin-panel/job-requests/',                         views.job_requests,        name='job_requests'),
    path('admin-panel/job-requests/<int:job_id>/delete/',     views.delete_job_request,  name='delete_job_request'),
    path('admin-panel/job-requests/<int:job_id>/matches/',    views.job_request_matches, name='job_request_matches'),
    path('admin-panel/job-requests/<int:job_id>/payment-link/', views.admin_create_39_payment_link, name='admin_create_39_payment_link'),
    path('admin-panel/job-requests/<int:job_id>/email-candidates/', views.admin_email_candidates, name='admin_email_candidates'),
    path('admin-panel/job-requests/<int:job_id>/email-paylink/', views.admin_email_paylink, name='admin_email_paylink'),
    # Payout queue
    path('admin-panel/payouts/',                              views.payout_queue,       name='payout_queue'),
    path('admin-panel/payouts/<int:log_pk>/mark-paid/',       views.mark_paid,          name='mark_paid'),
    # Employer payments
    path('admin-panel/employer-payments/',                    views.employer_payments,  name='employer_payments'),
    # Disputes
    path('admin-panel/disputes/',                             views.dispute_list,       name='dispute_list'),
    path('admin-panel/disputes/<int:dispute_pk>/',            views.dispute_detail,     name='dispute_detail'),
    # FAQs
    path('admin-panel/faqs/',                                 views.faq_list,       name='faq_list'),
    path('admin-panel/faqs/add/',                             views.faq_edit,       name='faq_add'),
    path('admin-panel/faqs/<int:faq_id>/edit/',               views.faq_edit,       name='faq_edit'),
    path('admin-panel/faqs/<int:faq_id>/delete/',              views.faq_delete,     name='faq_delete'),
    path('faqs/api/',                                         views.public_faqs,    name='public_faqs'),
    # Services
    path('admin-panel/services/',                             views.service_list,   name='service_list'),
    path('admin-panel/services/add/',                         views.service_edit,   name='service_add'),
    path('admin-panel/services/<int:service_id>/edit/',       views.service_edit,   name='service_edit'),
    path('admin-panel/services/<int:service_id>/delete/',     views.service_delete, name='service_delete'),
    path('services/api/',                                      views.public_services, name='public_services'),
    # Blogs
    path('admin-panel/blogs/',                                views.blog_list,      name='blog_list'),
    path('admin-panel/blogs/add/',                            views.blog_edit,      name='blog_add'),
    path('admin-panel/blogs/<int:post_id>/edit/',             views.blog_edit,      name='blog_edit'),
    path('admin-panel/blogs/<int:post_id>/delete/',           views.blog_delete,    name='blog_delete'),
    # Site settings
    path('admin-panel/toggle-activation-fee/', views.toggle_activation_fee, name='toggle_activation_fee'),
]
