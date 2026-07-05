from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    class SubscriptionType(models.TextChoices):
        FREE = 'free', 'Free'
        PREMIUM = 'premium', 'Premium'

    subscription_type = models.CharField(
        max_length=20,
        choices=SubscriptionType.choices,
        default=SubscriptionType.FREE,
        db_index=True,
    )
    subscription_started_at = models.DateTimeField(null=True, blank=True)

    @property
    def is_premium(self) -> bool:
        return self.subscription_type == self.SubscriptionType.PREMIUM

    def upgrade_to_premium(self) -> None:
        self.subscription_type = self.SubscriptionType.PREMIUM
        self.subscription_started_at = timezone.now()
        self.save(update_fields=['subscription_type', 'subscription_started_at'])

    def downgrade_to_free(self) -> None:
        self.subscription_type = self.SubscriptionType.FREE
        self.subscription_started_at = None
        self.save(update_fields=['subscription_type', 'subscription_started_at'])


class Project(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='projects')
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['owner', '-created_at'])]

    def __str__(self) -> str:
        return self.title


class AIModel(models.Model):
    name = models.CharField(max_length=100, unique=True)
    provider = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)
    requires_premium = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['provider', 'name']

    def __str__(self) -> str:
        return f'{self.provider} / {self.name}'


class Assistant(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='assistants',
        null=True,
        blank=True,
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    system_prompt = models.TextField()
    is_public = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_public', '-created_at']
        indexes = [models.Index(fields=['owner', 'is_public'])]

    def clean(self) -> None:
        if self.is_public and self.owner is not None:
            raise ValidationError('Public assistants must not have an owner.')
        if not self.is_public and self.owner is None:
            raise ValidationError('Private assistants must have an owner.')

    def __str__(self) -> str:
        return self.title


class Conversation(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        ARCHIVED = 'archived', 'Archived'
        DELETED = 'deleted', 'Deleted'

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='conversations')
    project = models.ForeignKey(Project, on_delete=models.SET_NULL, related_name='conversations', null=True, blank=True)
    ai_model = models.ForeignKey(AIModel, on_delete=models.PROTECT, related_name='conversations')
    assistant = models.ForeignKey(Assistant, on_delete=models.SET_NULL, related_name='conversations', null=True, blank=True)
    title = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        indexes = [models.Index(fields=['owner', 'status', '-updated_at'])]

    def __str__(self) -> str:
        return self.title


class Message(models.Model):
    class Role(models.TextChoices):
        USER = 'user', 'User'
        SYSTEM = 'system', 'System'
        ASSISTANT = 'assistant', 'Assistant'

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=20, choices=Role.choices)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at']
        indexes = [models.Index(fields=['conversation', 'created_at'])]

    def __str__(self) -> str:
        return f'{self.role}: {self.content[:40]}'


class Attachment(models.Model):
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='attachments')
    file = models.FileField(upload_to='attachments/%Y/%m/%d/')
    file_format = models.CharField(max_length=100, blank=True)
    size = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['uploaded_at']

    def __str__(self) -> str:
        return self.file.name


class Plan(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    price = models.PositiveIntegerField(default=0, help_text='Price in the smallest local currency unit or a mock value.')
    duration_days = models.PositiveIntegerField(default=30)
    gives_premium = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['price', 'name']

    def __str__(self) -> str:
        return self.name


class Purchase(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='purchases')
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name='purchases')
    purchased_at = models.DateTimeField(auto_now_add=True)
    mock_transaction_id = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ['-purchased_at']

    def __str__(self) -> str:
        return f'{self.user_id} -> {self.plan.slug}'


class AccountLink(models.Model):
    from_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='outgoing_account_links')
    to_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='incoming_account_links')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('from_user', 'to_user')
        indexes = [models.Index(fields=['from_user', 'to_user'])]

    def clean(self) -> None:
        if self.from_user_id == self.to_user_id:
            raise ValidationError('A user cannot link an account to itself.')

    def __str__(self) -> str:
        return f'{self.from_user_id} -> {self.to_user_id}'
