from django.core.cache import cache
from .models import Product


def get_products_by_category(category_id):
    key = f'category_{category_id}'
    products = cache.get(key)
    if products is None:
        products = list(
            Product.objects.select_related('category').filter(
                category_id=category_id,
                is_published=True,
            ).order_by('-created_at')
        )
        cache.set(key, products, 60 * 15)
    return products


def get_published_products():
    key = 'published_products_list'
    products = cache.get(key)
    if products is None:
        products = Product.objects.select_related('category').filter(
            is_published=True,
        ).order_by('-created_at')
        cache.set(key, products, 60 * 15)
    return products
