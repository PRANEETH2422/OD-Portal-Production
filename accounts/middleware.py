import time
from django.conf import settings
from django.contrib.auth import logout
from django.shortcuts import redirect
from django.urls import reverse
from django.contrib import messages

# Default: 2 hours of inactivity triggers logout (override in settings.py)
SESSION_TIMEOUT_SECONDS = getattr(settings, 'SESSION_TIMEOUT_SECONDS', 2 * 60 * 60)


class SessionTimeoutMiddleware:
    """
    Forces logout after SESSION_TIMEOUT_SECONDS of inactivity.

    This is a SERVER-SIDE check — works even when Chrome/Edge restore sessions
    on browser reopen (which makes SESSION_EXPIRE_AT_BROWSER_CLOSE unreliable).

    How it works:
    - On every authenticated request, we store the current time in the session
      under '_last_activity'.
    - On the next request, we check how long ago that was.
    - If it exceeds SESSION_TIMEOUT_SECONDS, the session is flushed, the user
      is logged out, and they are redirected to the login page.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        login_url = reverse('login')
        logout_url = reverse('logout')
        session_expired_url = reverse('session_expired')

        # Always allow login / logout / session-expired pages through
        if request.path in (login_url, logout_url, session_expired_url):
            return self.get_response(request)

        if request.user.is_authenticated:
            last_activity = request.session.get('_last_activity')
            now = time.time()

            if last_activity is not None:
                elapsed = now - last_activity
                if elapsed > SESSION_TIMEOUT_SECONDS:
                    request.session.flush()
                    logout(request)
                    messages.info(
                        request,
                        'Your session has expired due to inactivity. Please log in again.'
                    )
                    return redirect(login_url)

            # Refresh last activity timestamp on every request
            request.session['_last_activity'] = now

        return self.get_response(request)
