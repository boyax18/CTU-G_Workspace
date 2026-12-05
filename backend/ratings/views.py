from django.shortcuts import render
from django.db.models import Avg, Count
from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from .models import Rating
from .serializers import RatingSerializer

class RatingViewSet(viewsets.ModelViewSet):
    serializer_class = RatingSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Rating.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=False, url_path=r"group/(?P<group_id>\d+)/summary")
    def summary(self, request, group_id=None):
        data = Rating.objects.filter(group_id=group_id).aggregate(
            average=Avg("score"), total=Count("id")
        )
        return Response(data)
