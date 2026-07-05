from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter

from core.views import (
    AccountLinkView,
    ConversationMessagesView,
    ConversationViewSet,
    LinkedAccountsView,
    LoginView,
    MessageAttachmentsView,
    MessageDetailView,
    ModelViewSet,
    ProfileView,
    ProjectViewSet,
    RegisterView,
    AssistantViewSet,
    SubscriptionPlansView,
    SubscriptionPurchaseView,
    SubscriptionStatusView,
    SwitchAccountView,
)

router = DefaultRouter()
router.register(r'projects', ProjectViewSet, basename='project')
router.register(r'conversations', ConversationViewSet, basename='conversation')
router.register(r'assistants', AssistantViewSet, basename='assistant')
router.register(r'models', ModelViewSet, basename='ai-model')

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),

    path('api/auth/register/', RegisterView.as_view(), name='auth-register'),
    path('api/auth/login/', LoginView.as_view(), name='auth-login'),
    path('api/auth/profile/', ProfileView.as_view(), name='auth-profile'),
    path('api/auth/link-account/', AccountLinkView.as_view(), name='auth-link-account'),
    path('api/auth/linked-accounts/', LinkedAccountsView.as_view(), name='auth-linked-accounts'),
    path('api/auth/switch/', SwitchAccountView.as_view(), name='auth-switch-account'),

    path('api/subscription/status/', SubscriptionStatusView.as_view(), name='subscription-status'),
    path('api/subscription/plans/', SubscriptionPlansView.as_view(), name='subscription-plans'),
    path('api/subscription/purchase/', SubscriptionPurchaseView.as_view(), name='subscription-purchase'),

    path('api/conversations/<int:conversation_id>/messages/', ConversationMessagesView.as_view(), name='conversation-messages'),
    path('api/messages/<int:message_id>/', MessageDetailView.as_view(), name='message-detail'),
    path('api/messages/<int:message_id>/attachments/', MessageAttachmentsView.as_view(), name='message-attachments'),
    path('api/', include(router.urls)),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
