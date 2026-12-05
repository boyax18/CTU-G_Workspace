from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, router, transaction
from django.shortcuts import redirect
from django.utils import timezone


class WorkspaceModelAdmin(admin.ModelAdmin):
    """Report concurrent integrity failures after Django rolls back the write."""

    def _write(self, request, callback, *args):
        if request.method != "POST":
            return callback(request, *args)
        try:
            with transaction.atomic(using=router.db_for_write(self.model)):
                return callback(request, *args)
        except ValidationError as exc:
            message = " ".join(exc.messages)
        except IntegrityError:
            message = "The change conflicts with an existing record or a database constraint."
        except OperationalError as exc:
            if exc.args[0] not in (1142, 1143, 1205, 1213):
                raise
            message = ("The database account does not have permission for this write."
                       if exc.args[0] in (1142, 1143) else "The records changed concurrently. Please try again.")
        self.message_user(request, message, messages.ERROR)
        return redirect(request.path)

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        return self._write(request, super().changeform_view, object_id, form_url, extra_context)

    def delete_view(self, request, object_id, extra_context=None):
        return self._write(request, super().delete_view, object_id, extra_context)

    def changelist_view(self, request, extra_context=None):
        return self._write(request, super().changelist_view, extra_context)

class EvidenceAdmin(admin.ModelAdmin):
    """Expose selected metadata for records produced by an evidence workflow."""

    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class AttributedAdmin(WorkspaceModelAdmin):
    """Set required provenance and maintain versioned configuration fields."""

    actor_field = "created_by"
    readonly_fields = ("created_by", "created_at", "updated_at", "version")

    def save_model(self, request, obj, form, change):
        now = timezone.now()
        if not change:
            setattr(obj, self.actor_field, request.user)
        if hasattr(obj, "updated_at"):
            obj.updated_at = now
        if change and hasattr(obj, "version"):
            locked = type(obj).objects.select_for_update().get(pk=obj.pk)
            obj.version = locked.version + 1
        super().save_model(request, obj, form, change)
