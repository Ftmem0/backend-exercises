from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import generics, mixins, parsers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AccountLink, AIModel, Assistant, Attachment, Conversation, Message, Plan, Project
from .permissions import IsAdminOrReadOnly
from .serializers import (
    AIModelSerializer,
    AccountLinkSerializer,
    AssistantSerializer,
    AttachmentSerializer,
    ConversationSerializer,
    LoginSerializer,
    MessageSerializer,
    MessageUpdateSerializer,
    PlanSerializer,
    ProfileSerializer,
    ProjectSerializer,
    PurchaseRequestSerializer,
    PurchaseSerializer,
    RegisterSerializer,
    SubscriptionStatusSerializer,
    SwitchAccountSerializer,
    UserPublicSerializer,
)
from .services import create_mock_purchase, generate_mock_response, quota_snapshot, user_can_use_model
from .throttles import FreeUserDailyMessageThrottle


@extend_schema(
    tags=['auth'],
    request=RegisterSerializer,
    responses={201: RegisterSerializer},
    examples=[
        OpenApiExample(
            'Register request',
            value={
                'username': 'fatemeh',
                'email': 'fatemeh@example.com',
                'password': 'StrongPass123',
                'first_name': 'fatemeh',
                'last_name': 'mll',
            },
            request_only=True,
        ),
        OpenApiExample(
            'Register response',
            value={
                'id': 1,
                'username': 'fatemeh',
                'email': 'fatemeh@example.com',
                'first_name': 'fatemeh',
                'last_name': 'mll',
                'access': 'jwt-access-token',
                'refresh': 'jwt-refresh-token',
            },
            response_only=True,
        ),
    ],
)
class RegisterView(generics.CreateAPIView):
    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer


@extend_schema(
    tags=['auth'],
    request=LoginSerializer,
    responses={200: LoginSerializer},
    examples=[
        OpenApiExample('Login request', value={'identifier': 'fatemeh', 'password': 'StrongPass123'}, request_only=True),
        OpenApiExample(
            'Login response',
            value={
                'access': 'jwt-access-token',
                'refresh': 'jwt-refresh-token',
                'user': {'id': 1, 'username': 'fatemeh', 'email': 'fatemeh@example.com', 'first_name': 'fatemeh', 'last_name': 'mll', 'subscription_type': 'free'},
            },
            response_only=True,
        ),
    ],
)
class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.data)


@extend_schema(tags=['auth'], request=ProfileSerializer, responses={200: ProfileSerializer})
class ProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = ProfileSerializer
    http_method_names = ['get', 'patch', 'head', 'options']

    def get_object(self):
        return self.request.user


@extend_schema(tags=['auth'], request=AccountLinkSerializer, responses={201: UserPublicSerializer})
class AccountLinkView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = AccountLinkSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        link = serializer.save()
        target = link.to_user if link.from_user_id == request.user.id else link.from_user
        return Response(UserPublicSerializer(target).data, status=status.HTTP_201_CREATED)


@extend_schema(tags=['auth'], responses={200: UserPublicSerializer(many=True)})
class LinkedAccountsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        links = AccountLink.objects.filter(Q(from_user=request.user) | Q(to_user=request.user)).select_related('from_user', 'to_user')
        users = []
        seen = set()
        for link in links:
            other = link.to_user if link.from_user_id == request.user.id else link.from_user
            if other.id not in seen:
                seen.add(other.id)
                users.append(other)
        return Response(UserPublicSerializer(users, many=True).data)


@extend_schema(tags=['auth'], request=SwitchAccountSerializer, responses={200: SwitchAccountSerializer})
class SwitchAccountView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = SwitchAccountSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        return Response(serializer.data)


@extend_schema_view(
    list=extend_schema(tags=['projects'], responses={200: ProjectSerializer(many=True)}),
    create=extend_schema(
        tags=['projects'],
        request=ProjectSerializer,
        responses={201: ProjectSerializer},
        examples=[OpenApiExample('Create project', value={'title': 'University AI Project', 'description': 'Chats and files for the web programming assignment.'}, request_only=True)],
    ),
    retrieve=extend_schema(tags=['projects'], responses={200: ProjectSerializer}),
    partial_update=extend_schema(tags=['projects'], request=ProjectSerializer, responses={200: ProjectSerializer}),
    destroy=extend_schema(tags=['projects'], responses={204: OpenApiResponse(description='Project deleted; conversations in it are soft-deleted.')}),
)
class ProjectViewSet(viewsets.ModelViewSet):
    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return Project.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    @transaction.atomic
    def perform_destroy(self, instance):
        instance.conversations.update(status=Conversation.Status.DELETED)
        instance.delete()

    @extend_schema(tags=['projects'], responses={200: ConversationSerializer(many=True)})
    @action(detail=True, methods=['get'], url_path='conversations')
    def conversations(self, request, pk=None):
        project = self.get_object()
        queryset = Conversation.objects.filter(owner=request.user, project=project).exclude(status=Conversation.Status.DELETED)
        page = self.paginate_queryset(queryset)
        serializer = ConversationSerializer(page or queryset, many=True, context={'request': request})
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)


@extend_schema_view(
    list=extend_schema(tags=['conversations'], responses={200: ConversationSerializer(many=True)}),
    create=extend_schema(
        tags=['conversations'],
        request=ConversationSerializer,
        responses={201: ConversationSerializer},
        examples=[OpenApiExample('Create conversation', value={'title': 'First chat', 'project': 1, 'ai_model': 1, 'assistant': 1}, request_only=True)],
    ),
    retrieve=extend_schema(tags=['conversations'], responses={200: ConversationSerializer}),
    partial_update=extend_schema(tags=['conversations'], request=ConversationSerializer, responses={200: ConversationSerializer}),
    destroy=extend_schema(tags=['conversations'], responses={204: OpenApiResponse(description='Conversation was soft-deleted.')}),
)
class ConversationViewSet(viewsets.ModelViewSet):
    serializer_class = ConversationSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return (
            Conversation.objects.filter(owner=self.request.user)
            .exclude(status=Conversation.Status.DELETED)
            .select_related('project', 'ai_model', 'assistant', 'owner')
        )

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    def perform_destroy(self, instance):
        instance.status = Conversation.Status.DELETED
        instance.save(update_fields=['status', 'updated_at'])


@extend_schema_view(
    list=extend_schema(tags=['assistants'], responses={200: AssistantSerializer(many=True)}),
    create=extend_schema(
        tags=['assistants'],
        request=AssistantSerializer,
        responses={201: AssistantSerializer},
        examples=[OpenApiExample('Create assistant', value={'title': 'Translator', 'description': 'Persian-English translator', 'system_prompt': 'You are a precise translator.'}, request_only=True)],
    ),
    retrieve=extend_schema(tags=['assistants'], responses={200: AssistantSerializer}),
    partial_update=extend_schema(tags=['assistants'], request=AssistantSerializer, responses={200: AssistantSerializer}),
    destroy=extend_schema(tags=['assistants'], responses={204: None}),
)
class AssistantViewSet(viewsets.ModelViewSet):
    serializer_class = AssistantSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        user = self.request.user
        if user.is_staff:
            return Assistant.objects.all()
        if self.request.method in ('GET', 'HEAD', 'OPTIONS'):
            return Assistant.objects.filter(Q(is_public=True) | Q(owner=user))
        return Assistant.objects.filter(owner=user)

    def perform_create(self, serializer):
        is_public = serializer.validated_data.get('is_public', False)
        if self.request.user.is_staff and is_public:
            serializer.save(owner=None)
        else:
            serializer.save(owner=self.request.user, is_public=False)

    def perform_update(self, serializer):
        is_public = serializer.validated_data.get('is_public', serializer.instance.is_public)
        if self.request.user.is_staff and is_public:
            serializer.save(owner=None)
        elif not self.request.user.is_staff:
            serializer.save(owner=self.request.user, is_public=False)
        else:
            serializer.save()


@extend_schema_view(
    list=extend_schema(tags=['models'], responses={200: AIModelSerializer(many=True)}),
    create=extend_schema(tags=['models'], request=AIModelSerializer, responses={201: AIModelSerializer}),
    retrieve=extend_schema(tags=['models'], responses={200: AIModelSerializer}),
    partial_update=extend_schema(tags=['models'], request=AIModelSerializer, responses={200: AIModelSerializer}),
    destroy=extend_schema(tags=['models'], responses={204: None}),
)
class ModelViewSet(viewsets.ModelViewSet):
    serializer_class = AIModelSerializer
    permission_classes = [IsAdminOrReadOnly]
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        if self.request.user.is_staff:
            return AIModel.objects.all()
        return AIModel.objects.filter(is_active=True)


@extend_schema(
    tags=['messages'],
    request=MessageSerializer,
    responses={200: MessageSerializer(many=True), 201: OpenApiResponse(description='User message and generated assistant message')},
    examples=[
        OpenApiExample('Send message', value={'content': 'Explain RESTful API design.'}, request_only=True),
        OpenApiExample(
            'Send message response',
            value={
                'user_message': {'id': 10, 'conversation': 3, 'role': 'user', 'content': 'Explain RESTful API design.', 'attachments': []},
                'assistant_message': {'id': 11, 'conversation': 3, 'role': 'assistant', 'content': '[Mock response from GPT-3.5] ...', 'attachments': []},
                'quota': {'subscription_type': 'free', 'daily_limit': 50, 'messages_sent_today': 1, 'remaining_messages_today': 49},
            },
            response_only=True,
        ),
    ],
)
class ConversationMessagesView(generics.ListCreateAPIView):
    serializer_class = MessageSerializer
    permission_classes = [IsAuthenticated]
    throttle_classes = [FreeUserDailyMessageThrottle]
    parser_classes = [parsers.JSONParser, parsers.FormParser, parsers.MultiPartParser]

    def get_conversation(self):
        return get_object_or_404(
            Conversation.objects.select_related('ai_model', 'assistant'),
            pk=self.kwargs['conversation_id'],
            owner=self.request.user,
        )

    def get_queryset(self):
        conversation = self.get_conversation()
        if conversation.status == Conversation.Status.DELETED:
            raise PermissionDenied('This conversation has been deleted.')
        return Message.objects.filter(conversation=conversation).prefetch_related('attachments')

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        conversation = self.get_conversation()
        if conversation.status == Conversation.Status.DELETED:
            raise PermissionDenied('This conversation has been deleted.')
        if not user_can_use_model(request.user, conversation.ai_model):
            raise PermissionDenied('Your subscription cannot use this conversation model.')

        content = request.data.get('content') or request.data.get('text') or request.data.get('message')
        if not content or not str(content).strip():
            raise ValidationError({'content': 'Message content is required.'})

        user_message = Message.objects.create(
            conversation=conversation,
            role=Message.Role.USER,
            content=str(content).strip(),
        )
        uploaded_files = []
        for key in ('file', 'files'):
            uploaded_files.extend(request.FILES.getlist(key))
        for uploaded in uploaded_files:
            Attachment.objects.create(
                message=user_message,
                file=uploaded,
                file_format=getattr(uploaded, 'content_type', '') or uploaded.name.split('.')[-1],
                size=getattr(uploaded, 'size', 0) or 0,
            )

        assistant_message = Message.objects.create(
            conversation=conversation,
            role=Message.Role.ASSISTANT,
            content=generate_mock_response(conversation, user_message.content),
        )
        conversation.save(update_fields=['updated_at'])

        return Response(
            {
                'user_message': MessageSerializer(user_message, context={'request': request}).data,
                'assistant_message': MessageSerializer(assistant_message, context={'request': request}).data,
                'quota': SubscriptionStatusSerializer.from_user(request.user).data,
            },
            status=status.HTTP_201_CREATED,
        )


@extend_schema(tags=['messages'], request=MessageUpdateSerializer, responses={200: MessageUpdateSerializer})
class MessageDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = MessageUpdateSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'patch', 'delete', 'head', 'options']
    lookup_url_kwarg = 'message_id'

    def get_queryset(self):
        return Message.objects.filter(conversation__owner=self.request.user).exclude(conversation__status=Conversation.Status.DELETED)

    def perform_update(self, serializer):
        if self.get_object().role != Message.Role.USER:
            raise PermissionDenied('Only user-authored messages can be edited.')
        serializer.save()

    def perform_destroy(self, instance):
        if instance.role != Message.Role.USER:
            raise PermissionDenied('Only user-authored messages can be deleted.')
        instance.delete()


@extend_schema(tags=['attachments'], responses={200: AttachmentSerializer(many=True)})
class MessageAttachmentsView(generics.ListAPIView):
    serializer_class = AttachmentSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        message = get_object_or_404(
            Message.objects.filter(conversation__owner=self.request.user).exclude(conversation__status=Conversation.Status.DELETED),
            pk=self.kwargs['message_id'],
        )
        return message.attachments.all()


@extend_schema(tags=['subscription'], responses={200: SubscriptionStatusSerializer})
class SubscriptionStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(SubscriptionStatusSerializer.from_user(request.user).data)


@extend_schema(tags=['subscription'], responses={200: PlanSerializer(many=True)})
class SubscriptionPlansView(generics.ListAPIView):
    serializer_class = PlanSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Plan.objects.filter(is_active=True)


@extend_schema(
    tags=['subscription'],
    request=PurchaseRequestSerializer,
    responses={201: PurchaseSerializer},
    examples=[OpenApiExample('Purchase plan', value={'plan_id': 1}, request_only=True)],
)
class SubscriptionPurchaseView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        serializer = PurchaseRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        plan = get_object_or_404(Plan, pk=serializer.validated_data['plan_id'], is_active=True)
        purchase = create_mock_purchase(request.user, plan)
        return Response(PurchaseSerializer(purchase, context={'request': request}).data, status=status.HTTP_201_CREATED)
