from django.shortcuts import render


def home_page(request):
    return render(request, "home/index.html", {"message": "خوش آمدید! پروژه جنگو با موفقیت بالا آمد."})
