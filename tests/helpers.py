from decimal import Decimal

from django.contrib.auth.models import User

from apps.app.models.category import Category
from apps.app.models.item import Item
from apps.app.models.menu import Menu
from apps.app.models.restaurant import Restaurant
from apps.app.models.section import Section
from apps.app.models.variation import Variation


def create_user(username="user", password="password123", **kwargs):
    return User.objects.create_user(username=username, password=password, **kwargs)


def create_hierarchy():
    restaurant = Restaurant.objects.create(
        name="Restaurant 1",
        phone="+905551112233",
        order=10,
    )
    menu = Menu.objects.create(name="Menu 1", restaurant=restaurant, order=10)
    category = Category.objects.create(name="Category 1", menu=menu, order=10)
    section = Section.objects.create(name="Section 1", category=category, order=10)
    item = Item.objects.create(
        name="Item 1",
        section=section,
        price=Decimal("12.50"),
        order=10,
    )
    variation = Variation.objects.create(
        name="Variation 1",
        item=item,
        price=Decimal("15.00"),
        order=10,
    )
    return {
        "restaurant": restaurant,
        "menu": menu,
        "category": category,
        "section": section,
        "item": item,
        "variation": variation,
    }
