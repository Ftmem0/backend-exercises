from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from .models import AccountLink, AIModel, Assistant, Attachment, Conversation, Message, Plan, Project, Purchase
from .services import quota_snapshot, user_can_use_model

User = get_user_model()


class UserPublicSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'subscription_type']
        read_only_fields = fields


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    access = serializers.CharField(read_only=True)
    refresh = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'password', 'first_name', 'last_name', 'access', 'refresh']
        read_only_fields = ['id', 'access', 'refresh']

    def validate_email(self, value):
        if value and User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('A user with this email already exists.')
        return value

    def create(self, validated_data):
        password = validated_data.pop('password')
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        refresh = RefreshToken.for_user(user)
        user.access = str(refresh.access_token)
        user.refresh = str(refresh)
        return user

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['access'] = getattr(instance, 'access', '')
        data['refresh'] = getattr(instance, 'refresh', '')
        return data


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(help_text='Username or email')
    password = serializers.CharField(write_only=True)
    access = serializers.CharField(read_only=True)
    refresh = serializers.CharField(read_only=True)
    user = UserPublicSerializer(read_only=True)

    def validate(self, attrs):
        identifier = attrs.get('identifier')
        password = attrs.get('password')
        try:
            user = User.objects.get(Q(username__iexact=identifier) | Q(email__iexact=identifier))
        except User.DoesNotExist:
            raise serializers.ValidationError({'detail': 'Invalid credentials.'})
        if not user.check_password(password):
            raise serializers.ValidationError({'detail': 'Invalid credentials.'})
        if not user.is_active:
            raise serializers.ValidationError({'detail': 'This account is disabled.'})
        refresh = RefreshToken.for_user(user)
        return {
            'access': str(refresh.access_token),
            'refresh': str(refresh),
            'user': user,
        }


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'subscription_type', 'subscription_started_at']
        read_only_fields = ['id', 'subscription_type', 'subscription_started_at']

    def validate_email(self, value):
        user = self.instance
        if value and User.objects.exclude(pk=user.pk).filter(email__iexact=value).exists():
            raise serializers.ValidationError('A user with this email already exists.')
        return value


class ProjectSerializer(serializers.ModelSerializer):
    owner = UserPublicSerializer(read_only=True)

    class Meta:
        model = Project
        fields = ['id', 'owner', 'title', 'description', 'created_at']
        read_only_fields = ['id', 'owner', 'created_at']


class AIModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = AIModel
        fields = ['id', 'name', 'provider', 'is_active', 'requires_premium', 'created_at']
        read_only_fields = ['id', 'created_at']


class AssistantSerializer(serializers.ModelSerializer):
    owner = UserPublicSerializer(read_only=True)

    class Meta:
        model = Assistant
        fields = ['id', 'owner', 'title', 'description', 'system_prompt', 'is_public', 'created_at', 'updated_at']
        read_only_fields = ['id', 'owner', 'created_at', 'updated_at']

    def validate_is_public(self, value):
        request = self.context.get('request')
        if value and request and not request.user.is_staff:
            raise serializers.ValidationError('Only staff users can create or mark public assistants.')
        return value


class ConversationSerializer(serializers.ModelSerializer):
    owner = UserPublicSerializer(read_only=True)
    ai_model_name = serializers.CharField(source='ai_model.name', read_only=True)
    assistant_title = serializers.CharField(source='assistant.title', read_only=True)
    project_title = serializers.CharField(source='project.title', read_only=True)

    class Meta:
        model = Conversation
        fields = [
            'id', 'owner', 'project', 'project_title', 'ai_model', 'ai_model_name',
            'assistant', 'assistant_title', 'title', 'status', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'owner', 'created_at', 'updated_at']

    def validate(self, attrs):
        request = self.context['request']
        user = request.user

        project = attrs.get('project', getattr(self.instance, 'project', None))
        if project is not None and project.owner_id != user.id:
            raise serializers.ValidationError({'project': 'Project does not belong to the authenticated user.'})

        ai_model = attrs.get('ai_model', getattr(self.instance, 'ai_model', None))
        if ai_model is not None and not user_can_use_model(user, ai_model):
            raise serializers.ValidationError({'ai_model': 'This model is inactive or requires a premium subscription.'})

        assistant = attrs.get('assistant', getattr(self.instance, 'assistant', None))
        if assistant is not None:
            if not assistant.is_public and assistant.owner_id != user.id:
                raise serializers.ValidationError({'assistant': 'Assistant is not accessible for this user.'})

        return attrs


class AttachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Attachment
        fields = ['id', 'file', 'file_format', 'size', 'uploaded_at']
        read_only_fields = fields


class MessageSerializer(serializers.ModelSerializer):
    attachments = AttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = Message
        fields = ['id', 'conversation', 'role', 'content', 'created_at', 'updated_at', 'attachments']
        read_only_fields = ['id', 'conversation', 'role', 'created_at', 'updated_at', 'attachments']


class MessageUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ['id', 'content', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class PlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = Plan
        fields = ['id', 'name', 'slug', 'description', 'price', 'duration_days', 'gives_premium', 'is_active']
        read_only_fields = fields


class PurchaseSerializer(serializers.ModelSerializer):
    plan = PlanSerializer(read_only=True)

    class Meta:
        model = Purchase
        fields = ['id', 'plan', 'purchased_at', 'mock_transaction_id']
        read_only_fields = fields


class PurchaseRequestSerializer(serializers.Serializer):
    plan_id = serializers.IntegerField()


class SubscriptionStatusSerializer(serializers.Serializer):
    subscription_type = serializers.CharField()
    daily_limit = serializers.IntegerField(allow_null=True)
    messages_sent_today = serializers.IntegerField()
    remaining_messages_today = serializers.IntegerField(allow_null=True)

    @classmethod
    def from_user(cls, user):
        snapshot = quota_snapshot(user)
        return cls({
            'subscription_type': snapshot.subscription_type,
            'daily_limit': snapshot.daily_limit,
            'messages_sent_today': snapshot.messages_sent_today,
            'remaining_messages_today': snapshot.remaining_messages_today,
        })


class AccountLinkSerializer(serializers.Serializer):
    identifier = serializers.CharField(help_text='Username or email of the second account.')
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        request = self.context['request']
        identifier = attrs['identifier']
        try:
            target = User.objects.get(Q(username__iexact=identifier) | Q(email__iexact=identifier))
        except User.DoesNotExist:
            raise serializers.ValidationError({'identifier': 'Target account was not found.'})
        if target.pk == request.user.pk:
            raise serializers.ValidationError({'identifier': 'You cannot link the current account to itself.'})
        if not target.check_password(attrs['password']):
            raise serializers.ValidationError({'password': 'Password for the target account is incorrect.'})
        attrs['target_user'] = target
        return attrs

    def create(self, validated_data):
        user = self.context['request'].user
        target = validated_data['target_user']
        if AccountLink.objects.filter(Q(from_user=user, to_user=target) | Q(from_user=target, to_user=user)).exists():
            return AccountLink.objects.filter(Q(from_user=user, to_user=target) | Q(from_user=target, to_user=user)).first()
        return AccountLink.objects.create(from_user=user, to_user=target)


class SwitchAccountSerializer(serializers.Serializer):
    target_user_id = serializers.IntegerField()
    access = serializers.CharField(read_only=True)
    refresh = serializers.CharField(read_only=True)
    user = UserPublicSerializer(read_only=True)

    def validate(self, attrs):
        request = self.context['request']
        try:
            target = User.objects.get(pk=attrs['target_user_id'], is_active=True)
        except User.DoesNotExist:
            raise serializers.ValidationError({'target_user_id': 'Target account was not found.'})
        if target.pk == request.user.pk:
            raise serializers.ValidationError({'target_user_id': 'Use a different linked account.'})
        linked = AccountLink.objects.filter(
            Q(from_user=request.user, to_user=target) | Q(from_user=target, to_user=request.user)
        ).exists()
        if not linked:
            raise serializers.ValidationError({'target_user_id': 'This account is not linked to the current account.'})
        refresh = RefreshToken.for_user(target)
        return {
            'access': str(refresh.access_token),
            'refresh': str(refresh),
            'user': target,
        }
