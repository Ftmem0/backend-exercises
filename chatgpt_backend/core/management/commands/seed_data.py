from django.core.management.base import BaseCommand

from core.models import AIModel, Assistant, Plan


class Command(BaseCommand):
    help = 'Create default AI models, subscription plans, and public assistants.'

    def handle(self, *args, **options):
        models = [
            {'name': 'GPT-3.5', 'provider': 'OpenAI', 'requires_premium': False},
            {'name': 'GPT-4', 'provider': 'OpenAI', 'requires_premium': True},
            {'name': 'Claude-3', 'provider': 'Anthropic', 'requires_premium': True},
        ]
        for item in models:
            obj, created = AIModel.objects.get_or_create(name=item['name'], defaults={**item, 'is_active': True})
            if not created:
                for key, value in item.items():
                    setattr(obj, key, value)
                obj.is_active = True
                obj.save()

        plans = [
            {'name': 'Free', 'slug': 'free', 'description': 'Free plan with 50 user messages per day and access to base models.', 'price': 0, 'duration_days': 30, 'gives_premium': False},
            {'name': 'Premium Monthly', 'slug': 'premium-monthly', 'description': 'Premium access to all mock models with unlimited daily messages.', 'price': 99000, 'duration_days': 30, 'gives_premium': True},
        ]
        for item in plans:
            obj, created = Plan.objects.get_or_create(slug=item['slug'], defaults={**item, 'is_active': True})
            if not created:
                for key, value in item.items():
                    setattr(obj, key, value)
                obj.is_active = True
                obj.save()

        assistants = [
            {'title': 'General Assistant', 'description': 'Default system assistant.', 'system_prompt': 'You are a helpful, accurate, and concise assistant.'},
            {'title': 'Translator', 'description': 'Translates between Persian and English.', 'system_prompt': 'You are a precise translator. Preserve meaning and tone.'},
            {'title': 'Coding Helper', 'description': 'Helps debug and explain code.', 'system_prompt': 'You are a senior software engineer and code reviewer.'},
        ]
        for item in assistants:
            Assistant.objects.get_or_create(title=item['title'], is_public=True, defaults={**item, 'owner': None})

        self.stdout.write(self.style.SUCCESS('Default data created/updated.'))
