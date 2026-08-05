def notifications_processor(request):
    """Context processor providing unread notifications to all templates"""
    if request.user.is_authenticated:
        from .models import Notification
        unread = Notification.objects.filter(user=request.user, is_read=False)[:10]
        count = Notification.objects.filter(user=request.user, is_read=False).count()
        return {
            'unread_notifications': unread,
            'unread_notifications_count': count,
        }
    return {
        'unread_notifications': [],
        'unread_notifications_count': 0,
    }
