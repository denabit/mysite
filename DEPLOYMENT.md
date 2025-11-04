# استقرار Django روی Ubuntu 22.04 با Nginx و Gunicorn

این راهنما پروژه‌ی `mysite` را با Gunicorn و Nginx روی Ubuntu 22.04 بالا می‌آورد. مراحل از صفر تا صد است و شامل systemd، جمع‌آوری استاتیک‌ها و پیکربندی فایروال می‌شود.

- مسیر پروژه در سرور: فرض بر `/srv/mysite` است. در صورت تمایل مسیر را تغییر دهید.
- نام کاربر سرویس: `django` (قابل تغییر)
- پایتون سیستم: `python3`

> اگر فقط می‌خواهید سریع و بدون حاشیه بالا بیاید، همین بخش «راه‌اندازی سریع» را کپی-پیست کنید. اگر خطایی بود، پایین‌تر توضیحات جزئی آمده است.

## راه‌اندازی سریع (کپی-پیست)

```bash
# 0) مقادیر قابل تنظیم
DOMAIN="example.com"           # اگر دامنه ندارید، موقتاً آدرس IP سرور را بگذارید
PROJECT_DIR="/srv/mysite"
PROJECT_USER="django"

# 1) پیش‌نیازها
sudo apt update && sudo apt install -y python3-venv python3-pip nginx git

# 2) کاربر و پوشه پروژه
sudo adduser --system --group --home "$PROJECT_DIR" "$PROJECT_USER" || true
sudo mkdir -p "$PROJECT_DIR" && sudo chown -R "$PROJECT_USER":"$PROJECT_USER" "$PROJECT_DIR"

# 3) انتقال کد پروژه (یکی را انتخاب کنید)
# 3-الف) اگر از گیت استفاده می‌کنید:
# sudo -u "$PROJECT_USER" -H bash -lc "cd '$PROJECT_DIR' && git clone <REPO_URL> ."
# 3-ب) اگر فایل‌ها را کپی کرده‌اید:
# sudo rsync -a --chown="$PROJECT_USER":"$PROJECT_USER" <local_project_dir>/ "$PROJECT_DIR"/

# 4) محیط مجازی و نصب وابستگی‌ها
sudo -u "$PROJECT_USER" -H bash -lc "cd '$PROJECT_DIR' && python3 -m venv .venv"
sudo -u "$PROJECT_USER" -H bash -lc "'$PROJECT_DIR'/.venv/bin/pip install --upgrade pip"
if [ -f "$PROJECT_DIR/requirements.txt" ]; then
  sudo -u "$PROJECT_USER" -H bash -lc "'$PROJECT_DIR'/.venv/bin/pip install -r '$PROJECT_DIR/requirements.txt'"
else
  sudo -u "$PROJECT_USER" -H bash -lc "'$PROJECT_DIR'/.venv/bin/pip install django gunicorn whitenoise"
fi

# 5) اعمال مایگریشن‌ها و جمع‌آوری استاتیک‌ها
sudo -u "$PROJECT_USER" -H bash -lc "cd '$PROJECT_DIR' && .venv/bin/python manage.py migrate --noinput"
sudo -u "$PROJECT_USER" -H bash -lc "cd '$PROJECT_DIR' && .venv/bin/python manage.py collectstatic --noinput"

# 6) فایل‌های systemd (سوکت و سرویس)
cat | sudo tee /etc/systemd/system/gunicorn-mysite.socket >/dev/null <<'EOF'
[Unit]
Description=gunicorn socket for mysite

[Socket]
ListenStream=/run/gunicorn-mysite.sock
SocketUser=www-data
SocketGroup=www-data

[Install]
WantedBy=sockets.target
EOF

cat | sudo tee /etc/systemd/system/gunicorn-mysite.service >/dev/null <<EOF
[Unit]
Description=gunicorn daemon for mysite
Requires=gunicorn-mysite.socket
After=network.target

[Service]
User=$PROJECT_USER
Group=www-data
WorkingDirectory=$PROJECT_DIR
Environment="PATH=$PROJECT_DIR/.venv/bin"
Environment="DJANGO_SETTINGS_MODULE=mysite.settings"
ExecStart=$PROJECT_DIR/.venv/bin/gunicorn \\
    --access-logfile - \\
    --workers 3 \\
    --bind unix:/run/gunicorn-mysite.sock \\
    mysite.wsgi:application
Restart=always
RuntimeDirectory=gunicorn
RuntimeDirectoryMode=0755

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now gunicorn-mysite.socket
sudo systemctl enable --now gunicorn-mysite.service
sudo systemctl status --no-pager gunicorn-mysite.service || true

# 7) پیکربندی Nginx
sudo bash -lc 'cat > /etc/nginx/sites-available/mysite <<NGINX\nserver {\n    listen 80;\n    server_name ${DOMAIN} \_;\n\n    client_max_body_size 20m;\n\n    location = /favicon.ico { access_log off; log_not_found off; }\n\n    location /static/ {\n        alias ${PROJECT_DIR}/staticfiles/;\n        autoindex off;\n        expires 30d;\n        add_header Cache-Control "public";\n    }\n\n    location / {\n        include proxy_params;\n        proxy_pass http://unix:/run/gunicorn-mysite.sock;\n    }\n}\nNGINX'
sudo ln -sf /etc/nginx/sites-available/mysite /etc/nginx/sites-enabled/mysite
sudo nginx -t && sudo systemctl reload nginx

# 8) فایروال (اگر UFW فعال است)
sudo ufw allow OpenSSH || true
sudo ufw allow 'Nginx Full' || true
sudo ufw enable || true
sudo ufw status || true

# 9) بررسی‌ها
sudo systemctl status --no-pager nginx || true
sudo systemctl status --no-pager gunicorn-mysite.service || true
ls -l /run/gunicorn-mysite.sock || true
curl -I http://127.0.0.1/ || true
```

## 1) پیش‌نیازها و نصب پکیج‌ها

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip nginx git
```

## 2) ایجاد کاربر جداگانه (اختیاری ولی توصیه‌شده)

```bash
sudo adduser --system --group --home /srv/mysite django
sudo mkdir -p /srv/mysite
sudo chown -R django:django /srv/mysite
```

## 3) دریافت کد پروژه روی سرور

اگر از Git استفاده می‌کنید:
```bash
sudo -u django -H bash -lc 'cd /srv/mysite && git clone <REPO_URL> .'
```
یا اگر پوشه پروژه را آپلود کرده‌اید:
```bash
sudo rsync -a --chown=django:django <local_project_dir>/ /srv/mysite/
```

## 4) ساخت محیط مجازی و نصب وابستگی‌ها

```bash
sudo -u django -H bash -lc 'cd /srv/mysite && python3 -m venv .venv'
sudo -u django -H bash -lc '/srv/mysite/.venv/bin/pip install --upgrade pip'
# اگر requirements.txt دارید:
# sudo -u django -H bash -lc '/srv/mysite/.venv/bin/pip install -r requirements.txt'
# در غیر این صورت (برای این پروژه):
sudo -u django -H bash -lc '/srv/mysite/.venv/bin/pip install django gunicorn whitenoise'
```

## 5) تنظیمات Django

در فایل `mysite/settings.py` موارد زیر اعمال شده است:
- `ALLOWED_HOSTS = ["*"]` (در تولید بهتر است دامنه/آی‌پی خود را جایگزین کنید)
- پیکربندی Static:
  - `STATIC_URL = 'static/'`
  - `STATIC_ROOT = BASE_DIR / 'staticfiles'`
  - `STATICFILES_DIRS = [BASE_DIR / 'static']`
- فعال‌سازی WhiteNoise در `MIDDLEWARE` برای سرو استاتیک‌ها

اگر دامنه دارید، مقدار `ALLOWED_HOSTS` را دقیق تنظیم کنید، مثل:
```python
ALLOWED_HOSTS = ["example.com", "www.example.com"]
```

## 6) اعمال مایگریشن‌ها و جمع‌آوری فایل‌های استاتیک

```bash
sudo -u django -H bash -lc 'cd /srv/mysite && .venv/bin/python manage.py migrate --noinput'
sudo -u django -H bash -lc 'cd /srv/mysite && .venv/bin/python manage.py collectstatic --noinput'
```

## 7) ساخت سرویس‌های systemd برای Gunicorn

فایل سوکت: `/etc/systemd/system/gunicorn-mysite.socket`
```ini
[Unit]
Description=gunicorn socket for mysite

[Socket]
ListenStream=/run/gunicorn-mysite.sock
SocketUser=www-data
SocketGroup=www-data

[Install]
WantedBy=sockets.target
```

فایل سرویس: `/etc/systemd/system/gunicorn-mysite.service`
```ini
[Unit]
Description=gunicorn daemon for mysite
Requires=gunicorn-mysite.socket
After=network.target

[Service]
User=django
Group=www-data
WorkingDirectory=/srv/mysite
Environment="PATH=/srv/mysite/.venv/bin"
Environment="DJANGO_SETTINGS_MODULE=mysite.settings"
ExecStart=/srv/mysite/.venv/bin/gunicorn \
    --access-logfile - \
    --workers 3 \
    --bind unix:/run/gunicorn-mysite.sock \
    mysite.wsgi:application
Restart=always
RuntimeDirectory=gunicorn
RuntimeDirectoryMode=0755

[Install]
WantedBy=multi-user.target
```

اعمال و راه‌اندازی:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now gunicorn-mysite.socket
# تست:
sudo systemctl status gunicorn-mysite.socket
# سپس سرویس:
sudo systemctl enable --now gunicorn-mysite.service
sudo systemctl status gunicorn-mysite.service
```

اگر خطا دیدید، لاگ‌ها را بررسی کنید:
```bash
journalctl -u gunicorn-mysite.service -e --no-pager
```

## 8) پیکربندی Nginx

فایل میزبان مجازی: `/etc/nginx/sites-available/mysite`
```nginx
server {
    listen 80;
    server_name _; # بهتر است دامنه/آی‌پی خود را جایگزین کنید

    # حداکثر اندازه بدنه درخواست (اختیاری)
    client_max_body_size 20m;

    location = /favicon.ico { access_log off; log_not_found off; }

    # فایل‌های استاتیک جمع‌آوری‌شده (collectstatic)
    location /static/ {
        alias /srv/mysite/staticfiles/;
        autoindex off;
        expires 30d;
        add_header Cache-Control "public";
    }

    location / {
        include proxy_params;
        proxy_pass http://unix:/run/gunicorn-mysite.sock;
    }
}
```

فعال‌سازی و بررسی:
```bash
sudo ln -s /etc/nginx/sites-available/mysite /etc/nginx/sites-enabled/mysite
sudo nginx -t
sudo systemctl reload nginx
```

## 9) فایروال (در صورت فعال بودن UFW)

```bash
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw enable
sudo ufw status
```

## 10) HTTPS با Certbot (اختیاری ولی توصیه‌شده)

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d "$DOMAIN" -d "www.$DOMAIN"
# تمدید خودکار
sudo systemctl status certbot.timer
```

## 11) تست نهایی

- بازدید از آدرس آی‌پی/دامنه روی پورت 80/443
- مشاهده صفحه خوش‌آمدگویی: «خوش آمدید! پروژه جنگو با موفقیت بالا آمد.»

## 12) نکات اشکال‌زدایی

- وضعیت سرویس‌ها: `systemctl status gunicorn-mysite` و `systemctl status nginx`
- لاگ Gunicorn: `journalctl -u gunicorn-mysite.service -e --no-pager`
- لاگ Nginx: `/var/log/nginx/access.log` و `/var/log/nginx/error.log`
- مجوزها و مالکیت مسیر `/srv/mysite` را بررسی کنید.

---

## اجرای محلی (اختیاری)

```bash
python -m venv .venv
source .venv/bin/activate  # در ویندوز: .venv\Scripts\activate
pip install -r requirements.txt  # اگر دارید
# یا:
pip install django gunicorn whitenoise
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

اگر از `runserver` استفاده می‌کنید، Nginx لازم نیست. برای تولید از Gunicorn+Nginx استفاده کنید.
