from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Создание групп пользователей и назначение прав'

    def handle(self, *args, **options):
        moderator_group, _ = Group.objects.get_or_create(name='Модератор продуктов')
        moderator_perms = Permission.objects.filter(
            codename__in=['can_unpublish_product', 'delete_product']
        )
        moderator_group.permissions.set(moderator_perms)

        content_group, _ = Group.objects.get_or_create(name='Контент-менеджер')
        content_perms = Permission.objects.filter(
            codename__in=['add_blog', 'change_blog', 'delete_blog', 'view_blog']
        )
        content_group.permissions.set(content_perms)

        self.stdout.write(self.style.SUCCESS('Группы «Модератор продуктов» и «Контент-менеджер» успешно настроены!'))
