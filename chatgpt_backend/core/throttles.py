from rest_framework.throttling import BaseThrottle

from .models import Message, User
from .services import FREE_DAILY_MESSAGE_LIMIT, messages_sent_today


class FreeUserDailyMessageThrottle(BaseThrottle):
    """DRF throttle enforcing the free-plan daily message quota."""

    def allow_request(self, request, view) -> bool:
        user = request.user
        if request.method != 'POST':
            return True
        if not user or not user.is_authenticated:
            return True
        if getattr(user, 'subscription_type', None) == User.SubscriptionType.PREMIUM:
            return True
        sent = messages_sent_today(user)
        self.remaining = max(0, FREE_DAILY_MESSAGE_LIMIT - sent)
        return sent < FREE_DAILY_MESSAGE_LIMIT

    def wait(self):
        return None
