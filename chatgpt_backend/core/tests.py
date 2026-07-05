from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APITestCase

from .models import AIModel, AccountLink, Assistant, Conversation, Message, Plan, Project

User = get_user_model()


class ChatGPTBackendAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='user1', email='user1@example.com', password='pass12345')
        self.other = User.objects.create_user(username='user2', email='user2@example.com', password='pass12345')
        self.admin = User.objects.create_superuser(username='admin', email='admin@example.com', password='pass12345')
        self.free_model = AIModel.objects.create(name='GPT-3.5', provider='OpenAI', requires_premium=False)
        self.premium_model = AIModel.objects.create(name='GPT-4', provider='OpenAI', requires_premium=True)
        self.public_assistant = Assistant.objects.create(
            title='General',
            description='Public assistant',
            system_prompt='Be helpful.',
            is_public=True,
            owner=None,
        )
        self.plan = Plan.objects.create(
            name='Premium Monthly',
            slug='premium-monthly',
            price=99000,
            duration_days=30,
            gives_premium=True,
            is_active=True,
        )

    def authenticate(self, user=None):
        self.client.force_authenticate(user=user or self.user)

    def create_conversation(self, owner=None, model=None, project=None):
        owner = owner or self.user
        model = model or self.free_model
        return Conversation.objects.create(owner=owner, title='Test chat', ai_model=model, project=project)

    def test_register_returns_jwt_tokens(self):
        response = self.client.post('/api/auth/register/', {
            'username': 'newuser',
            'email': 'newuser@example.com',
            'password': 'StrongPass123',
            'first_name': 'New',
            'last_name': 'User',
        }, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('access', response.data)
        self.assertTrue(User.objects.filter(username='newuser').exists())

    def test_login_returns_tokens_and_user(self):
        response = self.client.post('/api/auth/login/', {'identifier': 'user1@example.com', 'password': 'pass12345'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertEqual(response.data['user']['username'], 'user1')

    def test_profile_get_and_patch(self):
        self.authenticate()
        response = self.client.patch('/api/auth/profile/', {'first_name': 'Updated'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Updated')
        self.assertEqual(response.data['subscription_type'], 'free')

    def test_projects_are_isolated_between_users(self):
        Project.objects.create(owner=self.other, title='Other project')
        Project.objects.create(owner=self.user, title='My project')
        self.authenticate()
        response = self.client.get('/api/projects/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = [item['title'] for item in response.data['results']]
        self.assertEqual(titles, ['My project'])

    def test_project_crud_and_project_conversations_endpoint(self):
        self.authenticate()
        create_response = self.client.post('/api/projects/', {'title': 'Course', 'description': 'HW3'}, format='json')
        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        project_id = create_response.data['id']
        patch_response = self.client.patch(f'/api/projects/{project_id}/', {'title': 'Course Updated'}, format='json')
        self.assertEqual(patch_response.status_code, status.HTTP_200_OK)
        project = Project.objects.get(pk=project_id)
        self.create_conversation(project=project)
        list_response = self.client.get(f'/api/projects/{project_id}/conversations/')
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(list_response.data['count'], 1)

    def test_ai_model_write_is_admin_only(self):
        self.authenticate()
        denied = self.client.post('/api/models/', {'name': 'New Model', 'provider': 'X'}, format='json')
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
        self.authenticate(self.admin)
        created = self.client.post('/api/models/', {'name': 'Admin Model', 'provider': 'X'}, format='json')
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)

    def test_assistant_visibility_and_edit_permissions(self):
        private = Assistant.objects.create(owner=self.other, title='Private Other', system_prompt='Secret')
        self.authenticate()
        response = self.client.get('/api/assistants/')
        titles = [item['title'] for item in response.data['results']]
        self.assertIn('General', titles)
        self.assertNotIn(private.title, titles)
        create_response = self.client.post('/api/assistants/', {'title': 'Mine', 'system_prompt': 'Custom'}, format='json')
        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(create_response.data['is_public'])

    def test_free_user_cannot_create_conversation_with_premium_model(self):
        self.authenticate()
        response = self.client.post('/api/conversations/', {'title': 'Premium chat', 'ai_model': self.premium_model.id}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_premium_user_can_create_conversation_with_premium_model(self):
        self.user.upgrade_to_premium()
        self.authenticate()
        response = self.client.post('/api/conversations/', {'title': 'Premium chat', 'ai_model': self.premium_model.id}, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_message_post_generates_assistant_response(self):
        conversation = self.create_conversation()
        self.authenticate()
        response = self.client.post(f'/api/conversations/{conversation.id}/messages/', {'content': 'Hello'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['user_message']['role'], 'user')
        self.assertEqual(response.data['assistant_message']['role'], 'assistant')
        self.assertEqual(Message.objects.filter(conversation=conversation).count(), 2)

    def test_free_daily_quota_throttle_blocks_after_50_user_messages(self):
        conversation = self.create_conversation()
        for i in range(50):
            Message.objects.create(conversation=conversation, role=Message.Role.USER, content=f'msg {i}')
        self.authenticate()
        response = self.client.post(f'/api/conversations/{conversation.id}/messages/', {'content': 'Blocked'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_file_upload_and_attachment_listing(self):
        conversation = self.create_conversation()
        upload = SimpleUploadedFile('note.txt', b'hello world', content_type='text/plain')
        self.authenticate()
        response = self.client.post(
            f'/api/conversations/{conversation.id}/messages/',
            {'content': 'See attachment', 'file': upload},
            format='multipart',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        message_id = response.data['user_message']['id']
        attachments = self.client.get(f'/api/messages/{message_id}/attachments/')
        self.assertEqual(attachments.status_code, status.HTTP_200_OK)
        self.assertEqual(attachments.data['count'], 1)
        self.assertEqual(attachments.data['results'][0]['file_format'], 'text/plain')

    def test_account_link_and_switch(self):
        self.authenticate()
        link = self.client.post('/api/auth/link-account/', {'identifier': 'user2', 'password': 'pass12345'}, format='json')
        self.assertEqual(link.status_code, status.HTTP_201_CREATED)
        self.assertTrue(AccountLink.objects.filter(from_user=self.user, to_user=self.other).exists())
        switch = self.client.post('/api/auth/switch/', {'target_user_id': self.other.id}, format='json')
        self.assertEqual(switch.status_code, status.HTTP_200_OK)
        self.assertIn('access', switch.data)
        self.assertEqual(switch.data['user']['username'], 'user2')

    def test_subscription_purchase_upgrades_user(self):
        self.authenticate()
        response = self.client.post('/api/subscription/purchase/', {'plan_id': self.plan.id}, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.user.refresh_from_db()
        self.assertEqual(self.user.subscription_type, 'premium')

    def test_soft_delete_conversation_hides_it_from_list(self):
        conversation = self.create_conversation()
        self.authenticate()
        response = self.client.delete(f'/api/conversations/{conversation.id}/')
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        conversation.refresh_from_db()
        self.assertEqual(conversation.status, Conversation.Status.DELETED)
        list_response = self.client.get('/api/conversations/')
        self.assertEqual(list_response.data['count'], 0)

    def test_cross_user_reference_validation_for_project(self):
        other_project = Project.objects.create(owner=self.other, title='Other')
        self.authenticate()
        response = self.client.post('/api/conversations/', {'title': 'Invalid project', 'ai_model': self.free_model.id, 'project': other_project.id}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
