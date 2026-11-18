from django.urls import path
from . import views

app_name = 'CareGiverAcc'

urlpatterns = [
    path('caregiver-acc/activate/',          views.activate_shift_access, name='activate_shift_access'),
    path('caregiver-acc/stripe/checkout/',   views.stripe_shift_access_checkout, name='stripe_shift_access_checkout'),
    path('caregiver-acc/stripe/callback/',   views.stripe_shift_access_callback, name='stripe_shift_access_callback'),
    path('caregiver-acc/',             views.dashboard,   name='dashboard'),
    path('caregiver-acc/schedule/',    views.my_schedule, name='my_schedule'),
    path('caregiver-acc/earnings/',    views.earnings,    name='earnings'),
    path('caregiver-acc/documents/',                    views.documents,          name='documents'),
    path('caregiver-acc/documents/<int:doc_id>/reupload/', views.reupload_document, name='reupload_document'),
    path('caregiver-acc/documents/<int:doc_id>/view/',    views.serve_document,     name='serve_document'),
    path('caregiver-acc/update-whatsapp/',       views.update_whatsapp,    name='update_whatsapp'),
    path('caregiver-acc/dismiss-activation-modal/',       views.dismiss_activation_modal, name='dismiss_activation_modal'),
]
