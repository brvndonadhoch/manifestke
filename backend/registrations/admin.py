from django.contrib import admin

from .models import EmailLog, ExportJob, Order, Registration

admin.site.register(Order)
admin.site.register(Registration)
admin.site.register(EmailLog)
admin.site.register(ExportJob)
