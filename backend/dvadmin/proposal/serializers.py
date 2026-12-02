from rest_framework import serializers

from .models import InsurerPortal


class InsurerPortalSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    has_password = serializers.BooleanField(read_only=True)
    tenant_name = serializers.SerializerMethodField()

    class Meta:
        model = InsurerPortal
        fields = [
            "id", "tenant", "tenant_name", "name", "code", "driver", "base_url",
            "account", "password", "password_mask", "has_password", "enabled",
            "sort", "remark",
        ]
        read_only_fields = ["tenant", "password_mask", "has_password", "tenant_name"]

    def get_tenant_name(self, obj) -> str:
        if obj.tenant_id and obj.tenant:
            return obj.tenant.name
        return "平台"

    def create(self, validated_data):
        raw = validated_data.pop("password", "")
        obj = InsurerPortal(**validated_data)
        if raw:
            obj.set_password(raw)
        obj.save()
        return obj

    def update(self, instance, validated_data):
        raw = validated_data.pop("password", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if raw:
            instance.set_password(raw)
        instance.save()
        return instance
