from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AccountLink, AIModel, Assistant, Attachment, Conversation, Message, Plan, Project, Purchase, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ('Subscription', {'fields': ('subscription_type', 'subscription_started_at')}),
    )
    list_display = ('username', 'email', 'first_name', 'last_name', 'subscription_type', 'is_staff')
    list_filter = UserAdmin.list_filter + ('subscription_type',)


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'owner', 'created_at')
    search_fields = ('title', 'description', 'owner__username')
    list_filter = ('created_at',)


@admin.register(AIModel)
class AIModelAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'provider', 'is_active', 'requires_premium')
    list_filter = ('provider', 'is_active', 'requires_premium')
    search_fields = ('name', 'provider')


@admin.register(Assistant)
class AssistantAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'owner', 'is_public', 'created_at')
    list_filter = ('is_public', 'created_at')
    search_fields = ('title', 'description', 'system_prompt', 'owner__username')


class AttachmentInline(admin.TabularInline):
    model = Attachment
    extra = 0


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('id', 'conversation', 'role', 'created_at')
    list_filter = ('role', 'created_at')
    search_fields = ('content', 'conversation__title')
    inlines = [AttachmentInline]


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'owner', 'project', 'ai_model', 'assistant', 'status', 'updated_at')
    list_filter = ('status', 'ai_model', 'created_at')
    search_fields = ('title', 'owner__username', 'project__title')


@admin.register(Attachment)
class AttachmentAdmin(admin.ModelAdmin):
    list_display = ('id', 'message', 'file_format', 'size', 'uploaded_at')
    list_filter = ('file_format', 'uploaded_at')


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'slug', 'price', 'duration_days', 'gives_premium', 'is_active')
    list_filter = ('gives_premium', 'is_active')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'plan', 'purchased_at', 'mock_transaction_id')
    search_fields = ('user__username', 'plan__slug', 'mock_transaction_id')


@admin.register(AccountLink)
class AccountLinkAdmin(admin.ModelAdmin):
    list_display = ('id', 'from_user', 'to_user', 'created_at')
