from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('appraisals/', views.list_appraisals, name='list'),
    path('appraisals/<int:id>/', views.detail, name='detail'),
    path('appraisals/add/', views.add_appraisal, name='add'),
    path('appraisals/<int:id>/close/', views.close_appraisal, name='close_appraisal'),
    path('appraisals/<int:id>/edit/', views.edit_appraisal, name='edit_appraisal'),
    path('appraisals/<int:id>/delete/', views.delete_appraisal, name='delete_appraisal'),
    path('appraisals/<int:id>/valuations/add/', views.add_valuation, name='add_valuation'),
    path('search/', views.search, name='search'),
    path('tags/', views.tag_list, name='tag_list'),
    path('tags/<int:id>/', views.tag_detail, name='tag_detail'),
    path('stats/', views.stats, name='stats'),
    path('lookup/', views.lookup, name='lookup'),
    path('api/appraisals/', views.api_appraisals, name='api_appraisals'),
    path('api/appraisals/<int:id>/', views.api_appraisal_detail, name='api_appraisal_detail'),
    path('api/appraisals/<int:id>/close/', views.api_close_appraisal, name='api_close_appraisal'),
    # Single-page Files section: three URLs, one shell, spa.js picks the view
    path('files/', views.files_app, name='spa_list'),
    path('files/new/', views.files_app, name='spa_create'),
    path('files/<int:id>/', views.files_app, name='spa_detail'),
]
