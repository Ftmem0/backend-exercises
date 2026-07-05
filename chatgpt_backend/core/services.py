from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from uuid import uuid4

from django.db.models import Q
from django.utils import timezone

from .models import AccountLink, AIModel, Conversation, Message, Purchase, User

FREE_DAILY_MESSAGE_LIMIT = 50


@dataclass(frozen=True)
class QuotaSnapshot:
    subscription_type: str
    daily_limit: Optional[int]
    messages_sent_today: int
    remaining_messages_today: Optional[int]


def user_can_use_model(user: User, ai_model: AIModel) -> bool:
    if not ai_model.is_active:
        return False
    return user.is_premium or not ai_model.requires_premium


def messages_sent_today(user: User) -> int:
    today = timezone.localdate()
    return Message.objects.filter(
        conversation__owner=user,
        role=Message.Role.USER,
        created_at__date=today,
    ).count()


def quota_snapshot(user: User) -> QuotaSnapshot:
    sent = messages_sent_today(user)
    if user.is_premium:
        return QuotaSnapshot(
            subscription_type=user.subscription_type,
            daily_limit=None,
            messages_sent_today=sent,
            remaining_messages_today=None,
        )
    remaining = max(0, FREE_DAILY_MESSAGE_LIMIT - sent)
    return QuotaSnapshot(
        subscription_type=user.subscription_type,
        daily_limit=FREE_DAILY_MESSAGE_LIMIT,
        messages_sent_today=sent,
        remaining_messages_today=remaining,
    )


def generate_mock_response(conversation: Conversation, user_message: str) -> str:
    assistant_part = ''
    if conversation.assistant_id:
        assistant_part = f' using assistant "{conversation.assistant.title}"'
    prompt_hint = ''
    if conversation.assistant_id and conversation.assistant.system_prompt:
        prompt_hint = f' System instruction: {conversation.assistant.system_prompt[:80]}'
    return (
        f'[Mock response from {conversation.ai_model.name}{assistant_part}] '
        f'I received your message: "{user_message[:160]}".'
        f'{prompt_hint}'
    )


def are_accounts_linked(user: User, target: User) -> bool:
    return AccountLink.objects.filter(
        Q(from_user=user, to_user=target) | Q(from_user=target, to_user=user)
    ).exists()


def create_mock_purchase(user: User, plan) -> Purchase:
    purchase = Purchase.objects.create(
        user=user,
        plan=plan,
        mock_transaction_id=uuid4().hex,
    )
    if plan.gives_premium:
        user.upgrade_to_premium()
    else:
        user.downgrade_to_free()
    return purchase
