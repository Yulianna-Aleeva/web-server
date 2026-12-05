import json
from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponse, JsonResponse
from .forms import ProductForm, ProductModeratorForm
from .models import Product, Contact, Category, Feedback
from datetime import datetime
from django.views.decorators.csrf import csrf_exempt
from ai_logic import get_ai_response
from django.urls import reverse_lazy, reverse
from django.views.generic import ListView, DetailView, CreateView, TemplateView, View, UpdateView, DeleteView
from django.utils.decorators import method_decorator
from django.db.models import Q
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.views.decorators.cache import cache_page
from .services import get_products_by_category



class CategoryProductsView(ListView):
    model = Product
    template_name = 'catalog/category_products.html'
    context_object_name = 'products'

    def get_queryset(self):
        self.category = get_object_or_404(Category, pk=self.kwargs['pk'])
        return get_products_by_category(self.category.pk)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['category'] = self.category
        return context


class ProductListView(ListView):
    model = Product
    template_name = 'catalog/home.html'
    paginate_by = 3

    def get_queryset(self):
        qs = Product.objects.select_related('category').filter(is_available=True).order_by('-created_at')
        if self.request.user.has_perm('catalog.can_unpublish_product'):
            return qs
        return qs.filter(is_published=True)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cat_aroma'] = Category.objects.filter(name='Ароматерапия').first()
        context['cat_spa'] = Category.objects.filter(name='СПА и массаж').first()
        context['cat_sleep'] = Category.objects.filter(name='Сон и уют').first()
        if self.request.user.has_perm('catalog.can_unpublish_product'):
            context['pending_count'] = Product.objects.filter(is_published=False).count()
        return context


@method_decorator(cache_page(60 * 15), name='dispatch')
class ProductDetailView(LoginRequiredMixin, DetailView):
    model = Product
    template_name = 'catalog/product_detail.html'
    context_object_name = 'product'


class ProductCreateView(LoginRequiredMixin, CreateView):
    model = Product
    form_class = ProductForm
    template_name = 'catalog/product_form.html'
    success_url = reverse_lazy('catalog:home')

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)


class ProductUpdateView(LoginRequiredMixin, UpdateView):
    model = Product
    form_class = ProductForm
    template_name = 'catalog/product_form.html'

    def get_form_class(self):
        user = self.request.user
        if user == self.object.owner:
            return ProductForm
        if user.has_perm('catalog.can_unpublish_product'):
            return ProductModeratorForm
        raise PermissionDenied

    def get_success_url(self):
        return reverse('catalog:product_detail', args=[self.object.pk])


class ProductDeleteView(LoginRequiredMixin, DeleteView):
    model = Product
    template_name = 'catalog/product_confirm_delete.html'
    success_url = reverse_lazy('catalog:home')

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()
        if obj.owner != request.user and not request.user.has_perm('catalog.delete_product'):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class ProductUnpublishView(LoginRequiredMixin, View):
    def post(self, request, pk):
        product = get_object_or_404(Product, pk=pk)
        if not request.user.has_perm('catalog.can_unpublish_product'):
            raise PermissionDenied
        product.is_published = not product.is_published
        product.save()
        next_url = request.POST.get('next') or request.META.get('HTTP_REFERER')
        if next_url:
            return redirect(next_url)
        return redirect('catalog:product_detail', pk=product.pk)


class ContactsView(TemplateView):
    template_name = 'catalog/contacts.html'

    def post(self, request, *args, **kwargs):
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        message = request.POST.get('message', '').strip()

        if name and email and message:
            Feedback.objects.create(name=name, email=email, message=message)
            return render(request, self.template_name, {'success': True})

        return render(request, self.template_name, {'error': 'Заполните все поля формы.'})


class CatalogListView(ListView):
    model = Product
    template_name = 'catalog/catalog_list.html'
    context_object_name = 'products'

    def get_paginate_by(self, queryset):
        per_page = self.request.GET.get('per_page', '6')
        if per_page == 'all':
            return None
        try:
            return int(per_page)
        except ValueError:
            return 6

    def get_queryset(self):
        user = self.request.user
        if user.has_perm('catalog.can_unpublish_product'):
            queryset = Product.objects.select_related('category').all()
            if self.request.GET.get('status') == 'pending':
                queryset = queryset.filter(is_published=False)
        elif user.is_authenticated:
            queryset = Product.objects.select_related('category').filter(
                Q(is_published=True) | Q(owner=user)
            )
        else:
            queryset = Product.objects.select_related('category').filter(is_published=True)

        # Фильтр по категории
        category_id = self.request.GET.get('category')
        if category_id and category_id.isdigit():
            queryset = queryset.filter(category_id=int(category_id))

        # Поиск по названию и описанию
        query = self.request.GET.get('q', '').strip()
        if query:
            queryset = queryset.filter(
                Q(name__icontains=query) | Q(description__icontains=query)
            )

        # Сортировка
        sort = self.request.GET.get('sort', '-created_at')
        allowed_sorts = {
            '-created_at': '-created_at',
            'price_asc': 'price',
            'price_desc': '-price',
            'name': 'name',
        }
        return queryset.order_by(allowed_sorts.get(sort, '-created_at'))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['categories'] = Category.objects.all()
        context['selected_category'] = self.request.GET.get('category', '')
        context['selected_sort'] = self.request.GET.get('sort', '-created_at')
        context['selected_per_page'] = self.request.GET.get('per_page', '6')
        context['search_query'] = self.request.GET.get('q', '')
        if self.request.user.has_perm('catalog.can_unpublish_product'):
            context['pending_count'] = Product.objects.filter(is_published=False).count()
            context['selected_status'] = self.request.GET.get('status', '')
        return context


# --- ИИ-Ассистент ---

class AiInitView(View):
    def get(self, request, *args, **kwargs):
        current_hour = datetime.now().hour
        if 6 <= current_hour < 12:
            greeting = "Доброе утро"
        elif 12 <= current_hour < 18:
            greeting = "Добрый день"
        elif 18 <= current_hour < 23:
            greeting = "Добрый вечер"
        else:
            greeting = "Доброй ночи"
        return HttpResponse(
            f"{greeting}! Я твой ИИ-помощник магазина MY-RELAX. Чем я могу помочь?",
            content_type="text/plain; charset=utf-8"
        )


@method_decorator(csrf_exempt, name='dispatch')
class AiChatView(View):
    def post(self, request, *args, **kwargs):
        try:
            data = json.loads(request.body.decode("utf-8"))
            user_text = data.get("message", "").strip()
            history = data.get("history", [])
            context = data.get("context", {})
            if not isinstance(history, list):
                history = []
            if not isinstance(context, dict):
                context = {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JsonResponse({"reply": "Некорректный формат запроса."}, status=400)

        if not user_text:
            return JsonResponse({"reply": "Введите сообщение."}, status=400)

        reply = get_ai_response(user_text, history, context)
        return JsonResponse({"reply": reply})
