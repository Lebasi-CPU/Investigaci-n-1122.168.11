"""
Advanced Session Manager with Persistent Context
"""

import uuid
import asyncio
import aiohttp
from datetime import datetime, timedelta
from typing import Dict, Optional, List
from dataclasses import dataclass, field

from ..stealth.fingerprint_engine import StealthFingerprintEngine, BrowserProfile, BrowserType, StealthLevel
from ..proxy.proxy_manager import IntelligentProxyManager, ProxyNode
from ..rate_limiter.intelligent_limiter import IntelligentRateLimiter


@dataclass
class SessionContext:
    """Complete session context with all stealth components"""
    session_id: str
    target_domain: str
    browser_profile: BrowserProfile
    proxy: Optional[ProxyNode]
    stealth_level: StealthLevel
    created_at: datetime
    last_activity: datetime
    expires_at: datetime
    request_count: int = 0
    success_count: int = 0
    cookies: Dict = field(default_factory=dict)
    referrer_chain: List[str] = field(default_factory=list)
    custom_headers: Dict = field(default_factory=dict)

    @property
    def success_rate(self) -> float:
        if self.request_count == 0:
            return 1.0
        return self.success_count / self.request_count

    @property
    def is_expired(self) -> bool:
        return datetime.now() > self.expires_at

    @property
    def is_active(self) -> bool:
        # Session is active if used within last 10 minutes
        return (datetime.now() - self.last_activity).total_seconds() < 600


class SessionManager:
    """Manages stealth sessions with persistence and context"""

    def __init__(self,
                 fingerprint_engine: StealthFingerprintEngine,
                 proxy_manager: IntelligentProxyManager,
                 rate_limiter: IntelligentRateLimiter):
        self.sessions: Dict[str, SessionContext] = {}
        self.fingerprint_engine = fingerprint_engine
        self.proxy_manager = proxy_manager
        self.rate_limiter = rate_limiter
        self._cleanup_task = None

    async def start(self):
        """Start background tasks"""
        self._cleanup_task = asyncio.create_task(self._cleanup_expired_sessions())

    async def create_session(self,
                           target_domain: str,
                           stealth_level: StealthLevel = StealthLevel.AGGRESSIVE,
                           browser_type: Optional[BrowserType] = None,
                           proxy_requirements: Optional[Dict] = None,
                           session_duration_hours: int = 24) -> str:
        """Create a new stealth session"""

        session_id = f"sess_{uuid.uuid4().hex[:16]}"

        # Generate browser profile
        browser_profile = self.fingerprint_engine.generate_browser_profile(
            browser_type=browser_type,
            stealth_level=stealth_level
        )

        # Get optimal proxy
        proxy = await self.proxy_manager.get_optimal_proxy(
            target_domain=target_domain,
            requirements=proxy_requirements
        )

        # Create session context
        now = datetime.now()
        session = SessionContext(
            session_id=session_id,
            target_domain=target_domain,
            browser_profile=browser_profile,
            proxy=proxy,
            stealth_level=stealth_level,
            created_at=now,
            last_activity=now,
            expires_at=now + timedelta(hours=session_duration_hours)
        )

        self.sessions[session_id] = session

        # Warm up session if high stealth level
        if stealth_level in [StealthLevel.AGGRESSIVE, StealthLevel.GHOST]:
            await self._warmup_session(session)

        return session_id

    async def _warmup_session(self, session: SessionContext):
        """Warm up session with realistic pre-requests"""
        try:
            # Add random delay to mimic human behavior
            await asyncio.sleep(self.fingerprint_engine.add_random_jitter(100, 500))

            # Note: Actual HTTP warmup would happen here
            # For now we just simulate the timing
            print(f"🔥 Warming up session {session.session_id} for {session.target_domain}")

        except Exception as e:
            print(f"Warning: Session warmup failed: {e}")

    async def get_session(self, session_id: str) -> Optional[SessionContext]:
        """Get session by ID"""
        session = self.sessions.get(session_id)

        if not session:
            return None

        if session.is_expired:
            await self.destroy_session(session_id)
            return None

        return session

    async def make_request(self,
                          session_id: str,
                          url: str,
                          method: str = "GET",
                          headers: Optional[Dict] = None,
                          body: Optional[str] = None,
                          follow_redirects: bool = True) -> Dict:
        """Make a stealth request using the session"""

        session = await self.get_session(session_id)
        if not session:
            return {
                'success': False,
                'error': 'Session not found or expired'
            }

        # Update last activity
        session.last_activity = datetime.now()

        # Check rate limiting
        allowed, wait_time = self.rate_limiter.should_allow_request(session.target_domain)
        if not allowed:
            return {
                'success': False,
                'error': 'Rate limit exceeded',
                'retry_after': wait_time
            }

        # Calculate optimal delay
        delay = await self.rate_limiter.calculate_optimal_delay(session.target_domain)
        await asyncio.sleep(delay)

        # Record request
        self.rate_limiter.record_request(session.target_domain)
        session.request_count += 1

        # Generate stealth headers
        stealth_headers = self.fingerprint_engine.generate_stealth_headers(
            profile=session.browser_profile,
            referer=session.referrer_chain[-1] if session.referrer_chain else None,
            custom_headers=headers
        )

        # Merge with session custom headers
        stealth_headers.update(session.custom_headers)

        try:
            # Prepare request
            start_time = asyncio.get_event_loop().time()

            # Create session with proxy if available
            connector = None
            proxy_url = None
            if session.proxy:
                proxy_url = session.proxy.proxy_url

            async with aiohttp.ClientSession() as http_session:
                async with http_session.request(
                    method=method,
                    url=url,
                    headers=stealth_headers,
                    data=body,
                    proxy=proxy_url,
                    allow_redirects=follow_redirects,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:

                    end_time = asyncio.get_event_loop().time()
                    response_time = end_time - start_time

                    # Read response
                    response_body = await response.text()
                    response_headers = dict(response.headers)

                    # Update statistics
                    session.success_count += 1

                    # Record response for rate limiting analysis
                    self.rate_limiter.record_response(
                        session.target_domain,
                        response.status,
                        response_time,
                        response_headers
                    )

                    # Update proxy stats if used
                    if session.proxy:
                        self.proxy_manager.update_proxy_stats(
                            session.proxy,
                            success=True,
                            response_time=response_time
                        )

                    # Update cookies
                    if 'set-cookie' in response_headers:
                        # Simple cookie handling (in production use more sophisticated parser)
                        session.cookies[url] = response_headers['set-cookie']

                    # Update referrer chain
                    session.referrer_chain.append(url)
                    if len(session.referrer_chain) > 10:
                        session.referrer_chain = session.referrer_chain[-10:]

                    return {
                        'success': True,
                        'status_code': response.status,
                        'headers': response_headers,
                        'body': response_body,
                        'metadata': {
                            'response_time': response_time,
                            'proxy_used': session.proxy.host if session.proxy else None,
                            'session_success_rate': session.success_rate
                        }
                    }

        except Exception as e:
            # Handle request failure
            error_msg = str(e)

            # Update proxy stats if used
            if session.proxy:
                self.proxy_manager.update_proxy_stats(
                    session.proxy,
                    success=False,
                    response_time=0
                )

            return {
                'success': False,
                'error': error_msg,
                'metadata': {
                    'session_id': session_id,
                    'target': session.target_domain
                }
            }

    async def destroy_session(self, session_id: str) -> bool:
        """Destroy a session"""
        if session_id in self.sessions:
            del self.sessions[session_id]
            return True
        return False

    async def rotate_proxy(self, session_id: str) -> bool:
        """Rotate proxy for a session"""
        session = await self.get_session(session_id)
        if not session:
            return False

        new_proxy = await self.proxy_manager.get_optimal_proxy(
            target_domain=session.target_domain
        )

        if new_proxy:
            session.proxy = new_proxy
            return True

        return False

    async def _cleanup_expired_sessions(self):
        """Background task to cleanup expired sessions"""
        while True:
            try:
                await asyncio.sleep(300)  # Check every 5 minutes

                expired_sessions = [
                    sid for sid, session in self.sessions.items()
                    if session.is_expired
                ]

                for session_id in expired_sessions:
                    await self.destroy_session(session_id)

                if expired_sessions:
                    print(f"🧹 Cleaned up {len(expired_sessions)} expired sessions")

            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"Error in session cleanup: {e}")

    def get_session_statistics(self) -> Dict:
        """Get statistics about all sessions"""
        active_sessions = [s for s in self.sessions.values() if s.is_active]

        return {
            'total_sessions': len(self.sessions),
            'active_sessions': len(active_sessions),
            'total_requests': sum(s.request_count for s in self.sessions.values()),
            'average_success_rate': sum(s.success_rate for s in active_sessions) / max(len(active_sessions), 1),
            'sessions_by_target': self._group_sessions_by_target()
        }

    def _group_sessions_by_target(self) -> Dict:
        """Group sessions by target domain"""
        grouped = {}
        for session in self.sessions.values():
            target = session.target_domain
            if target not in grouped:
                grouped[target] = []
            grouped[target].append({
                'session_id': session.session_id,
                'requests': session.request_count,
                'success_rate': session.success_rate
            })
        return grouped

    def stop(self):
        """Stop background tasks"""
        if self._cleanup_task:
            self._cleanup_task.cancel()
